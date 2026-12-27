<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-1.md#piece-6@97d9e22 -->
## Approach
Build the durable script graph in four small gates: first the review vocabulary, evidence/review persistence and browser contract; then the store-backed nodes and dispatcher; then the lock, service, graph and runner; finally the checkpointer, migrate entry point, Postgres resume proof and final full-suite verification. Each node reads `RunStore` first, so retries and crashes either do nothing or replace only data that is safe to replace.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| A run can be started from a brief and source files and progresses through ingest, evidence, draft, policy, approval or stop, and render dispatch; each step reads saved state so a run can recover after a crash without repeating completed work. | 1, 2, 3, 4, 6, 8, 9, 23, 26, 27 | 3 |
| Reviewers can approve, reject, revise, or edit the current script version through review commands in the domain and browser contract; an edit produces the next version with only the named scenes changed, invalid edits are refused, and each script version has at most one stored review. | 5, 12, 13, 14, 15, 16, 17, 18 | 1, 3 |
| Approval resumes the paused run; rejection or policy denial stops it without rendering; revision returns to drafting; auto-approval is recorded and over-budget auto-approval dispatches nothing; expected source, evidence, profile, and model failures end the run as failed with the reason, node, and spend recorded. | 3, 7, 9, 10, 11, 20, 21, 22, 31, 32, 33, 34, 35 | 2, 3 |
| After approval, exactly one render job per scene exists for the approved version, and only pending jobs are dispatched. | 23, 24, 25 | 2 |
| Concurrent workers cannot both advance the same run, a paused run can be resumed in another process and reaches the same final state regardless of where the process died, and `python -m studio.migrate` creates the evidence, review, and checkpoint tables and can run twice. | 26, 27, 28, 29, 30, 36, 37 | 3, 4 |
| The existing tests still pass. | 38 | All phases; final full-suite verification |

## Phase 1: Review commands, evidence/review persistence, and browser contract
<!-- phase: 1 -->
<!-- targets: src/studio/domain/review.py, src/studio/domain/__init__.py, src/studio/store/tables.py, src/studio/store/run_store.py, contracts/domain.schema.json, frontend/src/domain.ts, frontend/src/domain.test.ts, migrations/versions/0002_evidence_and_reviews.py, migrations/script.py.mako, tests/builders.py, tests/domain/test_review.py, tests/store/test_evidence_store.py, tests/store/test_review_store.py, tests/store/test_migrations.py -->
<!-- frozen: none -->

**Goal:** A reviewer can construct, validate and persist approve/reject/revise/edit commands, and evidence replacement and one-review-per-version are enforced by the store and migration.

**Changes:**
- `src/studio/domain/review.py`: add `SceneEdit` and the review vocabulary.
  - `class SceneEdit(DomainModel): scene_number: int = Field(ge=1); scene: SceneSpec`
  - `class ApproveScript(DomainModel): action: Literal["approve"] = "approve"; script_version: int = Field(ge=1)`
  - `class RejectScript(DomainModel): action: Literal["reject"] = "reject"; script_version: int = Field(ge=1); reason: str = Field(min_length=1)`
  - `class ReviseScript(DomainModel): action: Literal["revise"] = "revise"; script_version: int = Field(ge=1); feedback: str = Field(min_length=1)`
  - `class EditScript(DomainModel): action: Literal["edit"] = "edit"; script_version: int = Field(ge=1); scenes: tuple[SceneEdit, ...] = Field(min_length=1)` with a model validator that raises `ValueError("scene <n> is named twice")` when two `SceneEdit.scene_number` values repeat.
  - `ReviewCommand = Annotated[ApproveScript | RejectScript | ReviseScript | EditScript, Field(discriminator="action")]`
  - `class ScriptReview(DomainModel): command: ReviewCommand; actor: str = Field(min_length=1)`
  - `class EditRefused(ValueError): pass`
  - `def edited(script: FilmScript, edit: EditScript) -> FilmScript`: raise `EditRefused(f"edit targets version {edit.script_version}, not {script.version}")` when versions differ; raise `EditRefused(f"scene {n} is named twice")` on duplicate scene numbers; raise `EditRefused(f"scene {n} does not fit")` when `n < 1` or `n > len(script.scenes)`; otherwise replace exactly the named positions in `script.scenes` with `evolve(script, version=script.version + 1, scenes=next_scenes)`. All other `FilmScript` fields stay unchanged.
