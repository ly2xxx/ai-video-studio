"""What a person can do when a run doesn't get to its film: change a scene, or cancel."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from sqlalchemy import Engine

from studio.artifacts import ArtifactStoreUnavailable, captions_key, film_key
from studio.domain import (
    CompensationKind,
    CompensationStatus,
    FilmRun,
    InvalidTransition,
    JobStatus,
    RenderErrorKind,
    RunStatus,
    evolve,
)
from studio.film.joiner import AssemblyFailed
from studio.graph.service import NothingChanged, PolicyDenied, SceneChange
from studio.policy import load_rules
from studio.store.run_store import NotStuck
from studio.worker.compensation import Compensator
from tests.builders import make_video_model
from tests.graph.scenes import STEP, advance, fail, film, newest, rendering, save_clip, succeed
from tests.graph.studio import Studio


def test_only_the_scene_with_a_new_prompt_is_rendered_again(studio: Studio) -> None:
    run = rendering(studio)
    succeed(studio, run, "s01")
    fail(studio, run, "s02")
    succeed(studio, run, "s03")
    assert studio.store.get_run(run.id).status is RunStatus.HUMAN_TAKEOVER
    first = newest(studio, run, "s02")
    studio.queue.renders.clear()

    studio.service.take_over(run.id, "s02", SceneChange(prompt="A quiet road."), "mara")
    going = studio.store.get_run(run.id)
    assert (going.status, going.script_version) == (RunStatus.RENDERING, 2)
    assert (going.stop_reason, going.outcome) == (None, None)
    second = newest(studio, run, "s02")
    assert second.idempotency_key != first.idempotency_key
    assert studio.queue.renders == [second.id]
    before, after = studio.store.get_script(run.id, 1), studio.store.get_script(run.id, 2)
    assert after.scenes[1] == evolve(before.scenes[1], prompt="A quiet road.")
    assert (after.scenes[0], after.scenes[2]) == (before.scenes[0], before.scenes[2])
    grant = studio.store.latest_approval(run.id)
    assert grant is not None
    assert (grant.script_version, grant.actor) == (2, "mara")

    succeed(studio, run, "s02")
    assert advance(studio, run).status is RunStatus.COMPLETED
    assert film(studio, run, version=2) == "1280x720: s01 v1 for 8s, s02 v2 for 8s, s03 v1 for 8s"


def test_the_clip_of_a_scene_that_was_given_up_is_not_in_the_film(studio: Studio) -> None:
    """Its worker died between the clip and the job's end, and later the provider had forgotten the job."""
    run = rendering(studio)
    first = newest(studio, run, "s02")
    save_clip(studio, run, first)
    fail(studio, run, "s02")
    studio.service.take_over(run.id, "s02", SceneChange(prompt="A quiet road."), "mara")
    succeed(studio, run, "s01", "s03")
    assert advance(studio, run).status is RunStatus.RENDERING
    succeed(studio, run, "s02")
    assert advance(studio, run).status is RunStatus.COMPLETED
    assert film(studio, run, version=2) == "1280x720: s01 v1 for 8s, s02 v2 for 8s, s03 v1 for 8s"


def test_a_scene_can_get_another_model(studio: Studio) -> None:
    run = rendering(studio)
    fail(studio, run, "s02")
    other = make_video_model(profile="other", model="other-video")
    studio.service.take_over(run.id, "s02", SceneChange(video_model=other), "mara")
    assert newest(studio, run, "s02").video_model == other
    assert newest(studio, run, "s01").video_model == run.video_model
    assert studio.store.get_script(run.id).scenes == studio.store.get_script(run.id, 1).scenes


def test_the_run_waits_until_no_scene_needs_a_person(studio: Studio) -> None:
    run = rendering(studio)
    fail(studio, run, "s01", "s02")
    studio.service.take_over(run.id, "s01", SceneChange(prompt="A road."), "mara")
    waiting = studio.store.get_run(run.id)
    assert (waiting.status, waiting.stop_reason) == (RunStatus.HUMAN_TAKEOVER, "Scene s02: blocked")
    succeed(studio, run, "s01", "s03")
    assert advance(studio, run).status is RunStatus.HUMAN_TAKEOVER
    studio.service.take_over(run.id, "s02", SceneChange(prompt="A hill."), "bo")
    assert studio.store.get_run(run.id).status is RunStatus.RENDERING
    succeed(studio, run, "s02")
    assert advance(studio, run).status is RunStatus.COMPLETED


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        (SceneChange(prompt="A lot of gore."), "scene s02 has the term 'gore'"),
        (SceneChange(video_model=make_video_model(model="gold", cost_per_second_usd=9)), "rendering costs about"),
    ],
)
def test_a_change_that_policy_denies_is_refused(studio: Studio, change: SceneChange, problem: str) -> None:
    run = rendering(studio)
    fail(studio, run, "s02")
    before, jobs = studio.store.get_run(run.id), studio.store.list_jobs(run.id)
    with pytest.raises(PolicyDenied, match=problem):
        studio.service.take_over(run.id, "s02", change, "mara")
    assert (studio.store.get_run(run.id), studio.store.list_jobs(run.id)) == (before, jobs)
    assert studio.events(run)[-1] == "takeover_denied"


