<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-1.md#piece-2@693b768 -->
## Summary
Adds durable run persistence and an audit trail through `RunStore`, backed by SQLAlchemy on SQLite and Postgres, with every run change and exactly one audit event committed in one transaction. Operators and developers gain a queryable, immutable history of each run’s state, decisions, jobs, results, compensations, and events, plus migrations and Postgres CI coverage.

## Behaviour
1. Given `STUDIO_DATABASE_URL` is set to `sqlite:///local.db`, when `Settings()` is created, then `settings.database_url` is a `SecretStr` whose `get_secret_value()` is `sqlite:///local.db`.
2. Given a `Settings` instance with a database URL, when its string representation is produced, then the secret database URL value does not appear.
3. Given `STUDIO_DATABASE_URL` is unset, when `Settings()` is created, then a validation error is raised.
4. Given a `Settings` instance, when an attribute is assigned, then a validation error is raised because the model is frozen.
5. Given a `Settings` with a SQLite URL, when `make_engine(settings)` is called, then the engine connects to that URL and a connection executes `PRAGMA foreign_keys` returning `1`.
6. Given an engine, when `make_session_factory(engine)` is called, then it returns a `sessionmaker` whose sessions bind to that engine.
7. Given the store metadata, when `create_all` runs on SQLite, then it creates `runs`, `scripts`, `policy_decisions`, `approvals`, `render_jobs`, `render_results`, `compensation_tasks`, and `audit_events` with the keys, indexes, and run foreign keys named in the approved design.
8. Given a stored audit event on SQLite or Postgres, when an `UPDATE` targets it, then the database raises an error containing `audit events are never changed or deleted`.
9. Given a stored audit event on SQLite or Postgres, when a `DELETE` targets it, then the database raises an error containing `audit events are never changed or deleted`.
10. Given a `before_insert` listener on `audit_events` that raises, when `save_script` commits for a stored run, then every table’s rows are unchanged.
11. Given two domain model values that differ only in `revision` and `updated_at`, when `state_changes` is called, then it returns an empty tuple.
12. Given two domain model values with a changed field and a prefix, when `state_changes` is called, then it returns a `StateChange` for that field with the prefixed field name and JSON before/after values.
13. Given a valid `FilmRun` and `Step`, when `create_run(run, step)` is called, then the run is persisted and exactly one audit event is committed with `sequence=1`, `trace_id=run.id`, and a `StateChange` for the created run.
14. Given any successful `RunStore` write for a run, when its audit event is read, then the event’s `trace_id` equals the run id and its `sequence` is the next number for that run.
15. Given a stored run, when `get_run(run_id)` is called, then it returns the same `FilmRun`.
16. Given no run with an id, when `get_run(run_id)` is called, then `RunNotFound(run_id)` is raised.
17. Given runs with increasing `created_at` and id, when `list_runs(limit=2)` is called, then it returns the two newest runs in newest-first order.
18. Given a full `list_runs` result and the last id of a page, when `list_runs(limit=2, before=that_id)` is called, then it returns the next two older runs.
19. Given no runs, when `list_runs()` is called, then it returns an empty list.
20. Given no stored run, when any writing method other than `create_run` is called with that run id, then `RunNotFound(run_id)` is raised and no audit event is written.
21. Given a stored run and a target status allowed by the domain rule for its current status, when `transition(run_id, to, step, **changes)` is called, then the evolved run is persisted and exactly one audit event with the next sequence records the changed fields before and after.
22. Given a stored run and a target status forbidden by the domain rule for its current status, when `transition` is called, then `InvalidTransition` is raised and no run row or audit event changes.
23. Given two allowed decisions are attempted from the same stored status, when the first commits and the second then runs, then the second raises `InvalidTransition` and writes no audit event.
24. Given a stored run and a script, when `save_script(run_id, script, step)` is called, then the script row is stored, the run’s `script_version` equals `script.version`, and exactly one audit event with the next sequence is committed.
25. Given a stored script for a run version, when `save_script` is called again for the same run and version, then `AlreadyRecorded` is raised and no script, run, or audit row changes.
26. Given a run with scripts at multiple versions, when `get_script(run_id)` is called, then it returns the highest stored version.
27. Given a run with scripts at multiple versions, when `get_script(run_id, version)` is called, then it returns that version.
28. Given no stored script for the run or version, when `get_script` is called, then `RecordNotFound` is raised.
29. Given a stored run, when `record_policy(run_id, script_version, decision, step)` is called, then the decision is stored and exactly one audit event with the next sequence is committed.
30. Given a run with policy decisions, when `latest_policy(run_id)` is called, then it returns the decision with the greatest stored `policy_decisions.id`.
31. Given a run with no policy decisions, when `latest_policy(run_id)` is called, then it returns `None`.
32. Given a stored run, when `record_approval(grant, step)` is called, then the grant is stored and exactly one audit event with the next sequence is committed.
33. Given a stored approval for a run and script version, when `record_approval` is called with another grant for the same run and script version, then `AlreadyRecorded` is raised and no approval or audit row changes.
34. Given a run with approvals, when `latest_approval(run_id)` is called, then it returns the most recently recorded approval.
35. Given a run with no approvals, when `latest_approval(run_id)` is called, then it returns `None`.
36. Given a stored run and a non-empty sequence of new jobs, when `add_jobs(run_id, jobs, step)` is called, then every job is stored and exactly one audit event with the next sequence records `render_jobs.<scene_id>` new-record changes.
37. Given a job whose `idempotency_key` already exists, when `add_jobs` is called with a list containing that job, then `AlreadyRecorded` is raised and none of the list’s jobs or the audit event are saved.
38. Given a stored job, when `get_job(job_id)` is called, then it returns the stored `RenderJob`.
39. Given no job with an id, when `get_job(job_id)` is called, then `RecordNotFound` is raised.
40. Given a run with jobs, when `list_jobs(run_id)` is called, then it returns all jobs whose `run_id` is that run.
41. Given a stored job and a job value whose `revision` equals the stored revision, when `update_job(job, step)` is called, then the stored job is saved with revision increased by one and exactly one audit event with the next sequence records changed fields including `render_jobs.<scene_id>.<field>`.
42. Given a stored job and a job value whose `revision` differs from the stored revision, when `update_job(job, step)` is called, then `StaleJob(job_id)` is raised and no job or audit row changes.
43. Given a stored run and a new result, when `add_result(result, step)` is called, then the result is stored and exactly one audit event with the next sequence records `render_results.<scene_id>` as a new record.
44. Given a result already stored for a job, when `add_result` is called with another result for the same job, then `AlreadyRecorded` is raised and no result or audit row changes.
45. Given a run with results, when `list_results(run_id)` is called, then it returns all results whose `run_id` is that run.
46. Given a stored run and a new compensation task, when `add_compensation(task, step)` is called, then the task is stored and exactly one audit event with the next sequence records `compensation_tasks.<id>` as a new record.
47. Given a stored compensation task, when `update_compensation(task, step)` is called, then the task is persisted and exactly one audit event with the next sequence records its field-level before/after changes.
48. Given a run with compensation tasks, when `list_compensations(run_id)` is called, then it returns all tasks whose `run_id` is that run.
49. Given a stored run, when `record_event(run_id, step)` is called, then exactly one audit event is committed with the next sequence, `trace_id=run_id`, and the step’s actor, node, event, and usage.
50. Given a run with audit events, when `list_events(run_id)` is called, then it returns those events in ascending `sequence` order.
51. Given a Postgres run with audit sequence 1, when 40 `record_event` calls run from 8 threads and commit, then the committed events have sequences 2 through 41 exactly once.
52. Given an empty Postgres database, when Alembic upgrades to head, then `compare_metadata` finds no difference between the migrated schema and `Base.metadata`.
53. Given the Postgres schema created by Alembic upgrade head, when an audit event is updated or deleted, then the database refuses it.
54. Given a Postgres database at Alembic head, when it downgrades to base, then no store tables remain.
55. Given the CI workflow, when the `postgres` job runs, then it uses the `pgvector/pgvector:pg16` service and runs `pytest -q -m postgres` with `STUDIO_TEST_POSTGRES_URL`.
56. Given the existing test suite, when it runs after this change, then all existing tests pass.

