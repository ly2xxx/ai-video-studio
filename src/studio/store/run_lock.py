"""One worker at a time for each run. A queue may deliver a message twice, and a script shouldn't be paid for twice."""

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from threading import Lock

from sqlalchemy import Engine, func, select

type RunLock = Callable[[str], AbstractContextManager[None]]


def make_run_lock(engine: Engine) -> RunLock:
    """In Postgres the lock ends with its transaction, so a process that dies lets go of it, too."""

    @contextmanager
    def postgres_lock(run_id: str) -> Iterator[None]:
        with engine.begin() as connection:
            connection.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(run_id, 0))))
            yield

    everything = Lock()

    @contextmanager
    def process_lock(_run_id: str) -> Iterator[None]:
        with everything:
            yield

    return postgres_lock if engine.dialect.name == "postgresql" else process_lock
