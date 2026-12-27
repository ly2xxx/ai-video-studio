from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, delete, select, text, update
from sqlalchemy.exc import DBAPIError, IntegrityError

from studio.store import make_session_factory
from studio.store.tables import AuditEventRow, RenderJobRow, RunRow
from tests.builders import NOW


@pytest.fixture
def history(engine: Engine) -> Iterator[Engine]:
    """A run with one event."""
    with make_session_factory(engine).begin() as session:
        session.add(RunRow(id="r1", status="created", created_at=NOW, body={"id": "r1"}))
        session.flush()
        session.add(AuditEventRow(id="a1", run_id="r1", sequence=1, body={}))
    yield engine
    with engine.connect() as connection:
        assert connection.scalars(select(AuditEventRow.sequence)).all() == [1]


@pytest.mark.parametrize("change", [update(AuditEventRow).values(sequence=9), delete(AuditEventRow)])
def test_the_database_refuses_to_rewrite_history(history: Engine, change: object) -> None:
    with history.begin() as connection, pytest.raises(DBAPIError, match="never changed or deleted"):
        connection.execute(change)  # type: ignore[call-overload]


@pytest.mark.parametrize("database_url", [pytest.param("postgres", marks=pytest.mark.postgres)], indirect=True)
def test_postgres_refuses_to_empty_history(history: Engine) -> None:
    with history.begin() as connection, pytest.raises(DBAPIError, match="never changed or deleted"):
        connection.execute(text("TRUNCATE audit_events"))


def test_an_event_has_a_number_of_its_own(history: Engine) -> None:
    with pytest.raises(IntegrityError), make_session_factory(history).begin() as session:
        session.add(AuditEventRow(id="a2", run_id="r1", sequence=1, body={}))


def test_two_jobs_cannot_have_one_idempotency_key(history: Engine) -> None:
    job = {"run_id": "r1", "scene_id": "s01", "idempotency_key": "a" * 64, "status": "pending", "revision": 1}
    with pytest.raises(IntegrityError), make_session_factory(history).begin() as session:
        session.add_all(RenderJobRow(id=number, body={}, **job) for number in ("1", "2"))