- `src/studio/domain/__init__.py`: export `ReviewCommand`, `ApproveScript`, `RejectScript`, `ReviseScript`, `EditScript`, `SceneEdit`, `ScriptReview`, `edited`, `EditRefused`.
- `src/studio/store/tables.py`: add `EvidenceRow` with table name `evidence`, primary key `(run_id, position)`, `run_id` foreign key to `runs.id`, `position: int`, and `body` JSON/JSONB matching the existing row `body` pattern. Add `ReviewCommandRow` with table name `review_commands`, primary key `(run_id, script_version)`, `run_id` foreign key to `runs.id`, `script_version: int`, and `body` JSON/JSONB.
- `src/studio/store/run_store.py`:
  - add `class StaleReview(RuntimeError): pass` next to `StaleJob`.
  - `def save_evidence(self, run_id: str, evidence: tuple[EvidenceRef, ...], step: Step) -> None`: under `_locked(run_id)`, delete existing `EvidenceRow` rows for the run, insert the replacement tuple in order with `position=index`, then `self._append(session, run_id, step, ())` so the audit event is committed in the same transaction and contains no evidence quote text.
  - `def list_evidence(self, run_id: str) -> tuple[EvidenceRef, ...]`: select `EvidenceRow` by `run_id` ordered by `position`, return `tuple(EvidenceRef.model_validate(row.body) for row in rows)`.
  - `def save_review(self, run_id: str, review: ScriptReview, step: Step) -> None`: under `_locked(run_id)`, read the current run and current script; if a `ReviewCommandRow` already exists for `(run_id, review.command.script_version)` raise `AlreadyRecorded`; if `run.status != RunStatus("awaiting_approval")` or `review.command.script_version != current_script.version` raise `StaleReview`; insert the review row; call `self._append(session, run_id, step, ())` so one `ScriptReview` and one `AuditEvent` commit together.
  - `def get_review(self, run_id: str, script_version: int) -> ScriptReview | None`: select `ReviewCommandRow` by `(run_id, script_version)` and return `ScriptReview.model_validate(row.body)` or `None`.
- `contracts/domain.schema.json`: add `$defs` for `ApproveScript`, `RejectScript`, `ReviseScript`, `EditScript`, `SceneEdit` and `ScriptReview`, using the literal action values `"approve"`, `"reject"`, `"revise"`, `"edit"`, required `script_version`, required `action`, required `actor` on `ScriptReview`, `reason` on reject, `feedback` on revise, and `scenes` with `minItems: 1` on edit. `SceneEdit` requires `scene_number` and `scene`.
- `frontend/src/domain.ts`: add `export const REVIEW_ACTIONS = ["approve", "reject", "revise", "edit"] as const; export type ReviewAction = (typeof REVIEW_ACTIONS)[number];` and `export const REVIEW_COMMANDS = ["ApproveScript", "RejectScript", "ReviseScript", "EditScript"] as const;`.
- `frontend/src/domain.test.ts`: extend the existing schema-parity test so the `action` values collected from the four schema definitions equal `REVIEW_ACTIONS`, and the schema definition names equal `REVIEW_COMMANDS`.
- `migrations/versions/0002_evidence_and_reviews.py`: revision `"0002"`, `down_revision = "0001"`; create `evidence` and `review_commands` with the columns above and drop both in `downgrade`.
- `migrations/script.py.mako`: add the standard Alembic revision template using `${message}`, `${up_revision}`, `${down_revision}`, `${branch_labels}`, `${depends_on}`.
- `tests/builders.py`: add `make_review(command: ReviewCommand, actor: str = "reviewer") -> ScriptReview`, `make_edit(script: FilmScript, *scene_edits: SceneEdit, script_version: int | None = None) -> EditScript`, and `make_scene_edit(scene_number: int, **fields: Any) -> SceneEdit` using `make_scene` for the replacement scene.

**Definition of done:**
- [ ] `tests/domain/test_review.py`, `test_edit_replaces_only_named_scenes`: build a script with 4 scenes, edit scene 2 and 4, assert `edited(...).version == script.version + 1`, scenes 2 and 4 are the replacements, and scenes 1 and 3 are the original objects.
- [ ] `tests/domain/test_review.py`, `test_edit_refuses_unknown_duplicate_or_out_of_range_scene`: assert `EditRefused` for `scene_number=0`, `scene_number=len(script.scenes)+1`, and duplicate `scene_number` in one `EditScript`; assert `EditScript(script_version=1, scenes=())` raises `pydantic.ValidationError`.
- [ ] `tests/store/test_evidence_store.py`, `test_save_evidence_replaces_and_audit_has_no_quote`: on the `engine` fixture, create a run, save two evidence tuples with `make_evidence`, assert `list_evidence` returns only the second tuple in order, and assert every `event.model_dump_json()` for the run does not contain the quote text from either tuple.
- [ ] `tests/store/test_review_store.py`, `test_review_and_audit_commit_together`: create an `awaiting_approval` run with stored script version 1, save one `ScriptReview`, assert `get_review` returns it and exactly one new `AuditEvent` exists.
- [ ] `tests/store/test_review_store.py`, `test_second_review_for_version_is_already_recorded`: save one review, attempt a second for the same `(run_id, script_version)`, assert `AlreadyRecorded` and that stored review count and audit count are unchanged.
- [ ] `tests/store/test_review_store.py`, `test_stale_review_refused`: assert `StaleReview` when the run is `drafting` and when `script_version` is not the current version; stored review count is unchanged.
- [ ] `tests/store/test_migrations.py`, add `test_0002_creates_evidence_and_review_tables`: run Alembic upgrade to head on the `engine` fixture, inspect table names through SQLAlchemy `inspect(engine).get_table_names()`, and assert `evidence` and `review_commands` are present; downgrade to `0001` and assert they are absent.
- [ ] `frontend/src/domain.test.ts`: `npm exec --workspace frontend -- vitest run src/domain.test.ts` passes and proves the browser vocabulary matches the schema.

