import logging
import threading

import pytest

from studio.worker import inline
from studio.worker.inline import Hands, InlineDispatcher


def test_work_waits_until_it_is_drained() -> None:
    dispatcher = InlineDispatcher()
    done: list[str] = []
    dispatcher.connect(
        Hands(
            advance=done.append,
            render=lambda job_id, attempt: done.append(f"{job_id}:{attempt}"),
            compensate=done.append,
            recover=lambda: None,
        )
    )
    dispatcher.advance_run("a")
    dispatcher.render_scene("job-1", 2)
    dispatcher.compensate("task-1")
    assert done == []
    dispatcher.drain()
    assert done == ["a", "job-1:2", "task-1"]


def test_work_that_waits_already_is_not_doubled() -> None:
    dispatcher, done = InlineDispatcher(), list[str]()
    dispatcher.connect(
        Hands(advance=done.append, render=lambda *_: None, compensate=lambda _: None, recover=lambda: None)
    )
    for run_id in ("a", "b", "a"):
        dispatcher.advance_run(run_id)
    dispatcher.drain()
    assert done == ["a", "b"]


def test_a_scene_that_waits_holds_nobody_up() -> None:
    dispatcher, done = InlineDispatcher(), list[str]()

    def render(job_id: str, attempt: int) -> float | None:
        done.append(f"{job_id}:{attempt}")
        return 0.05 if done.count("job-1:1") == 1 else None

    dispatcher.connect(Hands(advance=done.append, render=render, compensate=lambda _: None, recover=lambda: None))
    dispatcher.render_scene("job-1")
    dispatcher.advance_run("a")
    dispatcher.drain()
    assert done == ["job-1:1", "a", "job-1:1"]


def test_the_thread_begins_with_what_was_left_and_leaves_what_has_to_wait() -> None:
    dispatcher, done = InlineDispatcher(), list[str]()

    def render(job_id: str, attempt: int) -> float:  # noqa: ARG001
        done.append(job_id)
        rendered.set()
        return 3600

    rendered = threading.Event()
    recover = lambda: dispatcher.render_scene("left")  # noqa: E731
    dispatcher.connect(Hands(advance=done.append, render=render, compensate=lambda _: None, recover=recover))
    with dispatcher.working():
        assert rendered.wait(5)
    assert done == ["left"]


def test_a_test_hears_of_a_failure_and_can_go_on_after_it() -> None:
    dispatcher = InlineDispatcher()
    done: list[str] = []

    def advance(run_id: str) -> None:
        if run_id == "bad":
            raise RuntimeError("no luck")
        done.append(run_id)

    dispatcher.connect(Hands(advance=advance, render=lambda *_: None, compensate=lambda _: None, recover=lambda: None))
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

    dispatcher.connect(Hands(advance=advance, render=lambda *_: None, compensate=lambda _: None, recover=lambda: None))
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

    dispatcher.connect(Hands(advance=advance, render=lambda *_: None, compensate=lambda _: None, recover=lambda: None))
    with caplog.at_level(logging.ERROR), dispatcher.working():
        for run_id in ("a", "bad", "b"):
            dispatcher.advance_run(run_id)
    assert done == [("a", "inline-worker"), ("b", "inline-worker")]
    assert "a piece of work failed" in caplog.text
