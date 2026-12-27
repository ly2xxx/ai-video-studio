from concurrent.futures import ThreadPoolExecutor
from itertools import count
from time import sleep
from typing import Any

import pytest
from llama_index.core.schema import BaseNode
from sqlalchemy import Engine

from studio.domain import evolve
from studio.gateways.catalog import MockEmbedding
from studio.gateways.errors import ModelUnavailable
from studio.rag.embeddings import HashEmbedding
from studio.rag.index import EvidenceIndex
from studio.rag.loader import SourceDocument
from studio.rag.stores import PostgresVectors, make_vector_store

PROFILE = MockEmbedding(kind="mock", id="test-words", dimensions=256)
SNAILS = SourceDocument(name="animals/snails.md", text="A snail carries its shell and crosses the road slowly.")
ROCKETS = SourceDocument(name="rockets.md", text="A rocket burns fuel and leaves the ground quickly.")


def make_index(engine: Engine, chunk_tokens: int = 256, overlap: int = 32) -> EvidenceIndex:
    embedding = HashEmbedding(dimensions=PROFILE.dimensions)
    return EvidenceIndex(make_vector_store(engine, PROFILE), embedding, chunk_tokens, overlap)


def test_the_nearest_file_comes_first(engine: Engine) -> None:
    index = make_index(engine)
    assert index.ingest("r1", [ROCKETS, SNAILS]) == 2
    first, second = index.retrieve("r1", "Where does the snail carry its shell?")
    assert (first.id, first.source_name, first.quote) == ("e1", SNAILS.name, SNAILS.text)
    assert (second.id, second.source_name) == ("e2", ROCKETS.name)
    assert first.score > second.score
    assert len(index.retrieve("r1", "snail", top_k=1)) == 1


def test_a_run_sees_only_its_own_files(engine: Engine) -> None:
    index = make_index(engine)
    index.ingest("r1", [SNAILS])
    index.ingest("r2", [ROCKETS])
    assert [found.source_name for found in index.retrieve("r2", "snail shell road")] == [ROCKETS.name]
    assert index.retrieve("r3", "snail") == ()


def test_reading_files_again_replaces_them(engine: Engine) -> None:
    index = make_index(engine)
    index.ingest("r1", [SNAILS, ROCKETS])
    before = index.retrieve("r1", "snail")
    index.ingest("r1", [SNAILS, ROCKETS])
    assert index.retrieve("r1", "snail") == before
    index.ingest("r1", [ROCKETS])
    assert [found.source_name for found in index.retrieve("r1", "snail")] == [ROCKETS.name]
    index.ingest("r1", [])
    assert index.retrieve("r1", "snail") == ()


@pytest.mark.postgres
def test_all_of_the_new_pieces_go_in_or_none(postgres_engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    index = make_index(postgres_engine)
    index.ingest("r1", [SNAILS])
    make_row, rows = PostgresVectors._node_to_table_row, count(1)

    def breaks_at_the_second(store: PostgresVectors, node: BaseNode) -> Any:
        if next(rows) == 2:
            raise ConnectionError("gone")
        return make_row(store, node)

    monkeypatch.setattr(PostgresVectors, "_node_to_table_row", breaks_at_the_second)
    with pytest.raises(ConnectionError):
        index.ingest("r1", [ROCKETS, SNAILS])
    assert [found.source_name for found in index.retrieve("r1", "snail")] == [SNAILS.name]


@pytest.mark.postgres
def test_two_that_read_the_same_files_at_once_leave_one_set(
    postgres_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_row = PostgresVectors._node_to_table_row

    def slowly(store: PostgresVectors, node: BaseNode) -> Any:
        sleep(0.05)  # long enough for the others to look for old pieces, too
        return make_row(store, node)

    monkeypatch.setattr(PostgresVectors, "_node_to_table_row", slowly)
    indexes = [make_index(postgres_engine) for _ in range(4)]
    with ThreadPoolExecutor(4) as workers:
        list(workers.map(lambda index: index.ingest("r1", [SNAILS, ROCKETS]), indexes))
    with postgres_engine.connect() as connection:  # LlamaIndex shows a piece once, however often it is there
        assert connection.exec_driver_sql("SELECT count(*) FROM data_evidence_test_words_256").scalar_one() == 2


@pytest.mark.parametrize("run_id", ["12345678901246789012345678901234", "1234567890124e678901234567890123", "it's"])
def test_a_run_id_is_never_read_as_a_number_or_as_sql(engine: Engine, run_id: str) -> None:
    index = make_index(engine)
    index.ingest("cafe", [ROCKETS])
    for _ in range(2):
        index.ingest(run_id, [SNAILS])
    assert [found.source_name for found in index.retrieve(run_id, "snail")] == [SNAILS.name]


def test_a_tie_is_decided_the_same_way_however_many_are_asked_for(engine: Engine) -> None:
    index = make_index(engine)
    index.ingest("r1", [evolve(SNAILS, name=f"copy {number}.md") for number in range(9)])
    found = [reference.chunk_id for reference in index.retrieve("r1", "snail", top_k=9)]
    assert found == sorted(found)
    assert [reference.chunk_id for reference in index.retrieve("r1", "snail", top_k=3)] == found[:3]


def test_the_numbers_of_another_model_are_not_compared(engine: Engine) -> None:
    store = make_vector_store(engine, PROFILE)
    EvidenceIndex(store, HashEmbedding(dimensions=256)).ingest("r1", [SNAILS])
    newer = EvidenceIndex(store, HashEmbedding(dimensions=256, model_name="words-2"))
    assert newer.retrieve("r1", "snail") == ()
    newer.ingest("r1", [SNAILS])
    assert len(newer.retrieve("r1", "snail")) == 1


def test_only_the_words_count_not_the_name_of_the_file(engine: Engine) -> None:
    index = make_index(engine)
    index.ingest("r1", [SNAILS, evolve(SNAILS, name="rocket fuel.md")])
    first, second = index.retrieve("r1", "rocket fuel")
    assert first.score == second.score


class SilentEmbedding(HashEmbedding):
    def _get_text_embedding(self, text: str) -> list[float]:  # noqa: ARG002
        raise ModelUnavailable("the model can't be reached")


def test_the_old_pieces_stay_when_the_model_does_not_answer(engine: Engine) -> None:
    store = make_vector_store(engine, PROFILE)
    index = EvidenceIndex(store, HashEmbedding(dimensions=256))
    index.ingest("r1", [SNAILS])
    with pytest.raises(ModelUnavailable):
        EvidenceIndex(store, SilentEmbedding(dimensions=256)).ingest("r1", [ROCKETS])
    assert [found.source_name for found in index.retrieve("r1", "snail")] == [SNAILS.name]


@pytest.mark.parametrize("text", ["snail " * 100, "蜗牛很慢。" * 40])
def test_a_long_text_is_cut_into_pieces_that_overlap(engine: Engine, text: str) -> None:
    index = make_index(engine, chunk_tokens=40, overlap=10)
    count = index.ingest("r1", [SourceDocument(name="long.txt", text=text)])
    found = index.retrieve("r1", text[:5], top_k=50)
    assert len(found) == count > 2
    assert len({reference.chunk_id for reference in found}) == count
    assert sum(len(reference.quote) for reference in found) > len(text.strip())


@pytest.mark.postgres
def test_what_one_process_read_another_can_find(postgres_engine: Engine) -> None:
    make_index(postgres_engine).ingest("r1", [SNAILS])
    assert [found.quote for found in make_index(postgres_engine).retrieve("r1", "snail")] == [SNAILS.text]