**Verify:**
```bash
python -m pytest tests/domain/test_review.py tests/store/test_evidence_store.py tests/store/test_review_store.py tests/store/test_migrations.py -v
npm exec --workspace frontend -- vitest run src/domain.test.ts
npm run typecheck --workspace frontend
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Store-backed nodes and render dispatcher
<!-- phase: 2 -->
<!-- targets: pyproject.toml, uv.lock, src/studio/graph/__init__.py, src/studio/graph/dispatcher.py, src/studio/graph/nodes.py, tests/graph/__init__.py, tests/graph/fakes.py, tests/graph/test_nodes.py -->
<!-- frozen: none -->

**Goal:** Each workflow node is idempotent against `RunStore`, writes one render job per scene for an approved version, and dispatches only pending jobs.

**Changes:**
- `pyproject.toml` and `uv.lock`: add exact pin `langgraph==1.3.6`.
- `src/studio/graph/dispatcher.py`: define
  - `class RenderDispatcher(Protocol): def advance_run(self, run_id: str) -> None: ...; def render_scene(self, job_id: str, attempt: int = 1, delay_seconds: float = 0) -> None: ...; def compensate(self, task_id: str) -> None: ...`
- `src/studio/graph/nodes.py`: add
  - `class NoEvidence(RuntimeError): pass`
  - `class StudioState(TypedDict): run_id: str`
  - `class StudioNodes:` with `__init__(self, store: RunStore, artifacts: ArtifactStore, index: EvidenceIndex, scripting: Callable[[str], ScriptingGateway], policy: PolicyEngine, dispatcher: RenderDispatcher) -> None`
  - `def ingest_sources(self, state: StudioState) -> StudioState`: read `store.get_run(run_id)`; if status is not `RunStatus("created")` return `state`; list artifact keys with `sources_prefix(run_id)`, read bytes with the existing `ArtifactStore` read method, call `load_source(source_name(key), data)`, call `index.ingest(run_id, documents)` (safe to repeat because the index replaces the run’s pieces), then `store.transition(run_id, RunStatus("drafting"), step_for("ingest_sources"))`.
  - `def retrieve_evidence(self, state: StudioState) -> StudioState`: if `store.list_evidence(run_id)` is non-empty return `state`; call `index.retrieve(run_id, run.brief, top_k=6)`; if empty raise `NoEvidence`; else `store.save_evidence(run_id, evidence, step_for("retrieve_evidence"))`.
  - `def draft_or_revise_script(self, state: StudioState) -> StudioState`: read current script with `store.get_script(run_id)` inside `except RecordNotFound`; if a script exists, read `store.get_review(run_id, current.version)`; if no review or review command is not `ReviseScript`, return `state`; if no script, next version is `1`; if `ReviseScript`, next version is `current.version + 1` and feedback is `review.command.feedback`; build `ScriptRequest(brief=run.brief, evidence=store.list_evidence(run_id), previous_script=current_or_none, feedback=feedback_or_none)`; call `self.scripting(run.script_model).draft(request)`; convert `reply.draft.model_dump()` to `FilmScript.model_validate({**reply.draft.model_dump(), "version": next_version})`; call `store.save_script(run_id, film_script, step_for("draft_or_revise_script"))`.
  - `def evaluate_policy(self, state: StudioState) -> Command`: read current script; call `self.policy.evaluate(PolicyInput(run=run, script=script, evidence=store.list_evidence(run_id)))`; `store.record_policy(run_id, script.version, decision, step_for("evaluate_policy"))`; if `decision.problems` transition to `RunStatus("stopped_without_render")` and return `Command(goto="stop_without_render")`; else transition to `RunStatus("awaiting_approval")` and return `Command(goto="approval_gate")`.
  - `def approval_gate(self, state: StudioState) -> Command`: read run and current script; if `run.auto_approve_script` is true, build `ApprovalGrant(run_id=run_id, script_version=script.version, decision="auto_approved", actor="workflow", reason="auto_approve_script")`, call `store.record_approval(grant, step_for("approval_gate"))`, return `Command(goto="dispatch_scene_renders")`. Otherwise read `review = store.get_review(run_id, script.version)`; if `review is None`, call `interrupt(script.version)` and then read the review again; if still none return `Command(goto="approval_gate")`. For `ApproveScript` return `Command(goto="dispatch_scene_renders")`; for `RejectScript` return `Command(goto="stop_without_render")`; for `ReviseScript` transition to `RunStatus("drafting")` and return `Command(goto="draft_or_revise_script")`; for `EditScript`, if `store.get_script(run_id).version == script.version`, call `edited(script, review.command)` and `store.save_script(run_id, next_script, step_for("approval_gate"))`, then transition to `RunStatus("drafting")` and return `Command(goto="evaluate_policy")`.
  - `def dispatch_scene_renders(self, state: StudioState) -> StudioState`: read current script and existing jobs; filter jobs whose `script_version == script.version`; if none, build one `RenderJob` per scene with `run_id`, `script_version=script.version`, `scene_number=index + 1`, `status="pending"` and the existing required `RenderJob` defaults, then `store.add_jobs(run_id, jobs, step_for("dispatch_scene_renders"))`; transition to `RunStatus("rendering")` if not already; call `self.dispatcher.render_scene(job.job_id)` only for jobs whose `status == "pending"`.
  - `def stop_without_render(self, state: StudioState) -> StudioState`: if run is already `RunStatus("stopped_without_render")` return `state`; use `store.latest_policy(run_id)` problems joined with `"; "` when present, otherwise the current version’s `RejectScript.reason` when present, otherwise `"stopped without render"`; call `store.transition(run_id, RunStatus("stopped_without_render"), step_for("stop_without_render"), stop_reason=reason)`.
  - private helper `step_for(node: str) -> Step`: return the existing `Step` constructor shape with actor `"workflow"` and reason `node`; do not add new Step fields.
- `src/studio/graph/__init__.py`: export `NoEvidence`, `StudioState`, `StudioNodes`, `RenderDispatcher`.
- `tests/graph/fakes.py`: add deterministic fakes `FakeIndex` with `ingest(run_id, documents)`, `retrieve(run_id, query, top_k=6)` returning configured evidence or raising `NoEvidence`; `FakePolicy` with `evaluate(input)` returning a configured `PolicyDecision`; `FakeScripting` returning a fake gateway whose `draft(request)` returns `ScriptReply(draft=make_draft(...), usage=None)`; and `RecordingDispatcher` recording `render_scene(job_id, attempt, delay_seconds)` calls.
- `tests/graph/__init__.py`: empty package marker.

**Definition of done:**
- [ ] `tests/graph/test_nodes.py`, `test_ingest_moves_created_run_to_drafting`: real `RunStore` on `engine`, artifact bytes stored under `sources_prefix(run_id)`, fake index; call `ingest_sources`; assert stored status `drafting` and exactly one ingest call.
- [ ] `tests/graph/test_nodes.py`, `test_ingest_is_idempotent_after_drafting`: call twice; assert the second call makes no index call and status stays `drafting`.
- [ ] `tests/graph/test_nodes.py`, `test_retrieve_without_evidence_raises_no_evidence`: fake index returns `()`; assert `NoEvidence` and no evidence rows.
- [ ] `tests/graph/test_nodes.py`, `test_draft_writes_version_one_only_once`: fake gateway counts calls; call `draft_or_revise_script` twice with no review; assert one script version and one gateway call.
- [ ] `tests/graph/test_nodes.py`, `test_revise_uses_feedback_for_next_version`: store version 1 and a `ReviseScript` review for version 1; call node; assert version 2 exists and the request passed to the fake gateway contains the feedback text.
- [ ] `tests/graph/test_nodes.py`, `test_policy_problems_stop_without_render`: fake policy returns `make_decision("over budget")`; assert status `stopped_without_render` and no job.
- [ ] `tests/graph/test_nodes.py`, `test_policy_permit_waits_for_approval`: fake policy returns `make_decision()`; assert status `awaiting_approval`.
- [ ] `tests/graph/test_nodes.py`, `test_auto_approve_records_grant_and_goes_to_dispatch`: run with `auto_approve_script=True`, policy permits; call `approval_gate`; assert `latest_approval(run_id).decision == "auto_approved"` and returned `Command.goto == "dispatch_scene_renders"`.
- [ ] `tests/graph/test_nodes.py`, `test_edit_into_denial_stops`: store version 1 and `EditScript` review for version 1, run awaiting approval, fake policy returns problems for version 2; call `approval_gate` then the returned target with the same state; assert version 2 exists, status `stopped_without_render`, and no job.
- [ ] `tests/graph/test_nodes.py`, `test_dispatch_creates_one_pending_job_per_scene`: approved run with 3 scenes and no jobs; call node; assert 3 stored jobs, one per `scene_number`, all `pending`, and `RecordingDispatcher` saw those 3 job ids.
- [ ] `tests/graph/test_nodes.py`, `test_dispatch_skips_non_pending_jobs`: store one pending and one `succeeded` job for the version; call node; assert only the pending job id was passed to `render_scene` and no new jobs were created.
- [ ] `tests/graph/test_nodes.py`, `test_dispatch_second_run_creates_no_new_jobs`: call twice; assert job count unchanged.

**Verify:**
```bash
python -m pytest tests/graph/test_nodes.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Run lock, service, graph, and workflow runner
<!-- phase: 3 -->
<!-- targets: src/studio/store/run_lock.py, src/studio/graph/service.py, src/studio/graph/runner.py, src/studio/graph/__init__.py, tests/store/test_run_lock.py, tests/graph/test_service.py, tests/graph/test_runner.py, tests/graph/test_concurrency.py -->
<!-- frozen: none -->

