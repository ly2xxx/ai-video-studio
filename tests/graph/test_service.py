"""What a request saves and queues, before any worker has seen it."""

import pytest
from sqlalchemy import Engine

from studio.artifacts import InMemoryArtifactStore, source_key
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
from studio.store import make_session_factory
from studio.store.run_store import AlreadyRecorded, RunStore, StaleReview, Step
from tests.builders import make_scene, make_script, make_video_model
from tests.graph.queue import Queue

NODE = Step(actor="agent", node="test", event="test")


class Desk:
    def __init__(self, engine: Engine) -> None:
        self.store, self.artifacts, self.queue = (
            RunStore(make_session_factory(engine)),
            InMemoryArtifactStore(),
            Queue(),
        )
        self.service = RunService(self.store, self.artifacts, self.queue)

    def start(self) -> FilmRun:
        request = NewRun(brief="A film about a snail.", script_model="mock", video_model=make_video_model())
        return self.service.start(request, [SourceFile(name="snails.md", data=b"Snails are slow.")], "mara")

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
