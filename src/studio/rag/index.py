"""Each run's own library: files go in as short pieces, and the pieces nearest to a question come out."""

import hashlib
import sys
from collections.abc import Iterable, Iterator
from typing import Protocol

from llama_index.core import StorageContext, VectorStoreIndex
from llama_index.core.base.embeddings.base import BaseEmbedding
from llama_index.core.node_parser import TokenTextSplitter
from llama_index.core.schema import MetadataMode, TextNode
from llama_index.core.vector_stores import MetadataFilter, MetadataFilters
from llama_index.core.vector_stores.types import BasePydanticVectorStore

from studio.domain import EvidenceRef
from studio.rag.loader import SourceDocument


class Evidence(Protocol):
    """What the workflow knows about retrieval."""

    def ingest(self, run_id: str, documents: Iterable[SourceDocument]) -> int: ...

    def retrieve(self, run_id: str, query: str, top_k: int = 6) -> tuple[EvidenceRef, ...]: ...


class EvidenceIndex:
    def __init__(
        self,
        vector_store: BasePydanticVectorStore,
        embedding: BaseEmbedding,
        chunk_tokens: int = 256,
        overlap: int = 32,
    ) -> None:
        self._vectors = vector_store
        self._embedding = embedding
        self._splitter = TokenTextSplitter(chunk_size=chunk_tokens, chunk_overlap=overlap)
        self._index = VectorStoreIndex(
            nodes=[],
            storage_context=StorageContext.from_defaults(vector_store=vector_store),
            embed_model=embedding,
            insert_batch_size=sys.maxsize,  # one batch is one transaction
        )

    def ingest(self, run_id: str, documents: Iterable[SourceDocument]) -> int:
        """Replaces all that the run had, so that doing it again adds nothing. Gives the number of pieces."""
        nodes = [node for document in documents for node in self._split(run_id, document)]
        if nodes:
            self._index.insert_nodes(self._embedding(nodes), replacing=_where(run_id=run_id))
        else:
            self._vectors.delete_nodes(filters=_where(run_id=run_id))
        return len(nodes)

    def retrieve(self, run_id: str, query: str, top_k: int = 6) -> tuple[EvidenceRef, ...]:
        """The nearest pieces first, called e1, e2 and so on."""
        mine = _where(run_id=run_id, model=self._embedding.model_name)
        found = self._index.as_retriever(similarity_top_k=top_k, filters=mine).retrieve(query)
        found.sort(key=lambda item: (-item.get_score(), item.node.node_id))
        return tuple(
            EvidenceRef(
                id=f"e{number}",
                source_name=item.node.metadata["source_name"],
                chunk_id=item.node.node_id,
                quote=item.node.get_content(MetadataMode.NONE),
                score=item.get_score(),
            )
            for number, item in enumerate(found[:top_k], start=1)
        )

    def _split(self, run_id: str, document: SourceDocument) -> Iterator[TextNode]:
        # The model, because a profile can get another one. Its numbers must not be compared with the old ones.
        metadata = {"run_id": run_id, "source_name": document.name, "model": self._embedding.model_name}
        for position, piece in enumerate(self._splitter.split_text(document.text)):
            identity = "\n".join([run_id, document.name, str(position)])
            yield TextNode(
                id_=hashlib.sha256(identity.encode()).hexdigest()[:32],
                text=piece,
                metadata=metadata,
                excluded_embed_metadata_keys=list(metadata),  # only the words count, not whose they are
            )


def _where(**values: str) -> MetadataFilters:
    return MetadataFilters(filters=[MetadataFilter(key=key, value=value) for key, value in values.items()])