**Goal:** A request can start and review a run, the graph advances only under a per-run lock, expected failures become stored `failed` states, and duplicate workers cannot both pay for the same script.

**Changes:**
- `src/studio/store/run_lock.py`: add
  - `def make_run_lock(engine: Engine) -> RunLock`
  - `class RunLock: def __init__(self, engine: Engine) -> None: ...; def __call__(self, run_id: str) -> AbstractContextManager[None]: ...`
  - Postgres branch: inside `__call__`, open `with self._engine.begin() as connection:` and execute `SELECT pg_advisory_xact_lock(:key)` with `key = int.from_bytes(hashlib.blake2b(run_id.encode("utf-8"), digest_size=8).digest(), "big", signed=True)`; yield inside that transaction.
  - SQLite branch: keep a module-level `_locks: dict[str, threading.Lock]` guarded by `_registry_lock: threading.Lock`; `__call__` returns a context manager that acquires the named `threading.Lock` and releases it on exit.
- `src/studio/graph/service.py`: add
  - `class NewRun(DomainModel): brief: str = Field(min_length=1); script_model: str = Field(min_length=1); video_model: str = Field(min_length=1); auto_approve_script: bool = False`
  - `class SourceFile(DomainModel): name: str = Field(min_length=1); data: bytes`
  - `class RunService: def __init__(self, store: RunStore, artifacts: ArtifactStore, dispatcher: RenderDispatcher) -> None: ...`
  - `def start(self, request: NewRun, sources: tuple[SourceFile, ...], actor: str) -> FilmRun`: create `run_id = f"run_{uuid4().hex}"`; for each source write `artifacts.put(source_key(run_id, source.name), source.data)`; create `FilmRun(run_id=run_id, brief=request.brief, script_model=request.script_model, video_model=request.video_model, auto_approve_script=request.auto_approve_script, status=RunStatus("created"), spend=Decimal("0"))` using the existing `FilmRun` constructor defaults; call `store.create_run(run, step_for("start", actor))`; call `dispatcher.advance_run(run_id)`; return the stored run.
  - `def review(self, run_id: str, command: ReviewCommand, actor: str) -> None`: read run and current script; if run.status != `RunStatus("awaiting_approval")` or `command.script_version != current.version` raise `StaleReview`; if `isinstance(command, EditScript)` call `edited(current, command)` once to validate and let `EditRefused` escape without saving; then `store.save_review(run_id, ScriptReview(command=command, actor=actor), step_for("review", actor))`; call `dispatcher.advance_run(run_id)`.
  - private `step_for(node: str, actor: str = "workflow") -> Step` using the existing `Step` constructor shape.
