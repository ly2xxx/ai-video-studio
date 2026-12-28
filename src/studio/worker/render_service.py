"""Renders a scene step by step. Every step saves what it learned, so any worker can take the next one."""

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Protocol

from sqlalchemy.exc import DBAPIError

from studio.artifacts import ArtifactStore, ArtifactStoreUnavailable, clip_key
from studio.domain import (
    FilmScript,
    JobStatus,
    RenderErrorKind,
    RenderFailure,
    RenderJob,
    RenderResult,
    RetryState,
    RunStatus,
    SceneSpec,
    VideoModelConfig,
    evolve,
    utc_now,
)
from studio.gateways.catalog import UnknownProfile
from studio.gateways.factory import MissingKey
from studio.gateways.video import ProviderJob, VideoGateway, VideoGatewayError, VideoRequest
from studio.graph.dispatcher import RenderDispatcher
from studio.store.run_store import AlreadyRecorded, RunCancelled, RunStore, StaleJob
from studio.worker.recovery import UNFINISHED_JOBS, by_worker, settle

log = logging.getLogger(__name__)

POLL_SECONDS = 5.0
TROUBLE_SECONDS = 30.0
"""How long to wait when a clip is under way and only the asking failed. That costs no attempt."""
LONGEST_WAIT_SECONDS = 600.0
ORDER_PATIENCE = timedelta(minutes=5)
"""How long another worker may take to order a clip and to save the answer. It is longer than all tries together."""
SAVE_PAUSES = (1.0, 2.0, 4.0, 8.0, 15.0, 30.0)
"""Seconds between the tries to save that a provider has taken a job: as long as a database needs to start again."""


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 5
    first_delay_seconds: float = 10
    longest_delay_seconds: float = 300
    patience: timedelta = timedelta(minutes=30)
    """How long a provider may take before it counts as a timeout."""
    storage_patience: timedelta = timedelta(hours=6)
    """How long a clip that is made may wait for a storage that doesn't take it."""

    def delay(self, attempt: int, key: str) -> float:
        """Twice as long each time. The key adds up to a half, so ten scenes don't all come back in one moment."""
        doubled: float = self.first_delay_seconds * 2 ** (attempt - 1)
        return min(doubled, self.longest_delay_seconds) * (1 + int(key[:2], 16) / 510)


class SceneRenderer(Protocol):
    async def render_scene(self, job_id: str, attempt: int) -> float | None:
        """Do the next step, and say in how many seconds to ask again. None: there is nothing left to do."""
        ...


