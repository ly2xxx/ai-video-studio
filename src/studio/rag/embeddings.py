"""Text as numbers, so that texts about the same thing are near each other."""

import hashlib
import re

from llama_index.core.base.embeddings.base import BaseEmbedding
from openai import OpenAI
from openai.types import CreateEmbeddingResponse
from pydantic import PrivateAttr

from studio.gateways.catalog import OpenAIEmbedding
from studio.gateways.errors import ModelRefused
from studio.gateways.openai_client import asking, expect

# A word, or one Chinese or Japanese sign, because those languages don't put spaces between words.
WORDS = re.compile(r"[\u3040-\u30ff\u3400-\u9fff]|[^\W\u3040-\u30ff\u3400-\u9fff]+")


class HashEmbedding(BaseEmbedding):
    """Counts words. Two texts are near when they share words, which is enough for tests and a demo."""

    dimensions: int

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
        found = {item.index: item.embedding for item in expect(CreateEmbeddingResponse, answer, profile.id).data or ()}
        vectors = [found.get(place) or [] for place in range(len(texts))]
        # Some servers ignore `dimensions`, or leave a text out. Then a piece would have another one's meaning.
        if len(found) != len(texts) or any(len(vector) != profile.dimensions for vector in vectors):
            raise ModelRefused(f"{profile.id} did not give {profile.dimensions} numbers for each text")
        return vectors

    def _get_text_embedding(self, text: str) -> list[float]:
        return self._get_text_embeddings([text])[0]

    def _get_query_embedding(self, query: str) -> list[float]:
        return self._get_text_embedding(query)

    async def _aget_query_embedding(self, query: str) -> list[float]:
        raise NotImplementedError("the graph is not async")