- `src/studio/graph/runner.py`: add
  - `def build_graph(nodes: StudioNodes, checkpointer: BaseCheckpointSaver) -> CompiledStateGraph`: `StateGraph(StudioState)`, add nodes `ingest_sources`, `retrieve_evidence`, `draft_or_revise_script`, `evaluate_policy` with `destinations=("stop_without_render", "approval_gate")`, `approval_gate` with `destinations=("dispatch_scene_renders", "stop_without_render", "draft_or_revise_script", "evaluate_policy")`, `dispatch_scene_renders`, `stop_without_render`; edges `ingest_sources -> retrieve_evidence -> draft_or_revise_script -> evaluate_policy`; `dispatch_scene_renders -> END`, `stop_without_render -> END`; entry point `ingest_sources`; compile with `checkpointer=checkpointer`.
  - `class WorkflowRunner: def __init__(self, store: RunStore, lock: RunLock, graph: CompiledStateGraph) -> None: ...; def advance(self, run_id: str) -> None`
  - `advance` body under `with self.lock(run_id):` and `config = {"configurable": {"thread_id": run_id}}`:
    - `snapshot = self.graph.get_state(config)`; `pending = tuple(getattr(task, "name", "") for task in snapshot.tasks)`.
    - if `not snapshot.values`: `self.graph.invoke({"run_id": run_id}, config, durability="sync")`; return.
    - if `"approval_gate" in pending`: read current script and `store.get_review(run_id, script.version)`; if no review return without changes; otherwise `self.graph.invoke(Command(resume=review.command.script_version), config, durability="sync")`; return.
    - if `pending`: `self.graph.invoke(None, config, durability="sync")`; return.
    - otherwise return without changes.
    - Wrap only the invoke in `try`. On `MissingKey` convert to `ModelError(message=str(exc))`; on `SourceError`, `NoEvidence`, `UnknownProfile`, or `ModelError` read the current run, read the post-exception `snapshot = self.graph.get_state(config)` to get failing node name from `snapshot.next[0]` (fallback `"unknown"`), compute spend as the existing `run.spend` plus `exc.usage.cost` when `exc.usage` is present and has a `cost` attribute, call `store.transition(run_id, RunStatus("failed"), step_for(node), failure_reason=str(exc), failure_node=node, spend=spend)`, and return. On any other exception re-raise without writing.