class RenderService:
    def __init__(
        self,
        store: RunStore,
        artifacts: ArtifactStore,
        video: Callable[[VideoModelConfig], VideoGateway],
        dispatcher: RenderDispatcher,
        retry_policy: RetryPolicy | None = None,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._store = store
        self._artifacts = artifacts
        self._video = video
        self._dispatcher = dispatcher
        self._policy = retry_policy or RetryPolicy()
        self._clock = clock

    async def render_scene(self, job_id: str, attempt: int) -> float | None:
        try:
            return await self._step(job_id, attempt)
        except StaleJob:
            log.info("another worker renders job %s", job_id)
            return None

    async def _step(self, job_id: str, attempt: int) -> float | None:
        job = await asyncio.to_thread(self._store.get_job, job_id)
        if job.status not in UNFINISHED_JOBS or job.attempt != attempt:
            return None  # an old message
        run = await asyncio.to_thread(self._store.get_run, job.run_id)
        if run.status is RunStatus.CANCELLED:
            await self._cancelled(job)
            return None
        if job.status is JobStatus.RETRY_SCHEDULED and job.retry is not None:
            early = (job.retry.next_attempt_at - self._clock()).total_seconds()
            if early > 0:
                return early
        if job.order_open:
            return await self._wait_for_answer(job)
        try:
            video = self._video(job.video_model)
            if job.provider_job_id is None:
                request = await self._request(job)
                job = await self._save_order(job)
                provider_job = await video.submit(request)
                # From here on nobody hands it in again, even if this process dies before the clip is there.
                submitted = evolve(
                    job,
                    status=JobStatus.SUBMITTED,
                    provider_job_id=provider_job.id,
                    provider_called=True,
                    order_open=False,
                )
                job = await self._save_submitted(submitted)
            else:
                provider_job = await video.poll(job.provider_job_id)
            return await self._go_on(video, job, provider_job)
        except RunCancelled:
            await self._cancelled(job)
            return None
        except VideoGatewayError as error:
            if error.failure.kind.is_transient and job.provider_job_id is not None and not self._is_late(job):
                log.warning("asking about job %s failed: %s", job.id, error)
                return TROUBLE_SECONDS
            if job.order_open and error.answer_lost and error.failure.kind.is_transient:
                await self._needs_a_person(job, _answer_lost(error.failure.message))
                return None
            await self._failed(evolve(job, provider_called=True, order_open=False), error.failure)
        except (UnknownProfile, MissingKey) as error:
            await self._failed(job, RenderFailure(kind=RenderErrorKind.PROVIDER_REJECTED, message=str(error)))
        except ArtifactStoreUnavailable as error:
            return await self._wait_for_storage(job, error)
        return None

    async def _cancelled(self, job: RenderJob) -> None:
        await self._save(evolve(job, status=JobStatus.CANCELLED), "render_cancelled")

    async def _save_order(self, job: RenderJob) -> RenderJob:
        """Just before the order is sent. Raises `RunCancelled` when nobody wants the clip any more. An open order isn't
        sent again when this process dies before it has the answer, unless the provider knows its key."""
        ordered = evolve(job, order_open=not job.video_model.keeps_idempotency_key, provider_called=True)
        step = by_worker("render_ordered")
        return await asyncio.to_thread(self._store.update_job, ordered, step, before_order=True)

    async def _wait_for_answer(self, job: RenderJob) -> float | None:
        """Another worker has sent the order. When it is still open after a while, that worker is gone."""
        left = (job.updated_at + ORDER_PATIENCE - self._clock()).total_seconds()
        if left > 0:
            return left
        await self._needs_a_person(
            job, _answer_lost("the order was sent but its answer was not saved within five minutes")
        )
        return None

    async def _save_submitted(self, job: RenderJob) -> RenderJob:
        """The provider's job is paid, and only we know its id. So this one is tried for longer, and written down."""
        for pause in (*SAVE_PAUSES, None):
            try:
                return await self._save(job, "render_submitted")
            except DBAPIError:
                log.exception("job %s is %r at the provider, and that can't be saved", job.id, job.provider_job_id)
                if pause is None:
                    raise
                await asyncio.sleep(pause)
        raise AssertionError("not reached")

    async def _wait_for_storage(self, job: RenderJob, error: ArtifactStoreUnavailable) -> float | None:
        """The clip is there and only can't be stored. That costs no attempt, but it can't go on for ever."""
        waited = self._clock() - job.updated_at
        if waited < self._policy.storage_patience:
            log.warning("job %s has to wait: %s", job.id, error)
            return min(max(TROUBLE_SECONDS, waited.total_seconds() / 10), LONGEST_WAIT_SECONDS)
        hours = self._policy.storage_patience.total_seconds() / 3600
        message = f"its clip can't be stored since {hours:g} hours: {error}"
        await self._needs_a_person(job, RenderFailure(kind=RenderErrorKind.SERVER_ERROR, message=message))
        return None

    async def _go_on(self, video: VideoGateway, job: RenderJob, provider_job: ProviderJob) -> float | None:
        if provider_job.failure is not None:  # that job is over, so the next attempt needs another one
            await self._failed(evolve(job, provider_job_id=None), provider_job.failure)
            return None
        if provider_job.state == "succeeded":
            await self._keep_clip(video, job, provider_job.id)
            return None
        if self._is_late(job):
            minutes = self._policy.patience.total_seconds() / 60
            late = RenderFailure(kind=RenderErrorKind.TIMEOUT, message=f"no clip after {minutes:g} minutes")
            await self._failed(job, late)
            return None
        if job.status is not JobStatus.SUBMITTED:  # an attempt that follows a job from before
            await self._save(evolve(job, status=JobStatus.SUBMITTED), "render_followed")
        return POLL_SECONDS

    def _is_late(self, job: RenderJob) -> bool:
        """A job isn't saved while its clip is made, so it was last changed when that began."""
        return self._clock() - job.updated_at > self._policy.patience

    async def _request(self, job: RenderJob) -> VideoRequest:
        script, scene = await self._scene(job)
        return VideoRequest(
            idempotency_key=job.idempotency_key,
            prompt=_prompt(script, scene),
            duration_seconds=job.video_model.paid_seconds(scene.duration_seconds),
            resolution=job.video_model.resolution,
        )

    async def _scene(self, job: RenderJob) -> tuple[FilmScript, SceneSpec]:
        script = await asyncio.to_thread(self._store.get_script, job.run_id, job.script_version)
        return script, next(scene for scene in script.scenes if scene.id == job.scene_id)

    async def _save(self, job: RenderJob, event: str) -> RenderJob:
        return await asyncio.to_thread(self._store.update_job, job, by_worker(event))

    async def _keep_clip(self, video: VideoGateway, job: RenderJob, provider_job_id: str) -> None:
        key = clip_key(job.run_id, job.idempotency_key)
        with TemporaryDirectory(prefix="clip-") as folder:
            clip = Path(folder) / "clip.mp4"
            await video.fetch(provider_job_id, clip)
            await asyncio.to_thread(self._artifacts.put_file, key, clip, "video/mp4")
        _, scene = await self._scene(job)
        seconds = job.video_model.paid_seconds(scene.duration_seconds)
        result = RenderResult(
            job_id=job.id,
            run_id=job.run_id,
            scene_id=job.scene_id,
            idempotency_key=job.idempotency_key,
            clip_key=key,
            duration_seconds=seconds,
            cost_usd=Decimal(seconds) * job.video_model.cost_per_second_usd,
            created_at=self._clock(),
        )
        await asyncio.to_thread(self._add_result, result)
        await self._save(evolve(job, status=JobStatus.SUCCEEDED), "render_succeeded")
        await asyncio.to_thread(settle, self._store, self._dispatcher, job.run_id)

    def _add_result(self, result: RenderResult) -> None:
        try:
            self._store.add_result(result, by_worker("clip_stored"))
        except AlreadyRecorded:
            log.info("the clip of job %s was stored before", result.job_id)

    async def _failed(self, job: RenderJob, failure: RenderFailure) -> None:
        if failure.kind.is_transient and job.attempt < self._policy.max_attempts:
            delay, attempt = self._policy.delay(job.attempt, job.idempotency_key), job.attempt + 1
            retry = RetryState(
                idempotency_key=job.idempotency_key,
                attempt=attempt,
                max_attempts=self._policy.max_attempts,
                last_error_kind=failure.kind,
                last_error=failure.message,
                next_attempt_at=self._clock() + timedelta(seconds=delay),
            )
            again = evolve(job, status=JobStatus.RETRY_SCHEDULED, attempt=attempt, retry=retry)
            await self._save(again, "retry_with_same_idempotency_key")
            await asyncio.to_thread(self._dispatcher.render_scene, job.id, attempt, delay)
        else:
            await self._needs_a_person(job, failure)

    async def _needs_a_person(self, job: RenderJob, failure: RenderFailure) -> None:
        await self._save(
            evolve(job, status=JobStatus.HUMAN_TAKEOVER, failure=failure, order_open=False), "human_takeover"
        )
        await asyncio.to_thread(settle, self._store, self._dispatcher, job.run_id)


def _answer_lost(why: str) -> RenderFailure:
    message = f"{why}, so the clip may be ordered and paid already"
    return RenderFailure(kind=RenderErrorKind.ANSWER_LOST, message=message)


def _prompt(script: FilmScript, scene: SceneSpec) -> str:
    """The scene, and how its people look: a video model doesn't remember them from the scene before."""
    people = [character for character in script.characters if character.id in scene.character_ids]
    return "\n".join([scene.prompt, *(f"{person.name}: {person.description}" for person in people)])
