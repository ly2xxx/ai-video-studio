"""Tells a person why a run is where it is, and what they can do about it."""

from collections.abc import Sequence
from enum import StrEnum
from typing import assert_never
from unicodedata import category

from studio.domain.base import DomainModel, Text
from studio.domain.enums import JobStatus, OutcomePath, RenderErrorKind, RunStatus
from studio.domain.render import RenderJob, newest_jobs, takeover_reason
from studio.domain.run import FilmRun


class NextAction(StrEnum):
    REVIEW_SCRIPT = "review_script"
    RESUME_SCENE = "resume_scene"
    WATCH_FILM = "watch_film"
    CANCEL = "cancel"


class NextStep(DomainModel):
    path: OutcomePath | None
    """Which of the four ways the run is on, once it is on one."""
    headline: Text
    detail: Text
    provider_called: bool
    """Whether a video provider was asked for anything, which it may have billed."""
    actions: tuple[NextAction, ...]


def next_step(run: FilmRun, jobs: Sequence[RenderJob]) -> NextStep:
    """Worked out from what is stored, so that everybody who asks gets the same answer. `jobs` are all of the run's."""
    called = any(job.provider_called for job in jobs)
    newest = newest_jobs(jobs)
    done = sum(job.status is JobStatus.SUCCEEDED for job in newest)
    kept = f"{done} of {len(newest)} clips are finished and kept." if newest else "No clip was made."

    def step(headline: str, detail: str, *actions: NextAction, path: OutcomePath | None = run.outcome) -> NextStep:
        return NextStep(path=path, headline=headline, detail=detail, provider_called=called, actions=actions)

    match run.status:
        case RunStatus.CREATED | RunStatus.DRAFTING:
            return step("The script is being written", "You will be asked when it is ready.", NextAction.CANCEL)
        case RunStatus.AWAITING_APPROVAL:
            detail = f"Read version {run.script_version}. Nothing is rendered before you approve it."
            return step("The script waits for your decision", detail, NextAction.REVIEW_SCRIPT, NextAction.CANCEL)
        case RunStatus.RENDERING:
            headline = f"{done} of {len(newest)} scenes are rendered"
            if retries := _retries(newest):
                path = OutcomePath.RETRY_WITH_SAME_IDEMPOTENCY_KEY
                return step(headline, retries, NextAction.CANCEL, path=path)
            return step(headline, "The film is put together when all of them are there.", NextAction.CANCEL)
        case RunStatus.HUMAN_TAKEOVER:
            why = _sentence(takeover_reason(jobs) or run.stop_reason)
            detail = f"{why} {kept} {_what_to_do(newest)}"
            return step("A scene needs you", detail, NextAction.RESUME_SCENE, NextAction.CANCEL)
        case RunStatus.ASSEMBLING:
            return step("The film is being put together", kept, NextAction.CANCEL)
        case RunStatus.COMPLETED:
            return step("The film is ready", f"It has {len(newest)} scenes.", NextAction.WATCH_FILM)
        case RunStatus.STOPPED_WITHOUT_RENDER:
            return step("Stopped before anything was rendered", f"{_sentence(run.stop_reason)} No video was paid for.")
        case RunStatus.CANCELLED:
            return step("The run was cancelled", kept)
        case RunStatus.FAILED:
            return step("The run failed", f"{_sentence(run.stop_reason)} {kept}")
        case _:
            assert_never(run.status)


def _what_to_do(jobs: Sequence[RenderJob]) -> str:
    failures = [job.failure for job in jobs if job.status is JobStatus.HUMAN_TAKEOVER]
    if any(failure and failure.kind is RenderErrorKind.ANSWER_LOST for failure in failures):
        return "Look for the clip in the provider's account, then render the scene again, changed or as it is."
    if not failures or any(failure is None or failure.kind.needs_a_change for failure in failures):
        return "Change the prompt or the model to go on."
    billed = "The provider may have billed an earlier order, and a new one is billed again."
    return f"{billed} Render the scene again, as it is or changed."


def _sentence(reason: str | None) -> str:
    """A person or a provider wrote it, with a full stop or without."""
    text = (reason or "nobody said why").strip()
    return text if category(text[-1]) == "Po" else f"{text}."


def _retries(jobs: Sequence[RenderJob]) -> str:
    waiting = [job for job in jobs if job.status is JobStatus.RETRY_SCHEDULED and job.retry is not None]
    return " ".join(
        f"Scene {job.scene_id} is tried again under the same key,"
        f" attempt {job.retry.attempt} of {job.retry.max_attempts}: {_sentence(job.retry.last_error)}"
        for job in waiting
        if job.retry is not None
    )
