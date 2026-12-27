"""What a request saves and queues, before any worker has seen it."""

from collections.abc import Callable

import pytest
from sqlalchemy import Engine
from sqlalchemy.exc import OperationalError

from studio.artifacts import ArtifactStoreUnavailable, InMemoryArtifactStore, source_key
from studio.domain import (
    ApproveScript,
    EditRefused,
    EditScript,
    FilmRun,
    RejectScript,
    RunStatus,
    ScriptReview,
    evolve,
)
from studio.graph.service import NewRun, RunService, SourceFile
from studio.policy import YamlPolicyEngine, load_rules
from studio.store import make_session_factory
from studio.store.run_store import AlreadyRecorded, RunStore, StaleReview, Step
from tests.builders import make_scene, make_script, make_video_model
from tests.graph.queue import Queue

REQUEST = NewRun(brief="A film about a snail.", script_model="mock", video_model=make_video_model())
NODE = Step(actor="agent", node="test", event="test")


class Desk:
    def __init__(self, engine: Engine) -> None:
        self.store, self.artifacts, self.queue = (
            RunStore(make_session_factory(engine)),
            InMemoryArtifactStore(),
            Queue(),
        )
        self.service = RunService(self.store, self.artifacts, YamlPolicyEngine(load_rules()), self.queue)

    def start(self) -> FilmRun:
        return self.service.start(REQUEST, [SourceFile(name="snails.md", data=b"Snails are slow.")], "mara")

    def waiting(self) -> FilmRun:
        """A run whose first script waits for a decision."""
        run = self.start()
        self.store.transition(run.id, RunStatus.DRAFTING, NODE)
        self.store.save_script(run.id, make_script(), NODE)
        self.queue.runs.clear()
        return self.store.transition(run.id, RunStatus.AWAITING_APPROVAL, NODE)


@pytest.fixture
def desk(engine: Engine) -> Desk:
    return Desk(engine)


def test_a_new_run_is_saved_with_its_files_and_queued(desk: Desk) -> None:
    run = desk.start()
    assert desk.store.get_run(run.id) == run
    assert (run.status, run.auto_approve_script) == (RunStatus.CREATED, False)
    assert desk.artifacts.get(source_key(run.id, "snails.md")) == b"Snails are slow."
    assert desk.queue.runs == [run.id]
    first = desk.store.list_events(run.id)[0]
    assert (first.actor, first.event) == ("mara", "run_created")


def test_files_of_a_run_that_was_not_started_do_not_stay(desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:
    put, sources = desk.artifacts.put, [SourceFile(name=name, data=b"Snails") for name in ("a.md", "b.md", "c.md")]

    def put_two(key: str, data: bytes, content_type: str) -> None:
        if key.endswith("c.md"):
            raise ArtifactStoreUnavailable("SlowDown")
        put(key, data, content_type)

    monkeypatch.setattr(desk.artifacts, "put", put_two)
    with pytest.raises(ArtifactStoreUnavailable, match="SlowDown"):
        desk.service.start(REQUEST, sources, "mara")
    assert desk.artifacts.list_keys("runs/") == []
    assert desk.queue.runs == []


def test_files_go_when_the_run_was_not_saved(desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*_: object) -> None:
        raise OperationalError("INSERT", {}, Exception("connection lost"))

    monkeypatch.setattr(desk.store, "create_run", fail)
    with pytest.raises(OperationalError):
        desk.start()
    assert desk.artifacts.list_keys("runs/") == []


def test_files_stay_when_the_run_was_saved_but_the_answer_got_lost(desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:
    create_run = desk.store.create_run

    def lose_the_answer(run: FilmRun, step: Step) -> None:
        create_run(run, step)
        raise OperationalError("COMMIT", {}, Exception("connection lost"))

    monkeypatch.setattr(desk.store, "create_run", lose_the_answer)
    with pytest.raises(OperationalError):
        desk.start()
    assert len(desk.artifacts.list_keys("runs/")) == 1


@pytest.mark.parametrize("broken", ["the storage", "the database"])
def test_a_clean_up_that_fails_does_not_hide_the_reason(
    desk: Desk, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, broken: str
) -> None:
    def fail(error: Exception) -> Callable[..., None]:
        def raise_it(*_: object) -> None:
            raise error

        return raise_it

    monkeypatch.setattr(desk.store, "create_run", fail(OSError("the first reason")))
    if broken == "the storage":
        monkeypatch.setattr(desk.artifacts, "delete", fail(ArtifactStoreUnavailable("SlowDown")))
    else:
        monkeypatch.setattr(desk.store, "get_run", fail(OperationalError("SELECT", {}, Exception("secret"))))
    with pytest.raises(OSError, match="the first reason"):
        desk.start()
    assert "stay" in caplog.text
    assert "secret" not in caplog.text


def test_a_decision_is_saved_and_queued(desk: Desk) -> None:
    run, command = desk.waiting(), ApproveScript(script_version=1)
    desk.service.review(run.id, command, "mara")
    assert desk.store.get_review(run.id, 1) == ScriptReview(command=command, actor="mara")
    assert desk.queue.runs == [run.id]
    assert desk.store.get_run(run.id).status is RunStatus.AWAITING_APPROVAL  # the workflow acts on it, not the request


def test_a_second_decision_is_refused(desk: Desk) -> None:
    run = desk.waiting()
    desk.service.review(run.id, ApproveScript(script_version=1), "mara")
    with pytest.raises(AlreadyRecorded):
        desk.service.review(run.id, RejectScript(script_version=1, reason="no"), "tomas")
    assert len(desk.queue.runs) == 1


def test_an_edit_that_does_not_fit_is_not_saved(desk: Desk) -> None:
    run = desk.waiting()
    scene = evolve(make_scene(), id="s09")
    with pytest.raises(EditRefused, match="the script has no scene s09"):
        desk.service.review(run.id, EditScript(script_version=1, scenes=(scene,)), "mara")
    assert desk.store.get_review(run.id, 1) is None
    assert desk.queue.runs == []


def test_nothing_is_decided_before_the_script_waits(desk: Desk) -> None:
    run = desk.start()
    with pytest.raises(StaleReview):
        desk.service.review(run.id, ApproveScript(script_version=1), "mara")