- `src/studio/graph/__init__.py`: export `NewRun`, `SourceFile`, `RunService`, `build_graph`, `WorkflowRunner`.

**Definition of done:**
- [ ] `tests/store/test_run_lock.py`, `test_sqlite_lock_serializes_same_run`: two threads call `with make_run_lock(engine)(run_id):` around an increment; assert final count is 2 and the observed overlap is never concurrent. Use only `threading.Event`, no sleeps.
- [ ] `tests/store/test_run_lock.py`, `test_postgres_lock_is_advisory_xact`: marked `@pytest.mark.postgres`; use `postgres_engine`; assert a second connection using the same `run_id` blocks until the first transaction exits.
- [ ] `tests/graph/test_service.py`, `test_start_stores_run_and_calls_advance_run`: `RunService.start` with one `SourceFile`; assert returned run is `created`, artifact bytes are readable under `source_key(run_id, name)`, and `RecordingDispatcher.advance_run` was called with that id.
- [ ] `tests/graph/test_service.py`, `test_review_rejects_stale_version_without_writing`: run `awaiting_approval` on version 1; call review with `ApproveScript(script_version=2)`; assert `StaleReview`, no review row, no audit event.
- [ ] `tests/graph/test_service.py`, `test_review_edit_validation_writes_nothing_on_refusal`: `EditScript` names scene 99; assert `EditRefused`, `get_review(...) is None`, and no new script version.
- [ ] `tests/graph/test_service.py`, `test_review_edit_saves_review_then_advance_applies_next_version`: valid edit on version 1; after `RunService.review`, assert one review for version 1 and no version 2; after `WorkflowRunner.advance`, assert version 2 exists with only the named scene changed.
- [ ] `tests/graph/test_runner.py`, `test_approval_resumes_to_rendering_and_jobs`: real store, fake index/policy/scripting, graph with `InMemorySaver`; start run, advance to `awaiting_approval`; store `ApproveScript` review through service; advance; assert status `rendering`, one job per scene, and dispatcher saw only pending ids.
- [ ] `tests/graph/test_runner.py`, `test_rejection_stops_without_render`: same setup, store `RejectScript(reason="not approved")`; advance; assert `stopped_without_render`, `stop_reason` contains the rejection reason, and no job.
- [ ] `tests/graph/test_runner.py`, `test_revision_returns_to_drafting_and_writes_next_version`: store `ReviseScript(feedback="make it shorter")`; advance twice; assert final status `awaiting_approval` for version 2 and gateway received the feedback.
- [ ] `tests/graph/test_runner.py`, `test_no_review_at_approval_gate_makes_no_call`: advance a run to `awaiting_approval`, reset fake gateway and dispatcher counters, advance again; assert no status change, no model call, no dispatcher call.
- [ ] `tests/graph/test_runner.py`, `test_advance_twice_after_terminal_makes_no_call`: finish a run to `stopped_without_render` or `rendering`, reset counters, advance twice; assert no state change and no model or dispatcher call.
- [ ] `tests/graph/test_runner.py`, `test_source_error_fails_with_node_and_spend`: fake artifact read/loader raises `SourceError("bad source")`; advance; assert status `failed`, `failure_reason == "bad source"`, `failure_node == "ingest_sources"`, and `spend` is recorded.
- [ ] `tests/graph/test_runner.py`, `test_no_evidence_fails_with_retrieve_evidence_node`: fake index returns empty; advance; assert status `failed`, reason `NoEvidence`, node `retrieve_evidence`, spend recorded.
- [ ] `tests/graph/test_runner.py`, `test_unknown_profile_and_model_errors_fail_with_requesting_node`: fake scripting raises `UnknownProfile` then `ModelError`; assert `failed`, correct reason, requesting node `draft_or_revise_script`, spend recorded.
- [ ] `tests/graph/test_runner.py`, `test_unexpected_error_leaves_prior_state`: fake dispatcher raises `RuntimeError("boom")` during dispatch; assert exception propagates and stored status is still the prior `rendering` or approval state.
- [ ] `tests/graph/test_concurrency.py`, `test_four_workers_write_one_script`: four threads each call `WorkflowRunner.advance(run_id)` on a `created` run with a scripting fake that counts calls; assert exactly one script version for version 1 and exactly one gateway call for version 1.

