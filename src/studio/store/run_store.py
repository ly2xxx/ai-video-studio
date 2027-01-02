"""The only writer of the studio's tables. A change and its audit event are one transaction, or neither happens."""

from collections.abc import Callable, Iterator, Sequence, Set
from contextlib import contextmanager
from datetime import datetime

from sqlalchemy import Select, delete, func, select, tuple_
from sqlalchemy.orm import Session, sessionmaker

from studio.domain import (
    ApprovalGrant,
    AuditEvent,
    CompensationStatus,
    CompensationTask,
    DomainModel,
    EvidenceRef,
    FilmRun,
    FilmScript,
    JobStatus,
    ModelUsage,
    PolicyDecision,
    RenderJob,
    RenderResult,
    RunStatus,
    ScriptReview,
    StateChange,
    Text,
    evolve,
    new_id,
    takeover_reason,
    transition,
    utc_now,
)
from studio.store.changes import state_changes
from studio.store.leftovers import left_behind
from studio.store.tables import (
    ApprovalRow,
    AuditEventRow,
    Base,
    Body,
    CompensationTaskRow,
    EvidenceRow,
    PolicyDecisionRow,
    RenderJobRow,
    RenderResultRow,
    ReviewCommandRow,
    RunRow,
    ScriptRow,
)


class RunNotFound(LookupError):
    def __init__(self, run_id: str) -> None:
        super().__init__(f"there is no run {run_id}")
        self.run_id = run_id


class RecordNotFound(LookupError):
    """The run has no script, job or task of that name."""


class AlreadyRecorded(ValueError):
    """The same script version, approval, job or result was saved before: somebody else was faster."""


class StaleReview(RuntimeError):
    """A person decided about a script that isn't the one waiting for a decision."""

    def __init__(self, run_id: str, script_version: int) -> None:
        super().__init__(f"script {script_version} of run {run_id} isn't waiting for a decision")


class StaleJob(RuntimeError):
    def __init__(self, job_id: str) -> None:
        super().__init__(f"job {job_id} has changed since it was read")
        self.job_id = job_id


class RunCancelled(RuntimeError):
    """Nothing may be ordered for this run any more."""

    def __init__(self, run_id: str) -> None:
        super().__init__(f"run {run_id} was cancelled")
        self.run_id = run_id


class NotStuck(RuntimeError):
    """Somebody wants to take over a scene that doesn't need it, or that another person has taken over just now."""

    def __init__(self, run_id: str, scene_id: str) -> None:
        super().__init__(f"scene {scene_id} of run {run_id} doesn't wait for a person")


class Takeover(DomainModel):
    """One scene changed by a person: the script with the change, why it may be rendered, and the job that does it."""

    script: FilmScript
    decision: PolicyDecision
    grant: ApprovalGrant
    job: RenderJob


class Step(DomainModel):
    """Who does something to a run, at which node of the workflow, and what it is called."""

    actor: Text
    node: Text
    event: Text
    usage: ModelUsage | None = None


