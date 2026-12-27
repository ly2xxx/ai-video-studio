<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-1.md#piece-6@b1cf46c -->
## Approach
Add the review vocabulary and its persistence first, then the request/lock/dispatcher seam, then the durable LangGraph workflow, and finally the checkpointer plus `python -m studio.migrate`. Each phase keeps the existing suite frozen and proves its own behaviour with deterministic SQLite tests (Postgres tests skip unless `STUDIO_TEST_POSTGRES_URL` is set).

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| A run can be started from a brief and source files and progresses through ingest, evidence, draft, policy, approval or stop, and render dispatch; each step reads saved state so a run can recover after a crash without repeating completed work. | 1–12, 20–27, 31–35 | 2, 3, 4 |
| Reviewers can approve, reject, revise, or edit the current script version through review commands in the domain and browser contract; an edit produces the next version with only the named scenes changed, invalid edits are refused, and each script version has at most one stored review. | 8–18 | 1, 2, 3 |
| Approval resumes the paused run; rejection or policy denial stops it without rendering; revision returns to drafting; auto-approval is recorded and over-budget auto-approval dispatches nothing; expected source, evidence, profile, and model failures end the run as failed with the reason, node, and spend recorded. | 9–12, 20–22, 31–35 | 3 |
| After approval, exactly one render job per scene exists for the approved version, and only pending jobs are dispatched. | 23–25 | 3 |
| Concurrent workers cannot both advance the same run, a paused run can be resumed in another process and reaches the same final state regardless of where the process died, and `python -m studio.migrate` creates the evidence, review, and checkpoint tables and can run twice. | 27–30, 36–37 | 2, 3, 4 |
| The existing tests still pass. | 38 | 1–4 (final verification) |

## Phase 1: Review commands and store persistence
<!-- phase: 1 -->
<!-- targets: src/studio/domain/review.py, src/studio/domain/__init__.py, src/studio/domain/contract.py, contracts/domain.schema.json, frontend/src/domain.ts, frontend/src/domain.test.ts, src/studio/store/tables.py, src/studio/store/run_store.py, migrations/script.py.mako, migrations/versions/0002_evidence_and_reviews.py, tests/domain/test_review.py, tests/store/test_reviews.py -->
<!-- frozen: tests/store/test_run_store.py, tests/store/test_tables.py, tests/store/test_migrations.py, tests/test_ci.py, migrations/env.py, alembic.ini -->

**Goal:** Review commands validate, edits replace only named scenes, evidence/reviews persist transactionally, and the browser contract exports the four actions.