## Interfaces
**`src/studio/settings.py`**
```python
class Settings(BaseSettings):
    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        env_prefix="STUDIO_",
        frozen=True,
    )
    database_url: SecretStr
```

**`src/studio/store/engine.py`**
```python
def make_engine(settings: Settings) -> Engine: ...
def make_session_factory(engine: Engine) -> sessionmaker[Session]: ...
```

**`src/studio/store/tables.py`**
```python
Body = dict[str, Any]

class Base(DeclarativeBase): ...

class RunRow(Base):
    __tablename__: ClassVar[str] = "runs"
    id: Mapped[str]
    status: Mapped[str]  # indexed
    created_at: Mapped[datetime]
    body: Mapped[Body]
    # index on (created_at, id)

class ScriptRow(Base):
    __tablename__: ClassVar[str] = "scripts"
    run_id: Mapped[str]      # PK, FK runs.id
    version: Mapped[int]     # PK
    body: Mapped[Body]

class PolicyDecisionRow(Base):
    __tablename__: ClassVar[str] = "policy_decisions"
    id: Mapped[int]          # PK, own integer id
    run_id: Mapped[str]      # FK runs.id
    script_version: Mapped[int]
    body: Mapped[Body]

class ApprovalRow(Base):
    __tablename__: ClassVar[str] = "approvals"
    run_id: Mapped[str]          # PK, FK runs.id
    script_version: Mapped[int] # PK
    body: Mapped[Body]

class RenderJobRow(Base):
    __tablename__: ClassVar[str] = "render_jobs"
    id: Mapped[str]               # PK
    run_id: Mapped[str]           # FK runs.id
    scene_id: Mapped[str]
    idempotency_key: Mapped[str]  # unique
    status: Mapped[str]           # indexed
    revision: Mapped[int]
    body: Mapped[Body]

class RenderResultRow(Base):
    __tablename__: ClassVar[str] = "render_results"
    job_id: Mapped[str]  # PK, FK render_jobs.id
    run_id: Mapped[str]  # FK runs.id
    body: Mapped[Body]

class CompensationTaskRow(Base):
    __tablename__: ClassVar[str] = "compensation_tasks"
    id: Mapped[str]       # PK
    run_id: Mapped[str]   # FK runs.id
    status: Mapped[str]   # indexed
    body: Mapped[Body]

class AuditEventRow(Base):
    __tablename__: ClassVar[str] = "audit_events"
    id: Mapped[str]       # PK
    run_id: Mapped[str]   # FK runs.id
    sequence: Mapped[int]
    body: Mapped[Body]
    # UniqueConstraint(run_id, sequence)
```
`Base` uses a naming convention and maps `Body` to `JSON().with_variant(JSONB(), "postgresql")`, `datetime` to `DateTime(timezone=True)`, and `str` to `Text()`. An `after_create` listener on `AuditEventRow.__table__` installs the SQLite and Postgres update/delete triggers; the Alembic migration installs the Postgres trigger.