class RunStore:
    def __init__(self, sessions: sessionmaker[Session], clock: Callable[[], datetime] = utc_now) -> None:
        self._sessions = sessions
        self._clock = clock

    # Runs

    def create_run(self, run: FilmRun, step: Step) -> FilmRun:
        with self._sessions.begin() as session:
            session.add(RunRow(id=run.id, status=run.status, created_at=run.created_at, body=_body(run)))
            session.flush()
            self._append(session, run.id, step, state_changes(None, run))
        return run

    def get_run(self, run_id: str) -> FilmRun:
        with self._sessions() as session:
            return _read_run(session, run_id)

    def list_runs(self, limit: int = 50, before: str | None = None) -> tuple[FilmRun, ...]:
        """The newest first. `before` is the id of the last run on the page before."""
        query = select(RunRow.body).order_by(RunRow.created_at.desc(), RunRow.id.desc()).limit(limit)
        if before is not None:
            last = select(RunRow.created_at, RunRow.id).where(RunRow.id == before)
            query = query.where(tuple_(RunRow.created_at, RunRow.id) < last.scalar_subquery())
        return self._read(query, FilmRun)

    def list_runs_in(self, statuses: Set[RunStatus]) -> tuple[FilmRun, ...]:
        """The oldest first."""
        return self._read(select(RunRow.body).where(RunRow.status.in_(statuses)).order_by(RunRow.created_at), FilmRun)

    def transition(self, run_id: str, to: RunStatus, step: Step, **changes: object) -> FilmRun:
        """Take a step from the status the run has now, whatever the caller last saw. A step that stops the run says
        what it leaves behind."""
        with self._locked(run_id) as (session, run):
            moved = transition(run, to, updated_at=self._clock(), **changes)
            _write_run(session, moved)
            tasks = left_behind(run, to, _read_results(session, run_id), self._clock())
            session.add_all(_task_row(task) for task in tasks)
            recorded = [_recorded(f"compensation_tasks.{task.id}", task) for task in tasks]
            self._append(session, run_id, step, [*state_changes(run, moved), *recorded])
        return moved

    # Evidence, scripts and decisions

    def save_evidence(self, run_id: str, evidence: Sequence[EvidenceRef], step: Step) -> None:
        """What was found for the run, in place of what was found before."""
        with self._locked(run_id) as (session, _):
            session.execute(delete(EvidenceRow).where(EvidenceRow.run_id == run_id))
            rows = enumerate(evidence, start=1)
            session.add_all(EvidenceRow(run_id=run_id, position=place, body=_body(item)) for place, item in rows)
            found = [item.model_dump(mode="json", exclude={"quote"}) for item in evidence]
            self._append(session, run_id, step, (StateChange(field="evidence", before=None, after=found),))

    def list_evidence(self, run_id: str) -> tuple[EvidenceRef, ...]:
        rows = EvidenceRow
        return self._read(select(rows.body).where(rows.run_id == run_id).order_by(rows.position), EvidenceRef)

    def save_script(self, run_id: str, script: FilmScript, step: Step) -> FilmRun:
        """Keep a new version and make it the run's current one."""
        with self._locked(run_id) as (session, run):
            _refuse_second(session, ScriptRow, (run_id, script.version))
            session.add(ScriptRow(run_id=run_id, version=script.version, body=_body(script)))
            changed = evolve(run, script_version=script.version, updated_at=self._clock())
            _write_run(session, changed)
            self._append(session, run_id, step, state_changes(run, changed))
        return changed

    def get_script(self, run_id: str, version: int | None = None) -> FilmScript:
        """One version of the script, or the newest."""
        query = select(ScriptRow.body).where(ScriptRow.run_id == run_id).order_by(ScriptRow.version.desc()).limit(1)
        if version is not None:
            query = query.where(ScriptRow.version == version)
        return self._read_one(query, FilmScript, f"script {version or ''} of run {run_id}")

    def list_scripts(self, run_id: str) -> tuple[FilmScript, ...]:
        """Every version, the oldest first."""
        return self._read(
            select(ScriptRow.body).where(ScriptRow.run_id == run_id).order_by(ScriptRow.version), FilmScript
        )

    def record_policy(self, run_id: str, script_version: int, decision: PolicyDecision, step: Step) -> None:
        with self._locked(run_id) as (session, _):
            session.add(PolicyDecisionRow(run_id=run_id, script_version=script_version, body=_body(decision)))
            self._append(session, run_id, step, (_recorded("policy_decision", decision),))

    def latest_policy(self, run_id: str) -> PolicyDecision | None:
        rows = PolicyDecisionRow
        query = select(rows.body).where(rows.run_id == run_id).order_by(rows.id.desc()).limit(1)
        return next(iter(self._read(query, PolicyDecision)), None)

    def save_review(self, run_id: str, review: ScriptReview, step: Step) -> None:
        """Keep what a person decided until the workflow acts on it. There is one decision about each version."""
        version = review.command.script_version
        with self._locked(run_id) as (session, run):
            _refuse_second(session, ReviewCommandRow, (run_id, version))
            if (run.status, run.script_version) != (RunStatus.AWAITING_APPROVAL, version):
                raise StaleReview(run_id, version)
            session.add(ReviewCommandRow(run_id=run_id, script_version=version, body=_body(review)))
            self._append(session, run_id, step, (_recorded("review", review),))

    def get_review(self, run_id: str, script_version: int) -> ScriptReview | None:
        with self._sessions() as session:
            row = session.get(ReviewCommandRow, (run_id, script_version))
            return None if row is None else ScriptReview.model_validate(row.body)

    def record_approval(self, grant: ApprovalGrant, step: Step) -> None:
        """Keep the one decision there can be about a version of the script."""
        with self._locked(grant.run_id) as (session, _):
            _refuse_second(session, ApprovalRow, (grant.run_id, grant.script_version))
            session.add(ApprovalRow(run_id=grant.run_id, script_version=grant.script_version, body=_body(grant)))
            self._append(session, grant.run_id, step, (_recorded("approval", grant),))

    def latest_approval(self, run_id: str) -> ApprovalGrant | None:
        rows = ApprovalRow
        query = select(rows.body).where(rows.run_id == run_id).order_by(rows.script_version.desc()).limit(1)
        return next(iter(self._read(query, ApprovalGrant)), None)

    # Renders

    def add_jobs(self, run_id: str, jobs: Sequence[RenderJob], step: Step) -> None:
        """All of a script's jobs at once, so that a crash never leaves half a film."""
        with self._locked(run_id) as (session, _):
            keys = select(RenderJobRow.idempotency_key).where(
                RenderJobRow.idempotency_key.in_([job.idempotency_key for job in jobs])
            )
            if session.scalars(keys).first() is not None:
                raise AlreadyRecorded(f"run {run_id} already has a job with one of these idempotency keys")
            session.add_all(_job_row(job) for job in jobs)
            changes = [_recorded(f"render_jobs.{job.scene_id}", job) for job in jobs]
            self._append(session, run_id, step, changes)

    def get_job(self, job_id: str) -> RenderJob:
        return self._read_one(select(RenderJobRow.body).where(RenderJobRow.id == job_id), RenderJob, f"job {job_id}")

    def list_jobs(self, run_id: str) -> tuple[RenderJob, ...]:
        """In the order of the scenes; for one scene, in the order they were made."""
        with self._sessions() as session:
            return _read_jobs(session, run_id)

    def list_jobs_in(self, statuses: Set[JobStatus]) -> tuple[RenderJob, ...]:
        """Of all runs."""
        return self._read(select(RenderJobRow.body).where(RenderJobRow.status.in_(statuses)), RenderJob)

    def update_job(self, job: RenderJob, step: Step, *, before_order: bool = False) -> RenderJob:
        """Save a changed job. It must have the revision it was read with, so that two workers can't undo each other.
        With `before_order` it raises `RunCancelled` for a run that was cancelled. A cancel waits for the same lock, so
        it comes either before the order, which is then never sent, or after it."""
        with self._locked(job.run_id) as (session, run):
            row = _find(session, RenderJobRow, job.id, f"job {job.id}")
            if row.revision != job.revision:
                raise StaleJob(job.id)
            if before_order and run.status is RunStatus.CANCELLED:
                raise RunCancelled(run.id)
            before = RenderJob.model_validate(row.body)
            saved = evolve(job, revision=job.revision + 1, updated_at=self._clock())
            row.status, row.revision, row.body = saved.status, saved.revision, _body(saved)
            self._append(session, job.run_id, step, state_changes(before, saved, f"render_jobs.{job.scene_id}."))
        return saved

    def take_over(self, takeover: Takeover, step: Step) -> FilmRun:
        """Go on with a changed scene, or change nothing. The run waits on while another scene needs a person, too."""
        script, job = takeover.script, takeover.job
        with self._locked(job.run_id) as (session, run):
            if (run.status, run.script_version) != (RunStatus.HUMAN_TAKEOVER, script.version - 1):
                raise NotStuck(run.id, job.scene_id)
            key = {"run_id": run.id, "script_version": script.version}
            session.add(ScriptRow(run_id=run.id, version=script.version, body=_body(script)))
            session.add(PolicyDecisionRow(**key, body=_body(takeover.decision)))
            session.add(ApprovalRow(**key, body=_body(takeover.grant)))
            session.add(_job_row(job))
            reason = takeover_reason([*_read_jobs(session, run.id), job])
            changes = {"script_version": script.version, "stop_reason": reason, "updated_at": self._clock()}
            if reason is None:
                moved = transition(run, RunStatus.RENDERING, outcome=None, **changes)
            else:
                moved = evolve(run, **changes)
            _write_run(session, moved)
            recorded = [
                _recorded("policy_decision", takeover.decision),
                _recorded("approval", takeover.grant),
                _recorded(f"render_jobs.{job.scene_id}", job),
            ]
            self._append(session, run.id, step, [*state_changes(run, moved), *recorded])
        return moved

    def add_result(self, result: RenderResult, step: Step) -> None:
        with self._locked(result.run_id) as (session, _):
            _refuse_second(session, RenderResultRow, result.job_id)
            session.add(RenderResultRow(job_id=result.job_id, run_id=result.run_id, body=_body(result)))
            self._append(session, result.run_id, step, (_recorded(f"render_results.{result.scene_id}", result),))

    def list_results(self, run_id: str) -> tuple[RenderResult, ...]:
        """In the order of the scenes."""
        with self._sessions() as session:
            return _read_results(session, run_id)

    # Compensation

    def get_compensation(self, task_id: str) -> CompensationTask:
        query = select(CompensationTaskRow.body).where(CompensationTaskRow.id == task_id)
        return self._read_one(query, CompensationTask, f"compensation task {task_id}")

    def update_compensation(self, task: CompensationTask, step: Step) -> None:
        with self._locked(task.run_id) as (session, _):
            row = _find(session, CompensationTaskRow, task.id, f"compensation task {task.id}")
            before = CompensationTask.model_validate(row.body)
            row.status, row.body = task.status, _body(task)
            self._append(session, task.run_id, step, state_changes(before, task, f"compensation_tasks.{task.id}."))

    def list_compensations(self, run_id: str) -> tuple[CompensationTask, ...]:
        rows = CompensationTaskRow
        return self._read(select(rows.body).where(rows.run_id == run_id).order_by(rows.id), CompensationTask)

    def list_pending_compensations(self) -> tuple[CompensationTask, ...]:
        """Of all runs."""
        rows = CompensationTaskRow
        return self._read(select(rows.body).where(rows.status == CompensationStatus.PENDING), CompensationTask)

    # Audit

    def record_event(self, run_id: str, step: Step) -> None:
        """Something worth knowing that changed no state."""
        with self._locked(run_id) as (session, _):
            self._append(session, run_id, step, ())

    def list_events(self, run_id: str) -> tuple[AuditEvent, ...]:
        rows = AuditEventRow
        return self._read(select(rows.body).where(rows.run_id == run_id).order_by(rows.sequence), AuditEvent)

    @contextmanager
    def _locked(self, run_id: str) -> Iterator[tuple[Session, FilmRun]]:
        """One transaction that holds the run's row, so that writers of one run take turns."""
        with self._sessions.begin() as session:
            yield session, _read_run(session, run_id, lock=True)

    def _append(self, session: Session, run_id: str, step: Step, changes: Sequence[StateChange]) -> None:
        last = session.scalar(select(func.max(AuditEventRow.sequence)).where(AuditEventRow.run_id == run_id)) or 0
        event = AuditEvent(
            id=new_id(),
            run_id=run_id,
            sequence=last + 1,
            at=self._clock(),
            changes=tuple(changes),
            trace_id=run_id,
            **dict(step),
        )
        session.add(AuditEventRow(id=event.id, run_id=run_id, sequence=event.sequence, body=_body(event)))

    def _read[Model: DomainModel](self, query: Select[tuple[Body]], model: type[Model]) -> tuple[Model, ...]:
        with self._sessions() as session:
            return tuple(model.model_validate(body) for body in session.scalars(query))

    def _read_one[Model: DomainModel](self, query: Select[tuple[Body]], model: type[Model], what: str) -> Model:
        if found := self._read(query, model):
            return found[0]
        raise RecordNotFound(f"there is no {what}")


