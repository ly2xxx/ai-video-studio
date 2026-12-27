"""The process may die at any moment. A run that is taken up again ends as if nothing had happened."""

from contextlib import suppress
from itertools import count
from typing import Any

import pytest
from langgraph.checkpoint.base import Checkpoint
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import Engine, event

from studio.artifacts import ArtifactNotFound, InMemoryArtifactStore
from studio.domain import EditScript, FilmRun, ReviseScript, RunStatus, evolve
from studio.store.run_store import Step
from tests.graph.studio import SNAILS, Studio, approve, assert_rendering


class Crash(BaseException):
    """The process dies. It is no `Exception`, so that nothing can catch it."""


class Bomb:
    """Goes off when something happens for the nth time while the worker is busy."""

    def __init__(self, crash_at: int) -> None:
        self.left = crash_at
        self.armed = False

    def tick(self, *_: object) -> None:
        if self.armed:
            self.left -= 1
            if self.left == 0:
                raise Crash

    @property
    def went_off(self) -> bool:
        return self.left <= 0


class CrashingSaver(InMemorySaver):
    """Dies instead of writing a checkpoint: a step's work is done, and the workflow doesn't remember it."""

    def __init__(self, bomb: Bomb) -> None:
        super().__init__()
        self._bomb = bomb

    def put(self, config: Any, checkpoint: Checkpoint, metadata: Any, new_versions: Any) -> Any:
        self._bomb.tick()
        return super().put(config, checkpoint, metadata, new_versions)


def advance_after_crashes(studio: Studio, run: FilmRun, bomb: Bomb) -> FilmRun:
    bomb.armed = True
    try:
        studio.runner.advance(run.id)
    except Crash:
        studio.restart()
        studio.runner.advance(run.id)
    bomb.armed = False
    return studio.store.get_run(run.id)


def take_the_long_way(studio: Studio, bomb: Bomb) -> None:
    """A run that is written, revised, edited and approved. Wherever it crashes, it ends the same."""
    run = advance_after_crashes(studio, studio.create(SNAILS), bomb)
    studio.service.review(run.id, ReviseScript(script_version=1, feedback="more rain"), "mara")
    run = advance_after_crashes(studio, run, bomb)
    scene = evolve(studio.store.get_script(run.id).scenes[0], narration="By hand.")
    studio.service.review(run.id, EditScript(script_version=2, scenes=(scene,)), "mara")
    run = advance_after_crashes(studio, run, bomb)
    studio.service.review(run.id, approve(3), "mara")
    run = advance_after_crashes(studio, run, bomb)
    assert_rendering(studio, run, version=3)
    assert studio.store.get_script(run.id).scenes[0] == scene


def test_a_crash_between_two_steps_changes_nothing(engine: Engine) -> None:
    for crash_at in count(1):
        bomb = Bomb(crash_at)
        studio = Studio(engine, CrashingSaver(bomb))
        take_the_long_way(studio, bomb)
        assert len(studio.writer.requests) == 2
        if not bomb.went_off:
            break
    assert crash_at > 10


def test_a_decision_that_comes_before_the_run_is_taken_up_again_is_acted_on(engine: Engine) -> None:
    """The script is there to be read, and the worker died before it remembered that it waits. One message is enough."""
    decided = 0
    for crash_at in count(1):
        bomb = Bomb(crash_at)
        studio = Studio(engine, CrashingSaver(bomb))
        run, bomb.armed = studio.create(SNAILS), True
        with suppress(Crash):
            studio.runner.advance(run.id)
        bomb.armed = False
        if studio.store.get_run(run.id).status is RunStatus.AWAITING_APPROVAL:
            studio.service.review(run.id, approve(), "mara")
            studio.restart()
            studio.runner.advance(run.id)
            assert_rendering(studio, studio.store.get_run(run.id), version=1)
            decided += 1
        if not bomb.went_off:
            break
    assert decided > 1


def lose_the_checkpoints(studio: Studio) -> None:
    studio.checkpointer = InMemorySaver()
    studio.restart()


def test_without_its_checkpoints_a_run_goes_on_from_what_is_saved(engine: Engine) -> None:
    studio = Studio(engine)
    run = studio.start()
    lose_the_checkpoints(studio)
    run = studio.review(run, ReviseScript(script_version=1, feedback="more rain"))
    assert (run.status, run.script_version) == (RunStatus.AWAITING_APPROVAL, 2)
    lose_the_checkpoints(studio)
    run = studio.review(run, approve(2))
    assert_rendering(studio, run, version=2)
    assert len(studio.writer.requests) == 2


def test_a_step_that_is_repeated_does_not_undo_what_came_after_it(engine: Engine) -> None:
    studio = Studio(engine)
    run = studio.review(studio.start(), approve())
    step = Step(actor="worker", node="render_scene", event="human_takeover")
    studio.store.transition(run.id, RunStatus.HUMAN_TAKEOVER, step)
    lose_the_checkpoints(studio)
    studio.runner.advance(run.id)
    assert studio.store.get_run(run.id).status is RunStatus.HUMAN_TAKEOVER
    assert len(studio.store.list_jobs(run.id)) == 3


def test_a_crash_in_the_middle_of_a_step_changes_nothing(engine: Engine) -> None:
    """The process dies instead of saving something. Only a script that wasn't saved is asked for again."""
    for crash_at in count(1):
        bomb = Bomb(crash_at)
        event.listen(engine, "commit", bomb.tick)
        studio = Studio(engine)
        take_the_long_way(studio, bomb)
        event.remove(engine, "commit", bomb.tick)
        assert len(studio.writer.requests) <= 3
        if not bomb.went_off:
            break
    assert crash_at > 10


def test_a_file_that_is_gone_ends_the_run(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    """No other try brings it back. While the storage is away, a run waits instead."""
    studio = Studio(engine)
    run = studio.create(SNAILS)

    def gone(_: InMemoryArtifactStore, key: str) -> bytes:
        raise ArtifactNotFound(key)

    monkeypatch.setattr(InMemoryArtifactStore, "get", gone)
    studio.runner.advance(run.id)
    assert studio.store.get_run(run.id).status is RunStatus.FAILED
