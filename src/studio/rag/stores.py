"""Where the numbers are kept: beside everything else in Postgres, or in memory when the database is SQLite."""

from collections.abc import Sequence
from dataclasses import replace
from typing import Any

from llama_index.core.schema import BaseNode
from llama_index.core.vector_stores import FilterOperator, MetadataFilter, MetadataFilters
from llama_index.core.vector_stores.simple import SimpleVectorStore
from llama_index.core.vector_stores.types import BasePydanticVectorStore, VectorStoreQuery, VectorStoreQueryResult
from llama_index.vector_stores.postgres import PGVectorStore
from sqlalchemy import Engine, Select, delete, func, select, text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.orm import Session

from studio.gateways.catalog import EmbeddingProfile

SETUP_LOCK = 7_301_845_120  # any number that no other code locks


def vector_table(profile: EmbeddingProfile) -> str:
    """The table in Postgres. The library puts `data_` before the name that it is given."""
    return f"data_{_table_name(profile)}"


def _table_name(profile: EmbeddingProfile) -> str:
    return f"evidence_{profile.id.replace('-', '_')}_{profile.dimensions}"


class PostgresVectors(PGVectorStore):
    def __init__(self, engine: Engine, schema: str, profile: EmbeddingProfile) -> None:
        super().__init__(
            table_name=_table_name(profile),
            schema_name=schema,
            embed_dim=profile.dimensions,
            use_jsonb=True,
            indexed_metadata_keys={("run_id", "text")},
            initialization_fail_on_error=True,
            engine=engine,
            async_engine=create_async_engine(engine.url),  # it wants one too, and never connects it
            customize_query_fn=_decide_ties,
        )

    def add(self, nodes: Sequence[BaseNode], replacing: MetadataFilters | None = None, **_: Any) -> list[str]:
        """Adds all of them and removes what they replace, or changes nothing."""
        self._initialize()
        with Session(self._engine) as session, session.begin():
            if replacing:
                # Two that replace the same pieces take turns. Without this, both sets would stay.
                session.execute(
                    select(func.pg_advisory_xact_lock(func.hashtextextended(replacing.model_dump_json(), 0)))
                )
                theirs = self._recursively_apply_filters(replacing)  # type: ignore[arg-type]  # its own hint is wrong
                session.execute(delete(self._table_class).where(theirs))
            session.add_all([self._node_to_table_row(node) for node in nodes])
        return [node.node_id for node in nodes]

    def _build_filter_clause(self, filter_: MetadataFilter) -> Any:
        """The original writes the value into the SQL, and as a number if it looks like one, as `12e45` does."""
        if filter_.operator != FilterOperator.EQ:
            raise NotImplementedError(f"no one has needed the filter {filter_.operator} yet")
        return self._table_class.metadata_[filter_.key].astext == str(filter_.value)


class MemoryVectors(SimpleVectorStore):
    def add(self, nodes: Sequence[BaseNode], replacing: MetadataFilters | None = None, **_: Any) -> list[str]:
        if replacing:
            self.delete_nodes(filters=replacing)
        return super().add(nodes)

    def query(self, query: VectorStoreQuery, **options: Any) -> VectorStoreQueryResult:
        """All that match. Cut here, a tie would be decided the other way round than Postgres does."""
        return super().query(replace(query, similarity_top_k=len(self.data.embedding_dict)), **options)


def make_vector_store(engine: Engine, profile: EmbeddingProfile) -> BasePydanticVectorStore:
    """Each profile has a table of its own, because the numbers of two models can't be compared."""
    if engine.dialect.name == "sqlite":
        return MemoryVectors()
    with engine.connect() as connection:
        schema = connection.execute(text("SELECT current_schema()")).scalar_one()
        store = PostgresVectors(engine, schema, profile)
        # The first use makes the table. Two workers that start together must not both try.
        connection.execute(text("SELECT pg_advisory_lock(:lock)"), {"lock": SETUP_LOCK})
        try:
            store.get_nodes(node_ids=["none"])
        finally:
            connection.execute(text("SELECT pg_advisory_unlock(:lock)"), {"lock": SETUP_LOCK})
    return store


def _decide_ties(query: Select[Any], table: Any, *_: Any) -> Select[Any]:
    return query.order_by(table.node_id)
