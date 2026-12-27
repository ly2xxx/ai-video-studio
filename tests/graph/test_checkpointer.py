"""Where the workflow keeps its place, and the command that makes the tables."""

from pathlib import Path

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres import PostgresSaver
from sqlalchemy import inspect, make_url

from studio import migrate
from studio.domain import ApproveScript, RunStatus
from studio.graph.checkpointer import make_checkpoint_tables, open_checkpointer
from studio.settings import Settings
from studio.store import make_engine
from tests.graph.studio import Studio


@pytest.mark.postgres
def test_a_run_waits_in_the_database_until_somebody_decides(postgres_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STUDIO_DATABASE_URL", postgres_url)
    migrate.main()
    migrate.main()  # again, as every new version of the studio does
    settings = Settings(database_url=postgres_url)
    engine = make_engine(settings)
    with open_checkpointer(settings) as checkpointer:
        run = Studio(engine, checkpointer).start()
    assert run.status is RunStatus.AWAITING_APPROVAL
    with open_checkpointer(settings) as checkpointer:
        assert isinstance(checkpointer, PostgresSaver)
        run = Studio(engine, checkpointer).review(run, ApproveScript(script_version=1))
    assert run.status is RunStatus.RENDERING
    engine.dispose()


@pytest.mark.postgres
def test_an_address_means_the_same_as_everywhere_else(postgres_url: str) -> None:
    """Its options can have spaces, which SQLAlchemy and psycopg write differently."""
    address = make_url(postgres_url)
    options = str(address.query["options"]).replace("-csearch_path", "-c search_path")
    spaced = address.update_query_dict({"options": options}).render_as_string(hide_password=False)
    settings = Settings(database_url=spaced)
    make_checkpoint_tables(settings)
    engine = make_engine(settings)
    assert "checkpoints" in inspect(engine).get_table_names()
    engine.dispose()


def test_without_postgres_the_place_is_kept_in_memory(tmp_path: Path) -> None:
    with open_checkpointer(Settings(database_url=f"sqlite:///{tmp_path}/studio.db")) as checkpointer:
        assert isinstance(checkpointer, InMemorySaver)
