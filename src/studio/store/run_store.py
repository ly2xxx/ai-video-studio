"""The only writer of the studio's tables. A change and its audit event are one transaction, or neither happens."""

from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from datetime import datetime

from sqlalchemy import Select, func, select, tuple_
from sqlalchemy.orm import Session, sessionmaker

from studio.domain import (
    ApprovalGrant,
    AuditEvent,
    DomainModel,
    FilmRun,
    FilmScript,
    ModelUsage,
    PolicyDecision,
    RunStatus,
    StateChange,
    Text,
    evolve,
    new_id,
    transition,
    utc_now,
)
from studio.store.changes import state_changes
from studio.store.tables import (
    ApprovalRow,
    AuditEventRow,
    Base,
    Body,
    PolicyDecisionRow,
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

    def transition(self, run_id: str, to: RunStatus, step: Step, **changes: object) -> FilmRun:
        """Take a step from the status the run has now, whatever the caller last saw."""
        with self._locked(run_id) as (session, run):
            moved = transition(run, to, updated_at=self._clock(), **changes)
            _write_run(session, moved)
            self._append(session, run_id, step, state_changes(run, moved))
        return moved

    # Scripts and decisions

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

    def record_policy(self, run_id: str, script_version: int, decision: PolicyDecision, step: Step) -> None:
        with self._locked(run_id) as (session, _):
            session.add(PolicyDecisionRow(run_id=run_id, script_version=script_version, body=_body(decision)))
            self._append(session, run_id, step, (_recorded("policy_decision", decision),))

    def latest_policy(self, run_id: str) -> PolicyDecision | None:
        rows = PolicyDecisionRow
        query = select(rows.body).where(rows.run_id == run_id).order_by(rows.id.desc()).limit(1)
        return next(iter(self._read(query, PolicyDecision)), None)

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


def _write_run(session: Session, run: FilmRun) -> None:
    row = session.get_one(RunRow, run.id)
    row.status, row.body = run.status, _body(run)


def _refuse_second(session: Session, row: type[Base], key: object) -> None:
    if session.get(row, key) is not None:
        raise AlreadyRecorded(f"{row.__tablename__} {key} was recorded before")
