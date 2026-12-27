import logging
import threading

import pytest

from studio.worker import inline
from studio.worker.inline import InlineDispatcher


def test_work_waits_until_it_is_drained() -> None:
    dispatcher = InlineDispatcher()
    done: list[str] = []
    dispatcher.connect(done.append)
    dispatcher.advance_run("a")
    assert done == []
    dispatcher.drain()
    assert done == ["a"]


def test_a_test_hears_of_a_failure_and_can_go_on_after_it() -> None:
    dispatcher = InlineDispatcher()
    done: list[str] = []

    def advance(run_id: str) -> None:
        if run_id == "bad":
            raise RuntimeError("no luck")
        done.append(run_id)

    dispatcher.connect(advance)
    dispatcher.advance_run("bad")
    dispatcher.advance_run("good")
    with pytest.raises(RuntimeError, match="no luck"):
        dispatcher.drain()
    dispatcher.drain()
    assert done == ["good"]


def test_the_thread_tries_again_what_failed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(inline, "PAUSES", (0, 0))
    dispatcher = InlineDispatcher()
    tries: list[str] = []

    def advance(run_id: str) -> None:
        tries.append(run_id)
        if len(tries) < 3:
            raise ConnectionError("the database starts again")

    dispatcher.connect(advance)
    with dispatcher.working():
        dispatcher.advance_run("a")
    assert tries == ["a", "a", "a"]


def test_the_thread_outlives_a_failure_and_finishes_what_is_queued(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(inline, "PAUSES", (0, 0))
    dispatcher = InlineDispatcher()
    done: list[tuple[str, str]] = []

    def advance(run_id: str) -> None:
        if run_id == "bad":
            raise RuntimeError("no luck")
        done.append((run_id, threading.current_thread().name))

    dispatcher.connect(advance)
    with caplog.at_level(logging.ERROR), dispatcher.working():
        for run_id in ("a", "bad", "b"):
            dispatcher.advance_run(run_id)
    assert done == [("a", "inline-worker"), ("b", "inline-worker")]
    assert "a piece of work failed" in caplog.text