**Changes:**
- `src/studio/domain/review.py`: add frozen Pydantic models extending `DomainModel`: `ApproveScript(script_version: int, action: Literal["approve"])`, `RejectScript(script_version: int, action: Literal["reject"], reason: str)`, `ReviseScript(script_version: int, action: Literal["revise"], feedback: str)`, `EditScript(script_version: int, action: Literal["edit"], scenes: tuple[SceneSpec, ...])` with `Field(min_length=1)` on `scenes`; `ReviewCommand = Annotated[ApproveScript | RejectScript | ReviseScript | EditScript, Field(discriminator="action")]`; `ScriptReview(command: ReviewCommand, actor: str)`; `class EditRefused(ValueError)`. In `edited(script: FilmScript, edit: EditScript) -> FilmScript`, map existing scenes by `scene.id`, refuse a missing id, a duplicate id in `edit.scenes`, and any `pydantic.ValidationError` from `evolve(script, version=script.version + 1, scenes=...)`, raising `EditRefused` with a plain message; return the validated next `FilmScript`.
- `src/studio/domain/__init__.py`: export `ReviewCommand`, `ApproveScript`, `RejectScript`, `ReviseScript`, `EditScript`, `ScriptReview`, `edited`, `EditRefused`.
- `src/studio/domain/contract.py`: add the four review command models to `BROWSER_MODELS`; `schema_text()` then emits them under `$defs`.
- `contracts/domain.schema.json`: add `$defs` entries `ApproveScript`, `RejectScript`, `ReviseScript`, `EditScript`; each is `type: "object"`, `additionalProperties: false`, requires `script_version` and `action`, with `script_version` integer minimum 1, `action` const `"approve"|"reject"|"revise"|"edit"`, and the extra fields `reason`, `feedback`, or `scenes` (array, `minItems: 1`, items `$ref: "#/$defs/SceneSpec"`).
- `frontend/src/domain.ts`: add `export const REVIEW_ACTIONS = ["approve", "reject", "revise", "edit"] as const;` and `export type ReviewAction = (typeof REVIEW_ACTIONS)[number];`.
- `frontend/src/domain.test.ts`: extend the existing schema/list check so each `REVIEW_ACTIONS` value equals the corresponding command schema’s `properties.action.const`, and `EditScript.properties.scenes.minItems === 1`.
- `src/studio/store/tables.py`: add `EvidenceRow` (`__tablename__ = "evidence"`, `run_id` and `position` primary key, `body` JSON) and `ReviewCommandRow` (`__tablename__ = "review_commands"`, `run_id` and `script_version` primary key, `body` JSON), following the existing `_body` JSON storage pattern.
- `src/studio/store/run_store.py`: add `class StaleReview(ValueError)`. Add `save_evidence(run_id, evidence: tuple[EvidenceRef, ...], step: Step) -> None` which in one `session.begin()` reads the run, deletes existing `EvidenceRow` rows for `run_id`, inserts replacements by position, and calls `_append(session, run_id, step, ())` so the audit event contains counts but never quote text. Add `list_evidence(run_id) -> tuple[EvidenceRef, ...]` ordered by position. Add `save_review(run_id: str, review: ScriptReview, step: Step) -> None`: under `_locked(run_id)`, raise `StaleReview` if the run is not `awaiting_approval` or `review.command.script_version != run.script_version`; use `_refuse_second(session, ReviewCommandRow, (run_id, review.command.script_version))` for `AlreadyRecorded`; insert the review row and call `_append(session, run_id, step, ())` in the same transaction. Add `get_review(run_id: str, script_version: int) -> ScriptReview | None`.
- `migrations/script.py.mako`: add the missing standard Alembic template with `${message}`, `${up_revision}`, `${down_revision}`, `upgrade()` and `downgrade()` blocks.
- `migrations/versions/0002_evidence_and_reviews.py`: revision `"0002"`, `down_revision` equal to the `revision` value in `0001_runs_and_audit.py`; `upgrade()` creates `evidence` and `review_commands` with the same columns as `EvidenceRow`/`ReviewCommandRow`; `downgrade()` drops them.

**Definition of done:**
- [ ] `tests/domain/test_review.py`, `test_edit_command_requires_at_least_one_scene`: constructing `EditScript(script_version=1, scenes=())` raises `pydantic.ValidationError`; proves spec 15.
- [ ] `tests/domain/test_review.py`, `test_edited_replaces_only_named_scenes_and_increments_version`: build `original = make_script(version=1, scenes=(make_scene(id="a"), make_scene(id="b")))`; build `replacement` by taking `original.scenes[0].model_dump()`, changing every non-`id` string value by appending `" changed"`, and validating back to `SceneSpec`; call `edited(original, EditScript(script_version=1, scenes=(replacement,)))`; assert `next.version == 2`, `next.scenes[0] == replacement`, and `next.scenes[1] == original.scenes[1]`; proves spec 13.
- [ ] `tests/domain/test_review.py`, `test_edited_refuses_missing_and_duplicate_scenes`: missing scene id raises `EditRefused`; duplicate id in `edit.scenes` raises `EditRefused`; proves spec 14’s missing/duplicate cases.
- [ ] `tests/store/test_reviews.py`, `test_save_review_is_single_and_current_only`: create an `awaiting_approval` run with script version 1; save `ApproveScript(script_version=1)`; a second save for version 1 raises `AlreadyRecorded`; a save for version 2 on an `awaiting_approval` run raises `StaleReview`; a save on a `drafting` run raises `StaleReview`; proves specs 16–17.
- [ ] `tests/store/test_reviews.py`, `test_save_review_commits_review_and_audit_event`: after `save_review`, `get_review` returns the same `ScriptReview` and `list_events(run_id)` contains the `Step.event`; proves spec 18.
- [ ] `tests/store/test_reviews.py`, `test_save_evidence_replaces_and_audit_omits_quotes`: save evidence with quote `"secret quote"`, replace it with different evidence; assert `list_evidence` returns only the replacement and `"secret quote" not in str(list_events(run_id))`; proves spec 19.
- [ ] `frontend/src/domain.test.ts`, existing schema test extended: `npm exec --workspace frontend -- vitest run src/domain.test.ts` proves the browser review vocabulary matches `contracts/domain.schema.json`.

