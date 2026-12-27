"""Text as numbers, so that texts about the same thing are near each other."""

import hashlib
import re

from llama_index.core.base.embeddings.base import BaseEmbedding
from openai import OpenAI
from openai.types import CreateEmbeddingResponse
from pydantic import BaseModel, ConfigDict, FiniteFloat, PrivateAttr, TypeAdapter, ValidationError

from studio.gateways.catalog import OpenAIEmbedding
from studio.gateways.errors import ModelRefused
from studio.gateways.openai_client import asking, expect

# A word, or one Chinese or Japanese sign, because those languages don't put spaces between words.
WORDS = re.compile(r"[\u3040-\u30ff\u3400-\u9fff]|[^\W\u3040-\u30ff\u3400-\u9fff]+")


class Vector(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    index: int
    embedding: list[FiniteFloat]


VECTORS = TypeAdapter(list[Vector])


class HashEmbedding(BaseEmbedding):
    """Counts words. Two texts are near when they share words, which is enough for tests and a demo."""

    dimensions: int
    model_name: str = "words"

    def _get_text_embedding(self, text: str) -> list[float]:
        counts = [0.0] * self.dimensions
        for word in WORDS.findall(text.casefold()) or [""]:  # never all zeros: nothing can be near that
            counts[int.from_bytes(hashlib.sha256(word.encode()).digest()[:8]) % self.dimensions] += 1
        return counts

    def _get_query_embedding(self, query: str) -> list[float]:
        return self._get_text_embedding(query)

    async def _aget_query_embedding(self, query: str) -> list[float]:
        return self._get_text_embedding(query)


class OpenAICompatibleEmbedding(BaseEmbedding):
    """Raises `ModelError`."""

    _client: OpenAI = PrivateAttr()
    _profile: OpenAIEmbedding = PrivateAttr()

    def __init__(self, client: OpenAI, profile: OpenAIEmbedding) -> None:
        super().__init__(model_name=profile.model, embed_batch_size=100)
        self._client = client
        self._profile = profile

    def _get_text_embeddings(self, texts: list[str]) -> list[list[float]]:
        profile = self._profile
        with asking(profile.id):
            answer = self._client.embeddings.create(
                model=profile.model, input=texts, dimensions=profile.dimensions, encoding_format="float"
            )
        # Some servers ignore `dimensions` or leave a text out, and openai hands on whatever they send.
        problem = ModelRefused(f"{profile.id} did not give {profile.dimensions} numbers for each text")
        try:
            items = VECTORS.validate_python(expect(CreateEmbeddingResponse, answer, profile.id).data)
        except ValidationError:
            raise problem from None
        vectors = {item.index: item.embedding for item in items}
        # A vector of zeros has no direction, so nothing can be near it.
        if vectors.keys() != set(range(len(texts))) or len(items) != len(texts):
            raise problem
        if any(len(vector) != profile.dimensions or not any(vector) for vector in vectors.values()):
            raise problem
        return [vectors[place] for place in range(len(texts))]

    def _get_text_embedding(self, text: str) -> list[float]:
        return self._get_text_embeddings([text])[0]

    def _get_query_embedding(self, query: str) -> list[float]:
        return self._get_text_embedding(query)

    async def _aget_query_embedding(self, query: str) -> list[float]:
        raise NotImplementedError("the graph is not async")
