"""From the clips to the film, and what a person can do when it doesn't get there."""

import tempfile
from collections.abc import Callable
from itertools import count
from pathlib import Path

import pytest
from langchain_core.runnables import RunnableConfig
from sqlalchemy import Engine, event

from studio.artifacts import ArtifactStoreUnavailable, captions_key, film_key
from studio.domain import (
    OutcomePath,
    RunStatus,
)
from studio.ffmpeg import FfmpegStopped
from studio.film.joiner import AssemblyFailed
from tests.graph.scenes import STEP, advance, film, rendering, succeed
from tests.graph.studio import SNAILS, Studio
from tests.graph.test_crashes import Bomb, Crash


@pytest.fixture(autouse=True)
def scratch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "scratch"
    folder.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(folder))
    return folder


def test_the_film_is_made_when_every_scene_has_its_clip(studio: Studio, scratch: Path) -> None:
    run = rendering(studio)
    succeed(studio, run, "s01", "s03")
    assert advance(studio, run).status is RunStatus.RENDERING
    succeed(studio, run, "s02")
    assert studio.queue.runs[-1] == run.id
    done = advance(studio, run)
    assert (done.status, done.outcome) == (RunStatus.COMPLETED, OutcomePath.SUCCESS)
    assert done.film_key == film_key(run.id, 1)
    assert film(studio, run) == "1280x720: s01 v1 for 8s, s02 v1 for 8s, s03 v1 for 8s"
    captions = studio.artifacts.get(captions_key(run.id, 1)).decode()
    assert captions.count(" --> ") == 3
    assert studio.store.get_script(run.id).scenes[2].narration in captions
    assert list(scratch.iterdir()) == []
    assert studio.events(run)[-2:] == ["assembling_started", "film_completed"]


def test_clips_that_make_no_film_end_the_run_and_stay(studio: Studio, scratch: Path) -> None:
    run = rendering(studio)
    succeed(studio, run, "s01", "s02", "s03")
    studio.joiner.error = AssemblyFailed("the clips can't be joined: no luck")
    failed = advance(studio, run)
    assert (failed.status, failed.stop_reason) == (RunStatus.FAILED, "the clips can't be joined: no luck")
    assert list(scratch.iterdir()) == []


def test_a_film_that_could_not_be_made_just_now_is_made_later(studio: Studio) -> None:
    run = rendering(studio)
    succeed(studio, run, "s01", "s02", "s03")
    studio.joiner.error = FfmpegStopped("FFmpeg did not finish within 300 seconds")
    with pytest.raises(FfmpegStopped):
        studio.runner.advance(run.id)
    assert studio.store.get_run(run.id).status is RunStatus.ASSEMBLING
    studio.joiner.error = None
    assert advance(studio, run).status is RunStatus.COMPLETED


def test_a_run_of_an_older_workflow_gets_its_film(studio: Studio) -> None:
    """That one ended with the renders, so its bookmark is at the end."""
    run = rendering(studio)
    config: RunnableConfig = {"configurable": {"thread_id": run.id}}
    studio.graph.update_state(config, None, as_node="finalize")
    assert studio.graph.get_state(config).tasks == ()
    assert advance(studio, run).status is RunStatus.RENDERING
    succeed(studio, run, "s01", "s02", "s03")
    assert advance(studio, run).status is RunStatus.COMPLETED
    assert len(studio.store.list_jobs(run.id)) == 3


def test_a_clip_that_is_gone_ends_the_run(studio: Studio) -> None:
    run = rendering(studio)
    succeed(studio, run, "s01", "s02", "s03")
    studio.artifacts.delete([studio.store.list_results(run.id)[0].clip_key])
    failed = advance(studio, run)
    assert failed.status is RunStatus.FAILED
    assert "there is no artifact" in (failed.stop_reason or "")


def test_a_storage_that_is_away_is_waited_for(studio: Studio, monkeypatch: pytest.MonkeyPatch) -> None:
    run = rendering(studio)
    succeed(studio, run, "s01", "s02", "s03")

    def away(*_: object) -> None:
        raise ArtifactStoreUnavailable("no answer")

    with monkeypatch.context() as storage:
        storage.setattr(studio.artifacts, "put_file", away)
        with pytest.raises(ArtifactStoreUnavailable):
            studio.runner.advance(run.id)
    assert studio.store.get_run(run.id).status is RunStatus.ASSEMBLING
    assert advance(studio, run).status is RunStatus.COMPLETED


def test_a_crash_at_any_moment_leaves_one_film(engine: Engine) -> None:
    for crash_at in count(1):
        bomb = Bomb(crash_at)
        studio = Studio(engine)
        run = rendering(studio)
        succeed(studio, run, "s01", "s02", "s03")
        event.listen(engine, "commit", bomb.tick)
        bomb.armed = True
        try:
            studio.runner.advance(run.id)
        except Crash:
            studio.restart()
        bomb.armed = False
        event.remove(engine, "commit", bomb.tick)
        assert advance(studio, run).status is RunStatus.COMPLETED
        assert studio.events(run).count("film_completed") == 1
        if not bomb.went_off:
            break
    assert crash_at > 2


@pytest.mark.parametrize("busy", ["index", "writer", "policy"])
def test_nothing_more_is_done_for_a_run_that_is_cancelled(studio: Studio, busy: str) -> None:
    run, cancelled = studio.create(SNAILS, auto_approve_script=True), list[str]()

    def cancel_first[**P, R](work: Callable[P, R]) -> Callable[P, R]:
        def wrapped(*args: P.args, **kwargs: P.kwargs) -> R:
            studio.store.transition(run.id, RunStatus.CANCELLED, STEP)
            cancelled.append(run.id)
            return work(*args, **kwargs)

        return wrapped

    worker, name = {
        "index": (studio.index, "retrieve"),
        "writer": (studio.writer, "write"),
        "policy": (studio.policy, "evaluate"),
    }[busy]
    setattr(worker, name, cancel_first(getattr(worker, name)))
    assert advance(studio, run).status is RunStatus.CANCELLED
    assert cancelled == [run.id]
    assert len(studio.writer.requests) == (0 if busy == "index" else 1)
    assert studio.store.list_jobs(run.id) == ()
    assert studio.queue.renders == []