**Verify:**
```bash
python -m pytest tests/domain/test_review.py tests/store/test_reviews.py -v && npm exec --workspace frontend -- vitest run src/domain.test.ts
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Request service, dispatcher seam, and run lock
<!-- phase: 2 -->
<!-- targets: src/studio/store/run_lock.py, src/studio/graph/__init__.py, src/studio/graph/dispatcher.py, src/studio/graph/service.py, tests/store/test_run_lock.py, tests/graph/__init__.py, tests/graph/queue.py, tests/graph/test_service.py -->
<!-- frozen: tests/domain/test_review.py, tests/store/test_reviews.py, tests/store/test_run_store.py, tests/store/test_tables.py, tests/store/test_migrations.py, frontend/src/domain.test.ts -->

**Goal:** A request creates a stored run and sources and calls the dispatcher, review commands are persisted or refused before advance, and one run cannot be advanced by two workers at once.

**Changes:**
- `src/studio/store/run_lock.py`: define `class RunLock(Protocol): def __call__(self, run_id: str) -> AbstractContextManager[None]: ...`. `make_run_lock(engine: Engine) -> RunLock` returns a SQLite implementation using a module-level `dict[str, threading.Lock]` guarded by a `threading.Lock`, or a Postgres implementation opening `sessionmaker(bind=engine)`, deriving a signed 64-bit key from `hashlib.blake2b(run_id.encode(), digest_size=8).digest()` with `int.from_bytes(..., "big", signed=True)`, and holding `SELECT pg_advisory_xact_lock(:key)` in its own `session.begin()` for the context duration.
- `src/studio/graph/__init__.py`: re-export `NewRun`, `SourceFile`, `RunService`, `RenderDispatcher`, `StudioNodes`, `StudioState`, `NoEvidence`, `build_graph`, `WorkflowRunner` only after those modules exist in later phases; in this phase export the service and dispatcher names.
- `src/studio/graph/dispatcher.py`: define `RenderDispatcher(Protocol)` with `advance_run(self, run_id: str) -> None`, `render_scene(self, job_id: str, attempt: int = 1, delay_seconds: float = 0) -> None`, and `compensate(self, task_id: str) -> None`.
- `src/studio/graph/service.py`: define `NewRun(DomainModel)` with `brief: str`, `script_model: str`, `video_model: VideoModelConfig`, `auto_approve_script: bool = False`; `SourceFile(DomainModel)` with `name: str`, `data: bytes`; `RunService(store: RunStore, artifacts: ArtifactStore, dispatcher: RenderDispatcher)`. `start(request: NewRun, sources: tuple[SourceFile, ...], actor: str) -> FilmRun`: generate `run_id = uuid4().hex`, write each source with `artifacts.put(source_key(run_id, source.name), source.data)`, create `FilmRun(id=run_id, brief=request.brief, script_model=request.script_model, video_model=request.video_model, auto_approve_script=request.auto_approve_script, status="created", script_version=0, stop_reason=None, outcome=None)` via `store.create_run(run, Step(actor=actor, node="start", event="run_created", usage=None))`, call `dispatcher.advance_run(run_id)`, and return the stored run. `review(run_id: str, command: ReviewCommand, actor: str) -> None`: read the run and current script; when `command` is `EditScript`, call `edited(script, command)` only as validation and discard the result; build `ScriptReview(command=command, actor=actor)`; call `store.save_review(run_id, review, Step(actor=actor, node="review", event=f"review_{command.action}", usage=None))`; then call `dispatcher.advance_run(run_id)`. Any `EditRefused`, `StaleReview`, or `AlreadyRecorded` propagates before advance.
- `tests/graph/queue.py`: define `QueueDispatcher` with `advanced: list[str]`, `rendered: list[tuple[str, int, float]]`, `compensated: list[str]`; `advance_run` appends `run_id`; `render_scene` appends `(job_id, attempt, delay_seconds)`; `compensate` appends `task_id`.
- `tests/graph/__init__.py` and `tests/graph/test_service.py`: use `InMemoryArtifactStore`, the real `RunStore` over the `engine` fixture, and `QueueDispatcher`.

**Definition of done:**
- [ ] `tests/store/test_run_lock.py`, `test_sqlite_lock_serializes_same_run_id`: two threads call `with lock("run-1"):` and use `threading.Event`/`Barrier` to assert the second enters only after the first exits; different run ids do not block; proves the SQLite half of spec 27’s serialization.
- [ ] `tests/store/test_run_lock.py`, `test_postgres_advisory_lock_serializes_same_run_id` marked `@pytest.mark.postgres`, using `postgres_engine`: same barrier pattern with two `RunLock` instances over the same engine; proves the Postgres half of spec 27’s serialization.
- [ ] `tests/graph/test_service.py`, `test_start_stores_run_and_sources_and_advances`: call `RunService.start(NewRun(brief="brief", script_model="mock", video_model=make_video_model()), (SourceFile(name="brief.txt", data=b"hello"),), actor="alice")`; assert the returned run is `created`, `store.get_run(run.id)` equals it, `artifacts.get(source_key(run.id, "brief.txt")) == b"hello"`, and `dispatcher.advanced == [run.id]`; proves spec 1.
- [ ] `tests/graph/test_service.py`, `test_review_saves_and_advances`: create an `awaiting_approval` run with script version 1 via `store.create_run(make_run(...))` and `store.save_script(...)`; call `service.review(run.id, ApproveScript(script_version=1), actor="bob")`; assert `store.get_review(run.id, 1).actor == "bob"` and `dispatcher.advanced == [run.id]`.
- [ ] `tests/graph/test_service.py`, `test_bad_edit_is_refused_before_save_or_advance`: with an `awaiting_approval` run and script version 1, call `service.review` with `EditScript(script_version=1, scenes=(make_scene(id="missing"),))`; assert `EditRefused`, `store.get_review(run.id, 1) is None`, and `dispatcher.advanced == []`; proves service-side spec 14.

**Verify:**
```bash
python -m pytest tests/store/test_run_lock.py tests/graph/test_service.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: LangGraph workflow and worker runner
<!-- phase: 3 -->
<!-- targets: pyproject.toml, uv.lock, src/studio/gateways/factory.py, src/studio/graph/nodes.py, src/studio/graph/runner.py, tests/graph/studio.py, tests/graph/test_workflow.py, tests/graph/test_crashes.py -->
<!-- frozen: tests/domain/test_review.py, tests/store/test_reviews.py, tests/store/test_run_lock.py, tests/graph/test_service.py, src/studio/graph/service.py, src/studio/graph/dispatcher.py -->

