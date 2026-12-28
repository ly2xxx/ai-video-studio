"""One paid render of one scene: the job, its retries, its clip, and what is left to tidy up."""

import hashlib
import json
from collections.abc import Iterable
from datetime import datetime
from typing import Annotated

from pydantic import Field, StringConstraints

from studio.domain.base import DomainModel, ScriptVersion, Text, UsdAmount, UtcTime, new_id
from studio.domain.enums import CompensationKind, CompensationStatus, JobStatus, RenderErrorKind
from studio.domain.policy import VideoModelConfig
from studio.domain.script import SceneId

IdempotencyKey = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
Attempt = Annotated[int, Field(ge=1)]


def idempotency_key(run_id: str, script_version: int, scene_id: str, video_model: VideoModelConfig) -> str:
    """The name of one paid job. The same work always has the same name, so who keeps keys bills it once."""
    price = f"{video_model.cost_per_second_usd.normalize():f}"  # 0.05 and 0.050 are one price
    # What the provider does with a key says nothing about the work, and jobs from before must keep their names.
    model = video_model.model_dump(mode="json", exclude={"keeps_idempotency_key"}) | {"cost_per_second_usd": price}
    parts = [run_id, script_version, scene_id, model]
    return hashlib.sha256(json.dumps(parts, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


class RenderFailure(DomainModel):
    kind: RenderErrorKind
    message: Text
    """Safe to show: it has neither the key nor what a provider wrote in its own words."""


class RetryState(DomainModel):
    """Why a job waits, and when it tries again under the same key."""

    idempotency_key: IdempotencyKey
    attempt: Attempt
    max_attempts: Attempt
    last_error_kind: RenderErrorKind
    last_error: Text
    next_attempt_at: UtcTime


class RenderJob(DomainModel):
    id: Text
    run_id: Text
    script_version: ScriptVersion
    scene_id: SceneId
    video_model: VideoModelConfig
    idempotency_key: IdempotencyKey
    status: JobStatus = JobStatus.PENDING
    attempt: Attempt = 1
    provider_job_id: Text | None = None
    retry: RetryState | None = None
    failure: RenderFailure | None = None
    """Why a person has to take over."""
    provider_called: bool = False
    """Whether the provider was asked for this clip, which it may have billed."""
    order_open: bool = False
    """An order was sent, and its answer isn't saved yet. Only for a provider that doesn't keep the key."""
    revision: Annotated[int, Field(ge=1)] = 1
    created_at: UtcTime
    updated_at: UtcTime


def plan_render(
    run_id: str, script_version: int, scene_id: str, video_model: VideoModelConfig, at: datetime
) -> RenderJob:
    return RenderJob(
        id=new_id(),
        run_id=run_id,
        script_version=script_version,
        scene_id=scene_id,
        video_model=video_model,
        idempotency_key=idempotency_key(run_id, script_version, scene_id, video_model),
        created_at=at,
        updated_at=at,
    )


def newest_jobs(jobs: Iterable[RenderJob]) -> tuple[RenderJob, ...]:
    """For each scene the job that counts. A scene gets another one when a person changes it."""
    newest = {job.scene_id: job for job in sorted(jobs, key=lambda job: job.script_version)}
    return tuple(newest[scene_id] for scene_id in sorted(newest))


def takeover_reason(jobs: Iterable[RenderJob]) -> str | None:
    """What went wrong in the scenes that need a person. None when no scene does."""
    stuck = [job for job in newest_jobs(jobs) if job.status is JobStatus.HUMAN_TAKEOVER]
    return "; ".join(f"Scene {job.scene_id}: {job.failure.message}" for job in stuck if job.failure) or None


class RenderResult(DomainModel):
    """A finished clip. It stays when another scene fails, so nobody pays for it again."""

    job_id: Text
    run_id: Text
    scene_id: SceneId
    idempotency_key: IdempotencyKey
    clip_key: Text
    duration_seconds: Annotated[float, Field(gt=0, allow_inf_nan=False)]
    cost_usd: UsdAmount
    created_at: UtcTime


def clips_that_count(jobs: Iterable[RenderJob], results: Iterable[RenderResult]) -> dict[str, RenderResult]:
    """By scene. A scene that was changed can have an older clip, too, which was saved just before a crash."""
    by_job = {result.job_id: result for result in results}
    return {job.scene_id: by_job[job.id] for job in newest_jobs(jobs) if job.id in by_job}


class CompensationTask(DomainModel):
    """What a cancelled or partly failed run leaves behind: objects to delete, or clips to keep."""

    id: Text
    run_id: Text
    kind: CompensationKind
    object_keys: tuple[Text, ...]
    reason: Text
    status: CompensationStatus = CompensationStatus.PENDING
    created_at: UtcTime
    completed_at: UtcTime | None = None