**`src/studio/store/changes.py`**
```python
def state_changes(
    before: DomainModel | None,
    after: DomainModel,
    prefix: str = "",
) -> tuple[StateChange, ...]: ...
```

**`src/studio/store/run_store.py`**
```python
class Step(DomainModel):
    actor: str
    node: str
    event: str
    usage: ModelUsage | None = None

class RunNotFound(Exception):
    run_id: str

class RecordNotFound(Exception): ...

class AlreadyRecorded(Exception): ...

class StaleJob(Exception):
    job_id: str

class RunStore:
    def __init__(
        self,
        sessions: sessionmaker[Session],
        clock: Callable[[], datetime] = utc_now,
    ) -> None: ...

    def create_run(self, run: FilmRun, step: Step) -> FilmRun: ...
    def get_run(self, run_id: str) -> FilmRun: ...
    def list_runs(self, limit: int = 50, before: str | None = None) -> list[FilmRun]: ...
    def transition(self, run_id: str, to: RunStatus, step: Step, **changes: Any) -> FilmRun: ...
    def save_script(self, run_id: str, script: FilmScript, step: Step) -> FilmRun: ...
    def get_script(self, run_id: str, version: int | None = None) -> FilmScript: ...
    def record_policy(self, run_id: str, script_version: int, decision: PolicyDecision, step: Step) -> None: ...
    def latest_policy(self, run_id: str) -> PolicyDecision | None: ...
    def record_approval(self, grant: ApprovalGrant, step: Step) -> None: ...
    def latest_approval(self, run_id: str) -> ApprovalGrant | None: ...
    def add_jobs(self, run_id: str, jobs: Sequence[RenderJob], step: Step) -> None: ...
    def get_job(self, job_id: str) -> RenderJob: ...
    def list_jobs(self, run_id: str) -> list[RenderJob]: ...
    def update_job(self, job: RenderJob, step: Step) -> RenderJob: ...
    def add_result(self, result: RenderResult, step: Step) -> None: ...
    def list_results(self, run_id: str) -> list[RenderResult]: ...
    def add_compensation(self, task: CompensationTask, step: Step) -> None: ...
    def update_compensation(self, task: CompensationTask, step: Step) -> None: ...
    def list_compensations(self, run_id: str) -> list[CompensationTask]: ...
    def record_event(self, run_id: str, step: Step) -> None: ...
    def list_events(self, run_id: str) -> list[AuditEvent]: ...
```

