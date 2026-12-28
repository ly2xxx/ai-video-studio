"""What a person is told about a run, for every status there is."""

import pytest

from studio.domain import JobStatus as Job
from studio.domain import (
    NextAction,
    OutcomePath,
    RenderErrorKind,
    RenderFailure,
    RenderJob,
    RetryState,
    RunStatus,
    next_step,
)
from tests.builders import NOW, make_job, make_run

CANCEL, RESUME = NextAction.CANCEL, NextAction.RESUME_SCENE


def scene(number: int, status: Job, version: int = 1, message: str = "no") -> RenderJob:
    """A job as a worker leaves it."""
    kind, retry, failure = RenderErrorKind.RATE_LIMITED, None, None
    if status is Job.RETRY_SCHEDULED:
        retry = RetryState(
            idempotency_key=make_job().idempotency_key,
            attempt=2,
            max_attempts=5,
            last_error_kind=kind,
            last_error=message,
            next_attempt_at=NOW,
        )
    if status is Job.HUMAN_TAKEOVER:
        failure = RenderFailure(kind=kind, message=message)
    return make_job(
        id=f"job-{number}-{version}",
        scene_id=f"s{number:02}",
        script_version=version,
        status=status,
        retry=retry,
        failure=failure,
        provider_called=status is not Job.PENDING,
    )


DONE, STUCK = scene(1, Job.SUCCEEDED), scene(2, Job.HUMAN_TAKEOVER, message="the prompt was blocked")
AGAIN = scene(2, Job.PENDING, version=2)

CASES = {
    "created": (RunStatus.CREATED, (), "being written", "You will be asked", [CANCEL]),
    "drafting": (RunStatus.DRAFTING, (), "being written", "You will be asked", [CANCEL]),
    "waiting": (RunStatus.AWAITING_APPROVAL, (), "your decision", "Read version 1", [NextAction.REVIEW_SCRIPT, CANCEL]),
    "rendering": (RunStatus.RENDERING, (DONE, AGAIN), "1 of 2 scenes", "put together when", [CANCEL]),
    "stuck": (
        RunStatus.HUMAN_TAKEOVER,
        (DONE, STUCK),
        "needs you",
        "Scene s02: the prompt was blocked. 1 of 2",
        [RESUME, CANCEL],
    ),
    "assembling": (RunStatus.ASSEMBLING, (DONE,), "put together", "1 of 1 clips", [CANCEL]),
    "completed": (RunStatus.COMPLETED, (DONE,), "ready", "1 scenes", [NextAction.WATCH_FILM]),
    "stopped": (RunStatus.STOPPED_WITHOUT_RENDER, (), "before anything", "too slow. No video was paid for.", []),
    "cancelled": (RunStatus.CANCELLED, (DONE, AGAIN), "cancelled", "1 of 2 clips are finished and kept", []),
    "failed": (RunStatus.FAILED, (), "failed", "too slow. No clip was made.", []),
}


def test_every_status_has_an_answer() -> None:
    assert {status for status, *_ in CASES.values()} == set(RunStatus)


@pytest.mark.parametrize(("status", "jobs", "headline", "detail", "actions"), CASES.values(), ids=CASES)
def test_a_person_learns_what_happened_and_what_to_do(
    status: RunStatus, jobs: tuple[RenderJob, ...], headline: str, detail: str, actions: list[NextAction]
) -> None:
    told = next_step(make_run(status=status, script_version=1, stop_reason="too slow"), jobs)
    assert headline in told.headline
    assert detail in told.detail
    assert list(told.actions) == actions
    assert told.provider_called is bool(jobs)


def test_answer_lost_waiting_detail() -> None:
    failure = RenderFailure(kind=RenderErrorKind.ANSWER_LOST, message="it may be paid already")
    lost = make_job(scene_id="s02", status=Job.HUMAN_TAKEOVER, failure=failure)
    told = next_step(make_run(status=RunStatus.HUMAN_TAKEOVER, script_version=1), [DONE, lost])
    look = "Look for the clip in the provider's account, then render the scene again, changed or as it is."
    assert told.detail.endswith(look)
    assert "Change the prompt" not in told.detail


LOOK = "Look for the clip in the provider's account, then render the scene again, changed or as it is."
CHANGE = "Change the prompt or the model to go on."
AS_IT_IS = (
    "The provider may have billed an earlier order, and a new one is billed again."
    " Render the scene again, as it is or changed."
)


def advice(*kinds: str | None) -> str:
    """The end of what a person is told when a finished scene and some that wait went wrong like this."""
    failures = [kind and RenderFailure(kind=RenderErrorKind(kind), message="no clip") for kind in kinds]
    waiting = [
        make_job(scene_id=f"s{n:02}", status=Job.HUMAN_TAKEOVER, failure=failure or None)
        for n, failure in enumerate(failures, start=2)
    ]
    run = make_run(status=RunStatus.HUMAN_TAKEOVER, script_version=1, stop_reason="no clip")
    return next_step(run, [DONE, *waiting]).detail


def test_human_takeover_prefers_answer_lost_sentence() -> None:
    assert advice("content_moderation", "answer_lost").endswith(LOOK)
    assert advice("timeout", "answer_lost").endswith(LOOK)


@pytest.mark.parametrize("kind", ["content_moderation", None])
def test_human_takeover_change_sentence_for_needing_change_or_no_failure(kind: str | None) -> None:
    assert advice(kind).endswith(CHANGE)


@pytest.mark.parametrize("kinds", [["server_error"], ["provider_rejected", "timeout"]])
def test_human_takeover_render_again_sentence_for_only_non_change_failures(kinds: list[str]) -> None:
    assert advice(*kinds).endswith(AS_IT_IS)


def test_human_takeover_mixed_jobs_use_change_sentence() -> None:
    assert advice("content_moderation", "timeout").endswith(CHANGE)


def test_a_retry_is_a_path_of_its_own() -> None:
    run = make_run(status=RunStatus.RENDERING, script_version=1)
    told = next_step(run, [DONE, scene(2, Job.RETRY_SCHEDULED, message="busy")])
    assert told.path is OutcomePath.RETRY_WITH_SAME_IDEMPOTENCY_KEY
    assert told.detail == "Scene s02 is tried again under the same key, attempt 2 of 5: busy."
    assert next_step(run, [DONE]).path is None


def test_the_provider_was_called_even_if_only_for_the_job_before() -> None:
    run = make_run(status=RunStatus.RENDERING, script_version=2)
    assert next_step(run, [STUCK, AGAIN]).provider_called
    assert not next_step(run, [AGAIN]).provider_called


@pytest.mark.parametrize("reason", ["too slow", "too slow.", " too slow. "])
def test_a_reason_ends_with_one_full_stop(reason: str) -> None:
    told = next_step(make_run(status=RunStatus.STOPPED_WITHOUT_RENDER, stop_reason=reason), ())
    assert told.detail == "too slow. No video was paid for."