**Goal:** The stored run advances through ingest, evidence, draft, policy, approval, and one-render-job-per-scene dispatch, with expected failures recorded as `failed` and a second advance making no calls.

**Changes:**
- `pyproject.toml` and `uv.lock`: add exact dependency `langgraph==1.3.6`; no other dependency in this phase.
- `src/studio/gateways/factory.py`: change `MissingKey` to `class MissingKey(ModelError, LookupError): def __init__(self, profile_id: str, variable: str) -> None: super().__init__(f"missing {variable} for profile {profile_id}")` so it remains a lookup error and becomes a model failure.
- `src/studio/graph/nodes.py`: add `class NoEvidence(RuntimeError)`, `class StudioState(TypedDict): run_id: str`, and `StudioNodes(store: RunStore, artifacts: ArtifactStore, index: EvidenceIndex, scripting: Callable[[str], ScriptingGateway], policy: PolicyEngine, dispatcher: RenderDispatcher)`. Use `Command` from `langgraph.types`; each node returns `Command(goto=...)` and side effects happen before `interrupt` only when safe.
  - `ingest_sources(state)`: read run; list artifact keys under `sources_prefix(run_id)`, read each, call `load_source(source_name(key), data)` and `index.ingest(run_id, documents)`, then `store.transition(run_id, "drafting", Step(actor="system", node="ingest_sources", event="sources_ingested", usage=None))`; goto `"retrieve_evidence"`.
  - `retrieve_evidence(state)`: read run; call `index.retrieve(run_id, run.brief)`; if empty raise `NoEvidence("no evidence found")`; `store.save_evidence(run_id, evidence, Step(actor="system", node="retrieve_evidence", event="evidence_retrieved", usage=None))`; goto `"draft_or_revise_script"`.
  - `draft_or_revise_script(state)`: if `store.get_script(run_id)` exists and `store.get_review(run_id, run.script_version)` is not `ReviseScript`, goto `"evaluate_policy"` without calling `scripting`. If no script, request version 1 with `previous=None`, `feedback=None`; if current review is `ReviseScript`, request `run.script_version + 1` with `previous=current`, `feedback=review.command.feedback`. Call `scripting(run.script_model).write(ScriptRequest(run_id, run.brief, evidence, version, previous, feedback))`, `store.save_script(run_id, reply.script, Step(actor="system", node="draft_or_revise_script", event="script_written", usage=reply.usage))`, goto `"evaluate_policy"`.
  - `evaluate_policy(state)`: read current script; call `policy.evaluate(PolicyInput(run_id, script, run.video_model, run.auto_approve_script))`; `store.record_policy(run_id, script.version, decision, Step(actor="system", node="evaluate_policy", event="policy_recorded", usage=None))`; if not `decision.allow` goto `"stop_without_render"`; else transition to `awaiting_approval` and goto `"approval_gate"`.
  - `approval_gate(state)`: if `run.auto_approve_script` and latest policy allows, record `ApprovalGrant(run_id=run_id, script_version=run.script_version, decision="auto_approved", actor="system", reason="auto approve", decided_at=utc_now())` and goto `"dispatch_scene_renders"`. Otherwise if no review exists for the current version, `interrupt(run.script_version)`. On resume, read the review for the resumed version: `ApproveScript` -> transition to `rendering` and goto `"dispatch_scene_renders"`; `RejectScript` -> `store.transition(run_id, "stopped_without_render", step, stop_reason=command.reason, outcome="stop_without_render")` and goto `"stop_without_render"`; `ReviseScript` -> transition to `drafting` and goto `"draft_or_revise_script"`; `EditScript` -> `next_script = edited(current_script, command)`, transition to `drafting`, `store.save_script(run_id, next_script, step)`, goto `"evaluate_policy"`.
  - `dispatch_scene_renders(state)`: read current script; if no jobs exist for `script.version`, create one `RenderJob(id=uuid4().hex, run_id=run_id, script_version=script.version, scene_id=scene.id, status="pending")` per scene and `store.add_jobs`; transition to `rendering`; list jobs for the run and call `dispatcher.render_scene(job.id)` only for jobs with `status == "pending"`; goto `END`.
  - `stop_without_render(state)`: choose reason from latest denied `PolicyDecision.violations` joined by `"; "`, else latest `RejectScript.reason`, else `"stopped without render"`; transition to `stopped_without_render` with `stop_reason` and `outcome="stop_without_render"`; goto `END`.