def test_only_the_dear_scene_is_reckoned_at_its_own_price(engine: Engine) -> None:
    """Three scenes of 4 seconds: two at $0.05 and one at $0.50 a second make $2.40. All at $0.50 would be $6."""
    studio = Studio(engine, rules=evolve(load_rules(), auto_approve_budget_usd="1", max_render_cost_usd="2.40"))
    run = rendering(studio)
    fail(studio, run, "s02", provider_called=False)
    dear = make_video_model(model="dear", cost_per_second_usd="0.50")
    studio.service.take_over(run.id, "s02", SceneChange(video_model=dear), "mara")
    decision = studio.store.latest_policy(run.id)
    assert decision is not None
    assert f"{decision.estimated_render_cost_usd:.2f}" == "2.40"


def test_what_was_given_up_counts_too(engine: Engine) -> None:
    """Three scenes for $0.20 each. After two more tries of one of them, $1 may be spent."""
    studio = Studio(engine, rules=evolve(load_rules(), auto_approve_budget_usd="0.80", max_render_cost_usd="0.80"))
    run = rendering(studio)
    fail(studio, run, "s02", provider_called=False)
    studio.service.take_over(run.id, "s02", SceneChange(prompt="A road."), "mara")
    fail(studio, run, "s02")
    studio.service.take_over(run.id, "s02", SceneChange(prompt="A hill."), "mara")
    decision = studio.store.latest_policy(run.id)
    assert decision is not None
    assert f"{decision.estimated_render_cost_usd:.2f}" == "0.80"
    fail(studio, run, "s02")
    with pytest.raises(PolicyDenied, match=r"about \$1\.00; the most is \$0\.80"):
        studio.service.take_over(run.id, "s02", SceneChange(prompt="A lane."), "mara")


def test_a_scene_that_waits_for_nobody_cannot_be_taken_over(studio: Studio) -> None:
    run = rendering(studio)
    fail(studio, run, "s02")
    for scene_id in ("s01", "s09"):
        with pytest.raises(NotStuck, match=scene_id):
            studio.service.take_over(run.id, scene_id, SceneChange(prompt="A road."), "mara")
    same = studio.store.get_script(run.id).scenes[1].prompt
    with pytest.raises(NothingChanged):
        studio.service.take_over(run.id, "s02", SceneChange(prompt=same), "mara")


def test_a_run_that_was_cancelled_stays_as_it_is(studio: Studio) -> None:
    run = stuck(studio)
    studio.service.cancel(run.id, "mara")
    events = studio.store.list_events(run.id)
    with pytest.raises(NotStuck):
        studio.service.take_over(run.id, "s02", SceneChange(prompt="A lot of gore."), "mara")
    assert studio.store.list_events(run.id) == events


def test_two_people_take_over_one_scene_and_one_is_heard(studio: Studio) -> None:
    run = rendering(studio)
    fail(studio, run, "s02")

    def take_over(prompt: str) -> str:
        try:
            studio.service.take_over(run.id, "s02", SceneChange(prompt=prompt), "mara")
        except NotStuck:
            return "refused"
        return "taken"

    with ThreadPoolExecutor(2) as people:
        answers = list(people.map(take_over, ["A road.", "A hill."]))
    assert sorted(answers) == ["refused", "taken"]
    assert studio.store.get_run(run.id).script_version == 2
    assert len(studio.store.list_jobs(run.id)) == 4


# Cancelling, and what is left behind


def test_a_run_that_fails_at_the_end_says_what_it_leaves(studio: Studio) -> None:
    run = rendering(studio)
    succeed(studio, run, "s01", "s02", "s03")
    studio.joiner.error = AssemblyFailed("no luck")
    assert advance(studio, run).status is RunStatus.FAILED
    kept, half_done = sorted(studio.store.list_compensations(run.id), key=lambda task: task.status)
    assert (kept.kind, kept.status) == (CompensationKind.KEEP_CLIPS, CompensationStatus.DONE)
    assert len(kept.object_keys) == 3
    assert (half_done.kind, half_done.status) == (CompensationKind.DELETE_OBJECTS, CompensationStatus.PENDING)