**Verify:**
```bash
python -m pytest tests/store/test_run_lock.py tests/graph/test_service.py tests/graph/test_runner.py tests/graph/test_concurrency.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Checkpointer, migrate entry point, and Postgres durability
<!-- phase: 4 -->
<!-- targets: pyproject.toml, uv.lock, src/studio/graph/checkpointer.py, src/studio/migrate.py, tests/graph/test_checkpointer.py, tests/graph/test_migrate.py, tests/graph/test_postgres_resume.py -->
<!-- frozen: none -->

**Goal:** `python -m studio.migrate` is safe to run twice, Postgres checkpoints survive a new process, and a paused run resumed with a new checkpointer and pool reaches the same stored state as a single-process resume.

**Changes:**
- `pyproject.toml` and `uv.lock`: add exact pin `langgraph-checkpoint-postgres==3.3.0`.
- `src/studio/graph/checkpointer.py`: add
  - `@contextmanager def open_checkpointer(settings: Settings) -> Iterator[BaseCheckpointSaver]`: if `settings.database_url.startswith("postgresql")`, create `pool = ConnectionPool(settings.database_url, kwargs={"autocommit": True, "row_factory": dict_row, "prepare_threshold": 0})`, `saver = PostgresSaver(pool)`, `saver.setup()`, yield `saver`, then `pool.close()` in `finally`; otherwise yield `InMemorySaver()`.
  - `def make_checkpoint_tables(settings: Settings) -> None`: if Postgres, open `ConnectionPool` as above, call `PostgresSaver(pool).setup()`, close pool; if SQLite, no-op because `InMemorySaver` has no tables.
- `src/studio/migrate.py`: add `def main() -> None`: build `alembic.config.Config("alembic.ini")`, call `command.upgrade(config, "head")`, then `make_checkpoint_tables(Settings())`. Add `if __name__ == "__main__": main()`.
- `tests/graph/test_checkpointer.py`: use `Settings(database_url="sqlite:///:memory:")`; assert `open_checkpointer` yields an `InMemorySaver` and exits cleanly; `make_checkpoint_tables` is a no-op.
- `tests/graph/test_migrate.py`: `test_migrate_twice_on_sqlite`: with `monkeypatch.setenv("STUDIO_DATABASE_URL", f"sqlite:///{tmp_path}/studio.db")`, run `subprocess.run([sys.executable, "-m", "studio.migrate"], check=True, env=os.environ.copy())` twice; assert both return 0 and `inspect(create_engine(url)).get_table_names()` contains `evidence` and `review_commands`. Add `@pytest.mark.postgres test_migrate_twice_on_postgres`: use `postgres_url` fixture, set `STUDIO_DATABASE_URL` to a fresh database URL, run migrate twice, and assert `evidence`, `review_commands`, and the checkpoint tables created by `PostgresSaver.setup()` exist.
- `tests/graph/test_postgres_resume.py`: `@pytest.mark.postgres`; use `postgres_url`, `RunStore`, real fake index/policy/scripting as in Phase 3; build graph with `open_checkpointer(settings)`; advance to `awaiting_approval`; close the checkpointer; create a new `ConnectionPool`, new `PostgresSaver`, new `WorkflowRunner` with a new `RunStore` over the same database; store an approval review; advance the new runner; assert final status, script version, review record and render job ids equal the single-process resume expected state.

**Definition of done:**
- [ ] `tests/graph/test_checkpointer.py`, `test_sqlite_open_checkpointer_yields_in_memory_saver`: proves the SQLite branch and teardown.
- [ ] `tests/graph/test_migrate.py`, `test_migrate_twice_on_sqlite`: proves idempotent Alembic migration and the `evidence`/`review_commands` tables on an empty SQLite database.
- [ ] `tests/graph/test_migrate.py`, `test_migrate_twice_on_postgres`: proves evidence, review and checkpoint tables exist after two `python -m studio.migrate` runs on Postgres; skipped without `STUDIO_TEST_POSTGRES_URL`.
- [ ] `tests/graph/test_postgres_resume.py`, `test_paused_run_resumes_with_new_pool_and_saver`: proves spec 29 on Postgres: same stored status, script version, review record and render jobs after a new process/checkpointer/pool.
- [ ] `tests/graph/test_postgres_resume.py`, `test_crash_before_checkpoint_replays_to_same_state`: simulate the first worker stopping after the store commit but before its graph checkpoint; run a new worker with a new saver and pool; assert final stored state is exactly the uninterrupted run’s state. Use the real store and graph, replacing only the dispatcher queue with `RecordingDispatcher`.

**Verify:**
```bash
python -m pytest tests/graph/test_checkpointer.py tests/graph/test_migrate.py tests/graph/test_postgres_resume.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Unknown existing model field names (`FilmRun.status`, `FilmRun.spend`, `FilmRun.failure_reason`, `FilmRun.failure_node`, `FilmRun.stop_reason`, `FilmScript.version`, `FilmScript.scenes`, `RenderJob.job_id`, `RenderJob.script_version`, `RenderJob.scene_number`, `RenderJob.status`, `ApprovalGrant` fields, `Step` constructor fields) could break Phase 2 and Phase 3. Phase 2’s node tests and Phase 3’s runner tests catch this immediately; the plan lists the assumptions under Open questions.
- The exact `ScriptingGateway` method and `ScriptRequest`/`ScriptReply` fields are not in the supplied facts. Phase 2’s fake gateway and single test file catch a signature mismatch before the graph runner is built.
- The exact `ArtifactStore` read/list method names are not in the supplied facts. Phase 2’s ingest test catches any mismatch before service and runner wiring.
- LangGraph `Command(goto=...)` routes require `destinations=(...)` on `add_node`; Phase 3’s `build_graph` test reaches every branch and would fail at graph construction or first transition if a destination is missing.
- The Postgres advisory lock and checkpoint tests are marked `@pytest.mark.postgres` and skip without `STUDIO_TEST_POSTGRES_URL`; CI’s postgres job must run them for the durable-resume Done when to be proven.
- A second review can race the first if `save_review` does not use `_locked` and the current-version read in one transaction; Phase 1’s `AlreadyRecorded` and `StaleReview` tests catch the stored-state outcome, and Phase 3’s concurrency test catches duplicate workflow advancement.