- `src/studio/graph/runner.py`: `build_graph(nodes, checkpointer)` uses `StateGraph(StudioState)`, `add_node(name, method, destinations=(...))` for every node, sets entry point `"ingest_sources"`, and compiles with `checkpointer=checkpointer`. `WorkflowRunner(store, lock, graph)` with `advance(run_id)`: under `with lock(run_id):`, read the run; if terminal return. Read `snapshot = graph.get_state({"configurable": {"thread_id": run_id}})`. If the run is `awaiting_approval` and there is no review for `run.script_version`, return without invoking. If `snapshot.next` or `snapshot.tasks` indicates pending work, resume with `graph.invoke(Command(resume=run.script_version), config, durability="sync")` when the awaited node is `approval_gate`, otherwise `graph.invoke(None, config, durability="sync")`. If there is no checkpoint and the run is not awaiting an absent review, invoke `graph.invoke({"run_id": run_id}, config, durability="sync")`. Catch `SourceError` -> node `"ingest_sources"`; `NoEvidence` -> `"retrieve_evidence"`; `UnknownProfile`/`ModelError` -> `"draft_or_revise_script"`; record `store.transition(run_id, "failed", Step(actor="system", node=node, event=str(exc), usage=getattr(exc, "usage", None)), stop_reason=str(exc))`. Catch any other `Exception` at this worker edge and return without changing stored state.
- `tests/graph/studio.py`: provide `WritingGateway` recording `requests: list[ScriptRequest]` and returning `ScriptReply(script=make_script(version=request.version), usage=None)`; provide `make_index(engine)` using the deterministic embedding pattern already used by `tests/rag/test_index.py`; provide `make_runner(store, nodes, engine, checkpointer)` using `build_graph` and `make_run_lock(engine)`.

