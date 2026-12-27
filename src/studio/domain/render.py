"""One paid render of one scene: the job, its retries, its clip, and what is left to tidy up."""

import hashlib
import json
from typing import Annotated

from pydantic import Field, StringConstraints

from studio.domain.base import DomainModel, ScriptVersion, Text, UsdAmount, UtcTime
from studio.domain.enums import CompensationKind, CompensationStatus, JobStatus, RenderErrorKind
from studio.domain.policy import VideoModelConfig
from studio.domain.script import SceneId

IdempotencyKey = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
Attempt = Annotated[int, Field(ge=1)]


def idempotency_key(run_id: str, script_version: int, scene_id: str, video_model: VideoModelConfig) -> str:
    """The name of one paid job. The same work always gets the same name, so a provider bills it once."""
    price = f"{video_model.cost_per_second_usd.normalize():f}"  # 0.05 and 0.050 are one price
    model = video_model.model_dump(mode="json") | {"cost_per_second_usd": price}
    parts = [run_id, script_version, scene_id, model]
    return hashlib.sha256(json.dumps(parts, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


class RetryState(DomainModel):
    """Why a job waits, and when it tries again under the same key."""

    idempotency_key: IdempotencyKey
    attempt: Attempt
    max_attempts: Attempt
    last_error_kind: RenderErrorKind
    last_error: Text
    next_attempt_at: UtcTime


class RenderFailure(DomainModel):
    kind: RenderErrorKind
    message: Text
    """Safe to show: it has neither the key nor what a provider wrote in its own words."""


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
    revision: Annotated[int, Field(ge=1)] = 1
    created_at: UtcTime
    updated_at: UtcTime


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
