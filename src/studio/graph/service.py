"""What a person can ask of a run. It only saves and queues, so a request is answered at once."""

import logging
from collections.abc import Iterable, Sequence
from decimal import Decimal

from sqlalchemy.exc import SQLAlchemyError

from studio.artifacts import ArtifactStore, ArtifactStoreUnavailable, source_key
from studio.domain import (
    ApprovalDecision,
    ApprovalGrant,
    CompensationStatus,
    DomainModel,
    EditScript,
    FilmRun,
    JobStatus,
    PolicyDecision,
    PolicyInput,
    RenderErrorKind,
    ReviewCommand,
    RunStatus,
    ScriptReview,
    Text,
    VideoModelConfig,
    edited,
    evolve,
    new_id,
    newest_jobs,
    plan_render,
    utc_now,
)
from studio.graph.dispatcher import RenderDispatcher
from studio.policy import PolicyEngine
from studio.store.run_store import NotStuck, RunNotFound, RunStore, Step, Takeover

log = logging.getLogger(__name__)


class NewRun(DomainModel):
    brief: Text
    script_model: Text
    video_model: VideoModelConfig
    auto_approve_script: bool = False


class SourceFile(DomainModel):
    name: Text
    data: bytes


class SceneChange(DomainModel):
    """What a person changes, so that a scene that failed can work."""

    prompt: Text | None = None
    video_model: VideoModelConfig | None = None


class NothingChanged(ValueError):
    def __init__(self, scene_id: str) -> None:
        super().__init__(f"scene {scene_id} would fail again: change its prompt or its model")


class PolicyDenied(ValueError):
    def __init__(self, decision: PolicyDecision) -> None:
        super().__init__("; ".join(violation.message for violation in decision.violations))


class RunService:
    def __init__(
        self, store: RunStore, artifacts: ArtifactStore, policy: PolicyEngine, dispatcher: RenderDispatcher
    ) -> None:
        self._store = store
        self._artifacts = artifacts
        self._policy = policy
        self._dispatcher = dispatcher

    def start(self, request: NewRun, sources: Sequence[SourceFile], actor: str) -> FilmRun:
        now = utc_now()
        run = FilmRun(id=new_id(), created_at=now, updated_at=now, **dict(request))
        files = {source_key(run.id, source.name): source.data for source in sources}
        try:
            for key, data in files.items():
                self._artifacts.put(key, data, "application/octet-stream")
            self._store.create_run(run, Step(actor=actor, node="api", event="run_created"))
        except Exception:
            self._forget_files(run.id, files)
            raise
        self._dispatcher.advance_run(run.id)
        return run

    def _forget_files(self, run_id: str, keys: Iterable[str]) -> None:
        """No run knows these files, so nothing would ever clean them up. An answer can get lost after the run was
        saved, so they go only when the database says that there is no such run."""
        try:
            self._store.get_run(run_id)
        except RunNotFound:
            try:
                self._artifacts.delete(keys)
            except ArtifactStoreUnavailable as error:
                log.warning("the files of run %s, which was not started, stay: %s", run_id, error)
        except SQLAlchemyError as error:
            log.warning("can't tell whether run %s was saved, so its files stay: %s", run_id, type(error).__name__)

    def review(self, run_id: str, command: ReviewCommand, actor: str) -> None:
        """Raises `StaleReview`, `AlreadyRecorded`, or `EditRefused`."""
        if isinstance(command, EditScript):
            edited(self._store.get_script(run_id, command.script_version), command)
        step = Step(actor=actor, node="api", event=f"review_{command.action}")
        self._store.save_review(run_id, ScriptReview(command=command, actor=actor), step)
        self._dispatcher.advance_run(run_id)

    def take_over(self, run_id: str, scene_id: str, change: SceneChange, actor: str) -> None:
        """Render one scene again, changed, or as it was when only the answer was lost.
        Raises `NotStuck`, `NothingChanged`, or `PolicyDenied`."""
        run, script = self._store.get_run(run_id), self._store.get_script(run_id)
        all_jobs = self._store.list_jobs(run_id)
        jobs = {job.scene_id: job for job in newest_jobs(all_jobs)}
        waits = run.status is RunStatus.HUMAN_TAKEOVER and scene_id in jobs
        if not waits or jobs[scene_id].status is not JobStatus.HUMAN_TAKEOVER:
            raise NotStuck(run_id, scene_id)
        before = next(scene for scene in script.scenes if scene.id == scene_id)
        after = evolve(before, prompt=change.prompt or before.prompt)
        video_model = change.video_model or jobs[scene_id].video_model
        failure = jobs[scene_id].failure
        lost = failure is not None and failure.kind is RenderErrorKind.ANSWER_LOST
        if not lost and (after, video_model) == (before, jobs[scene_id].video_model):
            raise NothingChanged(scene_id)
        changed = edited(script, EditScript(script_version=script.version, scenes=(after,)))
        kept = [job for job in jobs.values() if job.scene_id != scene_id]
        seconds = {scene.id: scene.duration_seconds for scene in script.scenes}
        given_up = [job for job in all_jobs if job.provider_called and job not in kept]
        decision = self._policy.evaluate(
            PolicyInput(
                run_id=run_id,
                script=changed,
                video_model=run.video_model,
                auto_approve_script=False,  # a person looks at it now
                scene_models={job.scene_id: job.video_model for job in kept} | {scene_id: video_model},
                spent_usd=sum((job.video_model.price_usd(seconds[job.scene_id]) for job in given_up), Decimal(0)),
            )
        )
        if not decision.allow:
            self._store.record_event(run_id, Step(actor=actor, node="api", event="takeover_denied"))
            raise PolicyDenied(decision)
        now = utc_now()
        grant = ApprovalGrant(
            run_id=run_id,
            script_version=changed.version,
            decision=ApprovalDecision.APPROVED,
            actor=actor,
            decided_at=now,
        )
        job = plan_render(run_id, changed.version, scene_id, video_model, now)
        takeover = Takeover(script=changed, decision=decision, grant=grant, job=job)
        self._store.take_over(takeover, Step(actor=actor, node="api", event="scene_resumed"))
        self._dispatcher.render_scene(job.id)

    def cancel(self, run_id: str, actor: str) -> None:
        """Raises `InvalidTransition` when the run is over. Scenes that were not handed in yet never will be."""
        self._store.transition(run_id, RunStatus.CANCELLED, Step(actor=actor, node="api", event="run_cancelled"))
        for task in self._store.list_compensations(run_id):
            if task.status is CompensationStatus.PENDING:
                self._dispatcher.compensate(task.id)