def _body(model: DomainModel) -> Body:
    return model.model_dump(mode="json")


def _recorded(field: str, model: DomainModel) -> StateChange:
    return StateChange(field=field, before=None, after=_body(model))


def _read_run(session: Session, run_id: str, *, lock: bool = False) -> FilmRun:
    row = session.get(RunRow, run_id, with_for_update=lock)
    if row is None:
        raise RunNotFound(run_id)
    return FilmRun.model_validate(row.body)


def _read_jobs(session: Session, run_id: str) -> tuple[RenderJob, ...]:
    bodies = session.scalars(select(RenderJobRow.body).where(RenderJobRow.run_id == run_id))
    jobs = [RenderJob.model_validate(body) for body in bodies]
    return tuple(sorted(jobs, key=lambda job: (job.scene_id, job.script_version)))


def _read_results(session: Session, run_id: str) -> tuple[RenderResult, ...]:
    bodies = session.scalars(select(RenderResultRow.body).where(RenderResultRow.run_id == run_id))
    results = [RenderResult.model_validate(body) for body in bodies]
    return tuple(sorted(results, key=lambda result: result.scene_id))


def _task_row(task: CompensationTask) -> CompensationTaskRow:
    return CompensationTaskRow(id=task.id, run_id=task.run_id, status=task.status, body=_body(task))


def _write_run(session: Session, run: FilmRun) -> None:
    row = session.get_one(RunRow, run.id)
    row.status, row.body = run.status, _body(run)


def _find[Row: Base](session: Session, row: type[Row], key: str, what: str) -> Row:
    if (found := session.get(row, key)) is None:
        raise RecordNotFound(f"there is no {what}")
    return found


def _job_row(job: RenderJob) -> RenderJobRow:
    return RenderJobRow(
        id=job.id,
        run_id=job.run_id,
        scene_id=job.scene_id,
        idempotency_key=job.idempotency_key,
        status=job.status,
        revision=job.revision,
        body=_body(job),
    )


def _refuse_second(session: Session, row: type[Base], key: object) -> None:
    if session.get(row, key) is not None:
        raise AlreadyRecorded(f"{row.__tablename__} {key} was recorded before")