## Open questions
- `FilmRun` failure/spend fields are assumed to be `failure_reason: str | None`, `failure_node: str | None`, `spend: Decimal`, and `stop_reason: str | None`; if the existing model uses different names, the plan’s Phase 2 and Phase 3 tests must use those names instead of adding duplicate fields.
- `FilmScript` is assumed to expose `version: int` and `scenes: tuple[SceneSpec, ...]`; `EditScript.scenes` is fixed here as `tuple[SceneEdit, ...]` where `SceneEdit` names a 1-based `scene_number` and carries the replacement `SceneSpec`.
- `ScriptingGateway` is assumed to expose `draft(request: ScriptRequest) -> ScriptReply` and `ScriptReply` is assumed to expose `draft: ScriptDraft` and `usage`; the plan uses those names only inside `draft_or_revise_script`.
- `PolicyEngine` is assumed to expose `evaluate(input: PolicyInput) -> PolicyDecision`; `PolicyInput` is assumed to accept `run`, `script`, and `evidence`.
- `ArtifactStore` is assumed to expose `put(key: str, data: bytes)`, `get(key: str) -> bytes`, and `list(prefix: str) -> tuple[str, ...]`; the plan uses `sources_prefix`, `source_key`, and `source_name` from `studio.artifacts`.
- `ApprovalGrant` is assumed to accept `run_id`, `script_version`, `decision`, `actor`, and `reason`; if the existing model uses `version` instead of `script_version`, Phase 2 uses the existing field name.
- `RenderJob` is assumed to expose `job_id`, `run_id`, `script_version`, `scene_number`, and `status`; Phase 2’s dispatch tests assert those stored fields.
- `Step` is assumed to be constructible with actor and reason fields; the plan’s `step_for` helper centralizes that assumption so a field-name mismatch is fixed in one function.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/006-agentos-piece-6-script-graph/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/006-agentos-piece-6-script-graph`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

