"""What workers do to the scenes of a run, without a worker."""

from studio.artifacts import clip_key, film_key
from studio.domain import (
    ApproveScript,
    FilmRun,
    JobStatus,
    RenderErrorKind,
    RenderFailure,
    RenderJob,
    evolve,
    newest_jobs,
)
from studio.store.run_store import Step
from studio.worker.recovery import settle
from tests.builders import make_result
from tests.graph.studio import Studio

STEP = Step(actor="worker", node="test", event="test")


def rendering(studio: Studio) -> FilmRun:
    return studio.review(studio.start(), ApproveScript(script_version=1))


def newest(studio: Studio, run: FilmRun, scene_id: str) -> RenderJob:
    return next(job for job in newest_jobs(studio.store.list_jobs(run.id)) if job.scene_id == scene_id)


def save_clip(studio: Studio, run: FilmRun, job: RenderJob) -> None:
    key, scene_id = clip_key(run.id, job.idempotency_key), job.scene_id
    studio.artifacts.put(key, f"{scene_id} v{job.script_version}".encode(), "video/mp4")
    result = make_result(
        job_id=job.id, run_id=run.id, scene_id=scene_id, idempotency_key=job.idempotency_key, clip_key=key
    )
    studio.store.add_result(result, STEP)


def succeed(studio: Studio, run: FilmRun, *scenes: str) -> None:
    """As a worker does it: the clip, its result, the job, and what they add up to."""
    for scene_id in scenes:
        job = newest(studio, run, scene_id)
        save_clip(studio, run, job)
        studio.store.update_job(evolve(job, status=JobStatus.SUCCEEDED, provider_called=True), STEP)
        settle(studio.store, studio.queue, run.id)


def fail(
    studio: Studio,
    run: FilmRun,
    *scenes: str,
    provider_called: bool = True,
    kind: RenderErrorKind = RenderErrorKind.CONTENT_MODERATION,
) -> None:
    for scene_id in scenes:
        failure = RenderFailure(kind=kind, message="blocked")
        stuck = evolve(newest(studio, run, scene_id), status=JobStatus.HUMAN_TAKEOVER, failure=failure)
        stuck = evolve(stuck, provider_called=provider_called)
        studio.store.update_job(stuck, STEP)
        settle(studio.store, studio.queue, run.id)


def advance(studio: Studio, run: FilmRun) -> FilmRun:
    studio.runner.advance(run.id)
    return studio.store.get_run(run.id)


def film(studio: Studio, run: FilmRun, version: int = 1) -> str:
    return studio.artifacts.get(film_key(run.id, version)).decode()