def compensator(studio: Studio) -> Compensator:
    return Compensator(studio.store, studio.artifacts, studio.lock)


def waiting(studio: Studio) -> FilmRun:
    return studio.start()


def stuck(studio: Studio) -> FilmRun:
    run = rendering(studio)
    fail(studio, run, "s02")
    return run


@pytest.mark.parametrize("get_there", [Studio.create, waiting, rendering, stuck])
def test_a_run_is_cancelled_wherever_it_is(studio: Studio, get_there: Callable[[Studio], FilmRun]) -> None:
    run = get_there(studio)
    studio.service.cancel(run.id, "mara")
    assert advance(studio, run).status is RunStatus.CANCELLED
    assert studio.store.list_events(run.id)[-1].actor == "mara"
    assert studio.queue.compensations == []
    with pytest.raises(InvalidTransition):
        studio.service.cancel(run.id, "mara")


def test_cancelling_while_the_film_is_made_leaves_no_film(studio: Studio) -> None:
    run = rendering(studio)
    succeed(studio, run, "s01", "s02", "s03")
    put_file = studio.artifacts.put_file

    def cancelled_meanwhile(key: str, path: Path, content_type: str) -> None:
        studio.service.cancel(run.id, "mara")
        put_file(key, path, content_type)

    studio.artifacts.put_file = cancelled_meanwhile  # type: ignore[method-assign]
    assert advance(studio, run).status is RunStatus.CANCELLED
    assert studio.artifacts.exists(film_key(run.id, 1))
    (task_id,) = studio.queue.compensations
    for _ in range(2):
        compensator(studio).carry_out(task_id)
    assert not studio.artifacts.exists(film_key(run.id, 1))
    assert not studio.artifacts.exists(captions_key(run.id, 1))
    assert all(studio.artifacts.exists(clip.clip_key) for clip in studio.store.list_results(run.id))
    assert studio.events(run).count("tidied_up") == 1


def test_a_storage_that_is_away_is_tidied_up_later(studio: Studio, monkeypatch: pytest.MonkeyPatch) -> None:
    run = rendering(studio)
    studio.store.transition(run.id, RunStatus.ASSEMBLING, STEP)
    studio.service.cancel(run.id, "mara")

    def away(*_: object) -> None:
        raise ArtifactStoreUnavailable("no answer")

    with monkeypatch.context() as storage:
        storage.setattr(studio.artifacts, "delete", away)
        with pytest.raises(ArtifactStoreUnavailable):
            compensator(studio).carry_out(studio.queue.compensations[0])
    assert [task.id for task in studio.store.list_pending_compensations()] == studio.queue.compensations
    compensator(studio).carry_out(studio.queue.compensations[0])
    assert studio.store.list_pending_compensations() == ()


@pytest.mark.parametrize("kind", [kind for kind in RenderErrorKind if not kind.needs_a_change])
def test_a_scene_goes_on_as_it_is_when_nothing_was_wrong_with_it(studio: Studio, kind: RenderErrorKind) -> None:
    run = rendering(studio)
    first = newest(studio, run, "s02")
    fail(studio, run, "s02", kind=kind)
    studio.service.take_over(run.id, "s02", SceneChange(), "mara")
    again = newest(studio, run, "s02")
    assert (again.status, again.script_version) == (JobStatus.PENDING, 2)
    assert again.idempotency_key != first.idempotency_key
    assert again.video_model == first.video_model
    before, after = (studio.store.get_script(run.id, version).scenes[1] for version in (1, 2))
    assert after == before


def test_an_unchanged_scene_with_content_moderation_still_needs_a_change(studio: Studio) -> None:
    run = rendering(studio)
    fail(studio, run, "s02", kind=RenderErrorKind.CONTENT_MODERATION)
    with pytest.raises(NothingChanged):
        studio.service.take_over(run.id, "s02", SceneChange(), "mara")
    assert studio.store.get_run(run.id).script_version == 1


def test_an_unchanged_scene_with_no_known_failure_still_needs_a_change(studio: Studio) -> None:
    run = rendering(studio)
    fail(studio, run, "s02")
    studio.store.update_job(evolve(newest(studio, run, "s02"), failure=None), STEP)
    with pytest.raises(NothingChanged):
        studio.service.take_over(run.id, "s02", SceneChange(), "mara")
