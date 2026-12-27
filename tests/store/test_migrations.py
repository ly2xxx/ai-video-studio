"""The migrated database is the one the code expects. Only Postgres is migrated; SQLite tests make their tables."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import Engine, inspect
from sqlalchemy.exc import DBAPIError

from studio.settings import Settings
from studio.store import Base, make_engine, make_session_factory
from studio.store.run_store import RunStore, Step
from tests.builders import make_run

pytestmark = pytest.mark.postgres
ALEMBIC = Config(Path(__file__).parents[2] / "alembic.ini")


@pytest.fixture
def migrated(postgres_url: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    monkeypatch.setenv("STUDIO_DATABASE_URL", postgres_url)
    command.upgrade(ALEMBIC, "head")
    engine = make_engine(Settings())
    yield engine
    engine.dispose()


def test_migrated_tables_are_the_ones_the_code_knows(migrated: Engine) -> None:
    with migrated.connect() as connection:
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []


def test_a_migrated_audit_trail_only_grows(migrated: Engine) -> None:
    RunStore(make_session_factory(migrated)).create_run(make_run(), Step(actor="mara", node="api", event="created"))
    for change in ("UPDATE audit_events SET sequence = 9", "DELETE FROM audit_events", "TRUNCATE audit_events"):
        with migrated.begin() as connection, pytest.raises(DBAPIError, match="never changed or deleted"):
            connection.exec_driver_sql(change)


def test_a_migration_can_be_taken_back(migrated: Engine) -> None:
    command.downgrade(ALEMBIC, "base")
    assert inspect(migrated).get_table_names() == ["alembic_version"]