**Definition of done:**
- [ ] `tests/graph/test_workflow.py`, `test_ingest_moves_to_drafting_and_indexes`: call `nodes.ingest_sources({"run_id": run.id})` on a `created` run with one readable artifact; assert run status `drafting` and evidence retrieval can see indexed content; proves spec 2.
- [ ] `tests/graph/test_workflow.py`, `test_draft_writes_version_one_and_does_not_repeat_without_revise`: initial advance stores script version 1 and one gateway call; second advance makes no new version and no gateway call; proves specs 4–5.
- [ ] `tests/graph/test_workflow.py`, `test_allow_policy_awaits_approval_and_approve_dispatches_one_pending_job_per_scene`: with N scenes, advance to `awaiting_approval` with policy stored; `service.review(..., ApproveScript(script_version=1))`; assert status `rendering`, exactly N `RenderJob` rows, each `pending`, and `QueueDispatcher.rendered` has only pending ids; proves specs 6, 9, 18, 23.
- [ ] `tests/graph/test_workflow.py`, `test_reject_stops_without_render`: rejection stores the reason and creates no job; proves spec 10.
- [ ] `tests/graph/test_workflow.py`, `test_revise_twice_writes_next_versions_with_feedback`: two `ReviseScript` reviews produce versions 2 and 3 and gateway requests carry previous versions and feedback; proves specs 11–12.
- [ ] `tests/graph/test_workflow.py`, `test_edit_writes_next_version_with_only_named_scenes`: an `EditScript` on an `awaiting_approval` run saves the next version with only named scene replacements and then evaluates policy; proves spec 13.
- [ ] `tests/graph/test_workflow.py`, `test_edit_into_denial_stops_without_render`: an edit whose next version policy denies ends `stopped_without_render` and dispatches nothing; proves specs 14 and 22.
- [ ] `tests/graph/test_workflow.py`, `test_auto_approve_records_grant_and_dispatches`, `test_auto_approve_over_budget_dispatches_nothing`: auto approval stores `ApprovalGrant` with `decision="auto_approved"` and dispatches; over-budget auto approval stops without render and dispatches nothing; proves specs 20–21.
- [ ] `tests/graph/test_workflow.py`, `test_dispatch_uses_only_pending_jobs_and_is_idempotent`: seed one pending and one succeeded job for an approved version; dispatch calls `render_scene` only for the pending id; a second dispatch adds no jobs and does not dispatch the succeeded job; proves specs 24–25.
- [ ] `tests/graph/test_workflow.py`, `test_advance_twice_at_awaiting_without_review_makes_no_calls`: second advance makes no model or dispatcher call; proves specs 26–27.
- [ ] `tests/graph/test_crashes.py`, `test_four_workers_write_one_script`: four threads call `WorkflowRunner.advance` for a run needing its first script; assert exactly one stored version and one `ScriptRequest`; proves spec 28.
- [ ] `tests/graph/test_crashes.py`, `test_recovery_before_checkpoint_matches_uninterrupted`: start a run, discard the first checkpointer, build a new graph/runner over the same store, complete with approve; assert final status, version, review, and jobs equal the uninterrupted baseline; proves specs 29–30.
- [ ] `tests/graph/test_workflow.py`, `test_expected_failures_record_reason_node_and_spend`: parametrise `SourceError`, `NoEvidence`, `UnknownProfile`, `ModelError`/`MissingKey`; assert status `failed`, `stop_reason`, and the latest `AuditEvent` has the expected `Step.node` and `Step.usage`; proves specs 31–34.
- [ ] `tests/graph/test_workflow.py`, `test_unexpected_error_leaves_prior_state`: a gateway raising `RuntimeError` leaves the run unchanged; proves spec 35.

