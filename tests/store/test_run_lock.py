"""On SQLite, and on Postgres when there is one."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from threading import Event

import pytest
from sqlalchemy import Engine

from studio.settings import Settings
from studio.store import make_engine
from studio.store.run_lock import RunLock, make_run_lock


def hold(lock: RunLock, run_id: str, inside: Event, go_on: Event) -> None:
    with lock(run_id):
        inside.set()
        assert go_on.wait(10)


def test_the_second_worker_waits_for_the_first(engine: Engine) -> None:
    lock, inside, go_on, second = make_run_lock(engine), Event(), Event(), Event()
    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(hold, lock, "run", inside, go_on)
        assert inside.wait(10)
        waiting = pool.submit(hold, lock, "run", second, go_on)
        assert not second.wait(0.2)
        go_on.set()
        first.result(10)
        waiting.result(10)
    assert second.is_set()


def test_a_worker_that_fails_lets_go(engine: Engine) -> None:
    lock = make_run_lock(engine)
    with pytest.raises(RuntimeError, match="boom"), lock("run"):
        raise RuntimeError("boom")
    with lock("run"):
        pass


@pytest.mark.postgres
def test_many_busy_workers_leave_the_pool_to_the_store(postgres_engine: Engine) -> None:
    lock = make_run_lock(postgres_engine)
    with ExitStack() as held:
        for number in range(20):  # the pool has 15
            held.enter_context(lock(f"run-{number}"))
        assert postgres_engine.pool.checkedout() == 0  # type: ignore[attr-defined]


@pytest.mark.postgres
def test_another_process_waits_too_but_not_for_another_run(postgres_url: str) -> None:
    engines = [make_engine(Settings(database_url=postgres_url)) for _ in range(2)]
    here, there = map(make_run_lock, engines)
    inside, go_on, same, other = Event(), Event(), Event(), Event()
    with ThreadPoolExecutor(3) as pool:
        pool.submit(hold, here, "run", inside, go_on)
        assert inside.wait(10)
        pool.submit(hold, there, "run", same, go_on)
        pool.submit(hold, there, "another", other, go_on)
        assert other.wait(10)
        assert not same.is_set()
        go_on.set()
    assert same.is_set()
    for engine in engines:
        engine.dispose()
