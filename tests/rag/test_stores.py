from concurrent.futures import ThreadPoolExecutor

import pytest
from llama_index.core.schema import TextNode
from llama_index.core.vector_stores.simple import SimpleVectorStore
from sqlalchemy import Engine, inspect

from studio.domain import evolve
from studio.gateways.catalog import MockEmbedding
from studio.rag.stores import make_vector_store
from studio.settings import Settings
from studio.store import make_engine

PROFILE = MockEmbedding(kind="mock", id="test-words", dimensions=4)


def test_sqlite_keeps_the_numbers_in_memory() -> None:
    engine = make_engine(Settings(database_url="sqlite://"))
    assert isinstance(make_vector_store(engine, PROFILE), SimpleVectorStore)
    engine.dispose()


@pytest.mark.postgres
def test_workers_that_start_together_share_one_table(postgres_engine: Engine) -> None:
    with ThreadPoolExecutor(4) as workers:
        stores = list(workers.map(lambda _: make_vector_store(postgres_engine, PROFILE), range(4)))
    for number, store in enumerate(stores):
        store.add([TextNode(id_=f"piece-{number}", text="snail", embedding=[1, 0, 0, 0])])
    assert len(stores[0].get_nodes([f"piece-{number}" for number in range(4)])) == 4
    assert inspect(postgres_engine).get_table_names() == ["data_evidence_test_words_4"]


@pytest.mark.postgres
def test_two_models_do_not_share_a_table(postgres_engine: Engine) -> None:
    for profile in (PROFILE, evolve(PROFILE, dimensions=8)):
        make_vector_store(postgres_engine, profile)
    tables = inspect(postgres_engine).get_table_names()
    assert sorted(tables) == ["data_evidence_test_words_4", "data_evidence_test_words_8"]