**Test builders and fixtures**
`tests/builders.py` gains:
```python
def make_decision(**fields: Any) -> PolicyDecision: ...
def make_grant(**fields: Any) -> ApprovalGrant: ...
def make_compensation(**fields: Any) -> CompensationTask: ...
```
`make_result` already exists and is unchanged.

`tests/conftest.py` gains:
```python
def postgres_url() -> str: ...
def database_url(request: pytest.FixtureRequest) -> str: ...
def engine(database_url: str) -> Engine: ...
```
`tests/store/__init__.py`, `tests/store/test_run_store.py`, and `tests/store/test_migrations.py` are added.

**Configuration and migration files**
- `pyproject.toml`: add `alembic==1.20.1`, `psycopg[binary,pool]==3.3.11`, `pydantic-settings==2.16.4`, `sqlalchemy==2.0.59`; add pytest marker `postgres: needs a real Postgres at STUDIO_TEST_POSTGRES_URL`; add `migrations` to mypy `files`.
- `alembic.ini` and `migrations/env.py` are added; `env.py` reads `Settings()` and disposes its engine.
- `migrations/versions/0001_runs_and_audit.py` defines `upgrade() -> None` and `downgrade() -> None`.
- `.github/workflows/ci.yml`: add job `postgres` with service `pgvector/pgvector:pg16`, running `pytest -q -m postgres` with `STUDIO_TEST_POSTGRES_URL`.

## Out of scope
- Running the graph or worker, calling model or rendering gateways, exposing HTTP or frontend behavior, executing compensation tasks, or deploying and provisioning Postgres.
- Changes to Phase 1 domain behavior beyond the test builders named in the approved design.
- The v1 exclusions: an OPA sidecar, a Temporal cluster, an MCP server, Terraform-managed RDS or ElastiCache, and user accounts.
- Any API, worker, graph, gateway, or frontend integration with `RunStore`.
- Any production database provisioning or migration execution outside Alembic and CI.

## Open questions
- The approved design does not state return annotations for several `RunStore` methods. Assumed as in Interfaces: unannotated writing methods return `None`; `get_*` return the named domain model and raise the stated refusal; `latest_*` return the model or `None`; `list_*` return `list[...]`.
- `RecordNotFound` and `AlreadyRecorded` constructor parameters are not specified. Assumed both are parameterless exceptions.
- `latest_policy` and `latest_approval` behaviour when no record exists is not explicitly specified. Assumed they return `None`.
- `add_jobs` with an empty sequence and child-list ordering for jobs/results/compensations are not specified. Assumed no acceptance criterion for empty `add_jobs`, and no ordering guarantee beyond `list_runs` newest-first and `list_events` ascending sequence.
- The approved design says `tests/builders.py` gains `make_result`, but `make_result` already exists. Assumed no duplicate builder is added.