**Verify:**
```bash
python -m pytest tests/graph/test_workflow.py tests/graph/test_crashes.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Checkpointer and migration entry point
<!-- phase: 4 -->
<!-- targets: pyproject.toml, uv.lock, src/studio/graph/checkpointer.py, src/studio/migrate.py, tests/graph/test_checkpointer.py -->
<!-- frozen: tests/graph/test_workflow.py, tests/graph/test_crashes.py, tests/graph/test_service.py, tests/store/test_reviews.py, tests/domain/test_review.py, frontend/src/domain.test.ts -->

**Goal:** `python -m studio.migrate` upgrades the review/evidence tables and creates checkpoint tables idempotently, and a paused Postgres run resumes through a fresh pool.

**Changes:**
- `pyproject.toml` and `uv.lock`: add exact dependency `langgraph-checkpoint-postgres==3.3.0`.
- `src/studio/graph/checkpointer.py`: `open_checkpointer(settings: Settings)` is an `@contextmanager` yielding `InMemorySaver()` when `settings.database_url` starts with `"sqlite"`; otherwise open `ConnectionPool(settings.database_url, kwargs={"autocommit": True, "row_factory": dict_row, "prepare_threshold": 0})`, construct `PostgresSaver(pool)`, call `.setup()`, yield it, and close the pool. `make_checkpoint_tables(settings)` is a no-op for SQLite and calls the same Postgres `setup()` once for Postgres.
- `src/studio/migrate.py`: `main() -> None` builds `alembic.config.Config("alembic.ini")`, runs `alembic.command.upgrade(config, "head")`, then `make_checkpoint_tables(Settings())`. Add `if __name__ == "__main__": main()`.
- `tests/graph/test_checkpointer.py`: use `@pytest.mark.postgres` and the existing `postgres_url`/`postgres_engine` fixtures for table existence and resume tests; use the SQLite `engine` for the `InMemorySaver` test.

**Definition of done:**
- [ ] `tests/graph/test_checkpointer.py`, `test_open_checkpointer_returns_memory_for_sqlite`: with `Settings(database_url="sqlite+pysqlite:///:memory:")`, `with open_checkpointer(settings) as saver:` yields `InMemorySaver`; proves the SQLite branch without a server.
- [ ] `tests/graph/test_checkpointer.py`, `test_migrate_creates_evidence_review_and_checkpoint_tables`, marked `@pytest.mark.postgres`: run `subprocess.run([sys.executable, "-m", "studio.migrate"], env={**os.environ, "STUDIO_DATABASE_URL": postgres_url}, check=True)` twice; after each run `sqlalchemy.inspect(engine).get_table_names()` contains `"evidence"`, `"review_commands"`, `"checkpoints"`, `"checkpoint_blobs"`, `"checkpoint_writes"`; proves specs 36–37.
- [ ] `tests/graph/test_checkpointer.py`, `test_paused_postgres_run_resumes_with_new_pool`, marked `@pytest.mark.postgres`: advance a run to `awaiting_approval` with `open_checkpointer`; close it; store `ApproveScript`; open a new `open_checkpointer` and new `WorkflowRunner`; call `advance`; assert final status `rendering`, one `RenderJob` per scene, and the same review record as a single-process baseline; proves spec 29’s Postgres case and the cross-process half of intent item 5.

**Verify:**
```bash
python -m pytest tests/graph/test_checkpointer.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Review-command field names or `SceneSpec` fields may differ from the assumptions above; Phase 1’s domain tests catch that immediately before any graph work depends on it.
- `FilmRun` may not already carry all `NewRun` fields; Phase 2’s `test_start_stores_run_and_sources_and_advances` catches a mismatch before the workflow phase.
- LangGraph `Command`/`interrupt` semantics are easy to get wrong, especially re-running a node after resume; Phase 3’s revise/edit/approval tests and `test_advance_twice_at_awaiting_without_review_makes_no_calls` catch side effects before `interrupt`.
- A crash between job insertion and dispatch can duplicate jobs or re-dispatch non-pending jobs; Phase 3’s idempotent dispatch test catches it.
- Postgres-only locking/checkpoint behaviour can be skipped without `STUDIO_TEST_POSTGRES_URL`; the Postgres-marked Phase 2 and Phase 4 tests are the gate, and CI must provide the URL.

## Open questions
- The design does not name the literal `action` values or JSON field shape; assumed `approve`, `reject`, `revise`, `edit` with `script_version`, `reason`, `feedback`, and `scenes` as above.
- The design says “a scene that does not fit” but does not define it; assumed it means a replacement that makes the revalidated `FilmScript` invalid, so `edited` catches `pydantic.ValidationError` and raises `EditRefused`.
- The design does not show `FilmRun`’s exact existing fields; assumed the existing model already has `id`, `brief`, `script_model`, `video_model`, `auto_approve_script`, `status`, `script_version`, `stop_reason`, and `outcome`.
- The design does not give the exact `SourceSpec`/`SourceFile` artifact-key helper signature; assumed `source_key(run_id, name)` is the existing helper from `studio.artifacts`.
- The design does not specify the Postgres checkpoint table names beyond “checkpoint tables”; assumed `checkpoints`, `checkpoint_blobs`, and `checkpoint_writes` from `langgraph-checkpoint-postgres==3.3.0`.
- The design does not show the policy fixture shape for a guaranteed deny; assumed the existing `YamlPolicyEngine`/`load_rules` path can produce the deny cases, and tests assert the resulting stored status rather than a policy internal.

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

