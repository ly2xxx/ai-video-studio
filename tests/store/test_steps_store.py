"""What the steps of a run read besides its audit trail."""

import pytest
from sqlalchemy import Engine, inspect

from studio.gateways.catalog import MockEmbedding
from studio.rag.stores import make_vector_store, vector_table
from studio.store import make_session_factory
from studio.store.run_store import RunStore, Step
from tests.builders import RUN_ID, make_run, make_script

STEP = Step(actor="agent", node="draft_or_revise_script", event="script_written")


def test_list_scripts_returns_oldest_first(engine: Engine) -> None:
    store = RunStore(make_session_factory(engine))
    store.create_run(make_run(), STEP)
    for version in (1, 2, 3):
        store.save_script(RUN_ID, make_script(version=version, title=f"Draft {version}"), STEP)
    assert [(script.version, script.title) for script in store.list_scripts(RUN_ID)] == [
        (1, "Draft 1"),
        (2, "Draft 2"),
        (3, "Draft 3"),
    ]
    assert store.list_scripts("nobody") == ()


@pytest.mark.postgres
def test_the_table_of_the_numbers_has_the_name_it_is_told_to_have(postgres_engine: Engine) -> None:
    profile = MockEmbedding(kind="mock", id="test-words", dimensions=4)
    make_vector_store(postgres_engine, profile)
    assert inspect(postgres_engine).get_table_names() == [vector_table(profile)]
