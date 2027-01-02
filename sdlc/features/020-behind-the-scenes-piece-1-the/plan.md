<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/behind-the-scenes.md#rules-for-every-piece,docs/behind-the-scenes.md#facts-the-plan-must-not-guess,docs/behind-the-scenes.md#piece-1@f6d3f9a -->
## Approach

Add a pure `src/studio/steps.py` read model that groups audit events into steps, folds object changes, attaches spans and bookmarks, and derives store writes; expose it through the existing run API beside `show_run`, adding only read helpers (`RunStore.list_scripts`, `WorkflowRunner.bookmarks`, `vector_table`) and regenerating the committed contracts. Prove it in small phases: pure grouping/objects, spans/bookmarks/writes, API/contracts, then scenario coverage and the full offline suite.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `GET /api/runs/{run_id}/steps` returns `RunSteps` with store names and ordered steps for a run; events are grouped by node in order, `review_*` belongs to `approval_gate`, each step's actor comes from its first event or is `agent`, and a missing run is 404. | 1, 2, 3, 14, 15 | 3 |
| Object changes are folded into `ObjectChange`s with model, key, table, `is_new`, and before/after objects; `BOOKKEEPING` and `quote` are absent, unchanged objects are left out, and a new `script_version` gets the previous script as `before`. | 5, 6 | 1 |
| Spans are attached to the first step of their node after their start, with children and the `video.*`/`policy.evaluate` mappings, or become their own step by time; `waits` is true when the step's last top span waits for a person; bookmarks are placed earliest-first and the step shows its last. | 7, 8, 9 | 2 |
| Writes are reported for `database`, `vectors`, `checkpoints`, `files`, `queue` and `traces` as designed, with rows by table, the pgvector table at `sources_read`, file and queue places, and store names from settings. | 10, 11, 12, 13 | 1, 2, 3 |
| The new pure and API tests in `tests/test_steps.py` and `tests/api/test_steps.py` cover approve, edit, retry, a run that waits, a cancelled one and 404, beside the store and runner tests. | 16 | 4 |
| The existing tests still pass. | 16 | 4 |

## Phase 1: Pure steps, actors, and folded objects

<!-- phase: 1 -->
<!-- targets: src/studio/steps.py, src/studio/graph/runner.py, tests/test_steps.py -->
<!-- frozen: tests/api/conftest.py, tests/graph/studio.py, tests/builders.py, contracts/domain.schema.json -->

**Goal:** A reviewer can see that audit events become ordered steps with correct actors, and that object changes fold into `ObjectChange`s without bookkeeping fields.

**Changes:**
- `src/studio/graph/runner.py`: add a `Bookmark` domain model beside the runner types, using the same `DomainModel` base already imported in that module:
  ```python
  class Bookmark(DomainModel):
      at: datetime
      next: str | None
  ```
  Do not implement `WorkflowRunner.bookmarks` yet; that is Phase 2.
- `src/studio/steps.py`: create the pure read model. Use `from __future__ import annotations`. Import `DomainModel`, `AuditEvent`, `FilmRun`, `EvidenceRef`, `RenderJob`, `RenderResult`, `FilmScript`, `PolicyDecision`, `ScriptReview`, `ApprovalGrant`, `CompensationTask` and `StateChange` from the same module `src/studio/store/run_store.py` imports them from. Import `BOOKKEEPING` from `studio.store.changes`. Import `SpanView` from `studio.telemetry.run_spans`. Import `Bookmark` from `studio.graph.runner`. Import `Settings` from the same module that defines `Container`/`Settings` for the API. Import row classes from the same module `run_store.py` imports its rows from; never type a table name as a string.
- `src/studio/steps.py`: define exactly:
  ```python
  class ObjectChange(DomainModel):
      model: str
      key: str | None
      table: str
      is_new: bool
      before: dict[str, object] | None
      after: dict[str, object]

  class StoreWrite(DomainModel):
      store: Literal["database", "vectors", "checkpoints", "files", "queue", "traces"]
      place: str
      count: int | None
      what: Literal["new", "changed"]

  class StoreNames(DomainModel):
      database: str
      vectors: str
      checkpoints: str
      files: str
      queue: str
      traces: str

  class RunStep(DomainModel):
      number: int
      node: str
      actor: str
      began_at: datetime
      ended_at: datetime
      waits: bool
      events: tuple[str, ...]
      objects: tuple[ObjectChange, ...]
      spans: tuple[SpanView, ...]
      bookmark: Bookmark | None
      writes: tuple[StoreWrite, ...]

  class RunSteps(DomainModel):
      run_id: str
      stores: StoreNames
      steps: tuple[RunStep, ...]
  ```
- `src/studio/steps.py`: add:
  ```python
  def store_names(settings: Settings) -> StoreNames
  def build_run_steps(
      run_id: str,
      *,
      events: Sequence[AuditEvent],
      scripts: Sequence[FilmScript],
      spans: Sequence[SpanView],
      bookmarks: Sequence[Bookmark],
      settings: Settings,
      vector_table_name: str,
  ) -> RunSteps
  ```
  In Phase 1, `build_run_steps` groups events and folds objects; set `spans=()`, `bookmark=None`, `writes=()`, `waits=False` for every step. Later phases replace those placeholders.
- `store_names`: read `settings.database_url.get_secret_value()`; `postgresql` starts Postgres, `sqlite` starts SQLite. Return `Postgres, pgvector` and `Postgres, LangGraph` for Postgres, otherwise `memory`; `files` is `S3 bucket` when `settings.s3_bucket` is truthy else `memory`; `queue` is `Redis` when `settings.redis_url` is truthy else `memory`; `traces` is `Postgres and Jaeger` when `settings.otlp_endpoint` is truthy else `Postgres`.
- Event grouping: sort by `sequence`; map `review_approve`, `review_edit`, `review_reject` and `review_revise` to node `approval_gate`; adjacent events with the same mapped node form one step; `actor` is the first event’s non-null actor or `"agent"`; `began_at`/`ended_at` are the first/last event `at`; `events` holds the event names in order; `number` is 1-based.
- Object folding: process events inside each step in order, maintaining object identity across steps. Use these identities and tables from the existing row classes:
  - `status` -> `FilmRun`, key `None`, table `FilmRunRow.__tablename__`.
  - `evidence` -> one `EvidenceRef` per id, key `id`, table the evidence row class `__tablename__`; drop `quote`.
  - `render_jobs.<scene>` and `render_jobs.<scene>.status` -> `RenderJob`, key scene, table `RenderJobRow.__tablename__`.
  - `render_results.<scene>` -> `RenderResult`, key scene, table its row class `__tablename__`.
  - `script_version` -> `FilmScript`, key the new version text, table `ScriptRow.__tablename__`; `after` is the matching `FilmScript` from `scripts` with `BOOKKEEPING` removed, `before` is the immediately preceding script in version order or `None`, `is_new=True`.
  - `policy_decision` -> `PolicyDecision`, key its `version`.
  - `review` -> `ScriptReview`, key its `version`.
  - `approval` -> `ApprovalGrant`, key its `version`.
  - `compensation_tasks.<id>` and nested fields -> `CompensationTask`, key id, table `CompensationTaskRow.__tablename__`.
  - Ignore `revision`, `updated_at` and `quote`.
  For every object, build `before` and `after` dictionaries containing every Pydantic model field except names in `BOOKKEEPING` and `"quote"`, with `None` for fields never told. `is_new` is true when the identity first appears in this step. Omit the `ObjectChange` when the filtered `before` and `after` dictionaries are equal.
- `tests/test_steps.py`: add pure tests using `datetime(2027, 1, 2, tzinfo=timezone.utc)`, `AuditEvent(...)`, `StateChange(field=..., before=..., after=...)`, `SpanView(...)`, and `Settings.model_construct(database_url=SecretStr("sqlite://"), s3_bucket=None, redis_url=None, otlp_endpoint=None)`.

**Definition of done:**
- [ ] `tests/test_steps.py`, `test_groups_events_and_actors`: create four events: `ingest_sources` sequence 1 actor `"agent"`, `ingest_sources` sequence 2 actor `"worker"`, `draft_or_revise_script` sequence 3 actor `None`, `review_approve` node `api` sequence 4 actor `"operator"`. Call `build_run_steps(...)` and assert nodes `("ingest_sources", "draft_or_revise_script", "approval_gate")`, event tuples `("a", "b")`, `("c",)`, `("review_approve",)`, actors `("agent", "agent", "operator")`, and `began_at`/`ended_at` from the matching event times.
- [ ] `tests/test_steps.py`, `test_objects_fold_changes_and_omit_unchanged`: one step changes `FilmRun.status` from `"queued"` to `"running"` and adds one `EvidenceRef`; assert a `FilmRun` `ObjectChange` with `key is None`, `is_new is False`, `before["status"] == "queued"`, `after["status"] == "running"`, `table == FilmRunRow.__tablename__`, and no `updated_at`/`revision`; assert one `EvidenceRef` change with `key == evidence.id`, `is_new is True`, `before is None`, `after` has `id` and no `quote`; add a second event that leaves `status` unchanged and assert it adds no second `FilmRun` change.
- [ ] `tests/test_steps.py`, `test_new_script_version_uses_previous_script`: pass scripts `[make_script(version=1), make_script(version=2)]` and one `script_version` change `1 -> 2`; assert one `FilmScript` `ObjectChange` with `key == "2"`, `is_new is True`, `before["version"] == 1`, `after["version"] == 2`, and no `BOOKKEEPING` or `quote` keys.
- [ ] `tests/test_steps.py`, `test_store_names_follow_settings`: parametrize SQLite/Postgres, S3/memory, Redis/memory, OTLP/Postgres-only and assert every `StoreNames` field from `store_names(settings)`.
- [ ] `python -m pytest tests/test_steps.py -v -k "groups_events or objects_fold or new_script or store_names"` passes.

**Verify:**
```bash
python -m pytest tests/test_steps.py -v -k "groups_events or objects_fold or new_script or store_names"
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Spans, waits, bookmarks, and writes

<!-- phase: 2 -->
<!-- targets: src/studio/steps.py, src/studio/graph/runner.py, tests/test_steps.py, tests/graph/test_steps_runner.py -->
<!-- frozen: tests/api/conftest.py, tests/graph/studio.py, tests/builders.py, contracts/domain.schema.json -->

**Goal:** A reviewer can see spans and children attached to the right steps, waiting marked, bookmarks placed, and writes derived from rows and activity.

**Changes:**
- `src/studio/graph/runner.py`: implement:
  ```python
  def bookmarks(self, run_id: str) -> list[Bookmark]
  ```
  Use `config = {"configurable": {"thread_id": run_id}}` exactly as `_advance` does. Read `self._graph.get_state_history(config)`, skip snapshots whose `created_at` is `None`, parse with `datetime.fromisoformat`, set `next = snapshot.next[0] if snapshot.next else None`, and return the bookmarks sorted by `at` ascending.
- `src/studio/steps.py`: implement `_attach_spans(steps, spans) -> tuple[RunStep, ...]`. Top-level spans are those with `parent_id is None`; group direct children by `parent_id`. Map `video.submit`, `video.poll`, `video.fetch` to `render_scene`, `policy.evaluate` to `api`, otherwise use the span name. For each top span in `started_at` order, attach it and its direct children to the first step whose `node` equals the mapped node and whose `ended_at` is not before the top span’s `started_at`. If no such step exists, create a new step with `node=top.name`, `actor="agent"`, `began_at=top.started_at`, `ended_at=top.started_at + timedelta(milliseconds=top.duration_ms)`, `events=()`, `objects=()`, `spans=(top, *children)`, `bookmark=None`, `writes=()`. After all spans, sort steps by `(began_at, original number)` and renumber 1..N. Set `waits` on each step from the last top-level span by `started_at`: true only when `attributes.get("studio.outcome") == "waits_for_a_person"`, otherwise false.
- `src/studio/steps.py`: implement `_place_bookmarks(steps, bookmarks) -> tuple[RunStep, ...]`. Consider only steps with at least one event. For each bookmark in input order (already earliest first), choose the last such step whose `began_at <= bookmark.at`; if none, choose the first event step; if there is no event step, choose the first step. Overwrite that step’s `bookmark`, so a step receiving several shows the last. Steps with no bookmark keep `None`.
- `src/studio/steps.py`: implement `_writes(run_id, steps, settings, vector_table_name) -> tuple[RunStep, ...]`:
  - Database object rows: group `step.objects` by `(table, "new" if is_new else "changed")` and add `StoreWrite(store="database", place=table, count=group_size, what=...)`.
  - Database audit rows: for each step with events add `StoreWrite("database", AuditEventRow.__tablename__, len(step.events), "new")`.
  - Database span rows: for each step with spans add `StoreWrite("database", RunSpanRow.__tablename__, len(step.spans), "new")`.
  - Database checkpoint rows: for each step with events add `StoreWrite("database", CheckpointRow.__tablename__, 1, "changed")`, using the existing checkpoint row class from the store package; do not type `"checkpoints"`.
  - Vectors: when a step has `EvidenceRef` object changes, add `StoreWrite("vectors", vector_table_name, count=number_of_evidence_changes, what="new")` at `place="sources_read"`.
  - Files: `run_created` event adds `StoreWrite("files", f"runs/{run_id}/sources/", None, "new")`; every `clip_stored` event adds `StoreWrite("files", "clips/", 1, "new")`; when `finalize` follows `assemble_film`, add `StoreWrite("files", "film/", 2, "new")`.
  - Queue: `run_created`, every `review_*` event, and `assemble_film` immediately after `render_scene` add `StoreWrite("queue", f"advance:{run_id}", 1, "new")`. For each new `RenderJob` or retry change whose `after` has `id` and `attempt`, add `StoreWrite("queue", f"render:{job_id}:{attempt}", 1, "new")` once per job/attempt pair.
  - Traces: for each step with spans add `StoreWrite("traces", store_names(settings).traces, len(step.spans), "new")`.
- `src/studio/steps.py`: update `build_run_steps` to call `_attach_spans`, `_place_bookmarks`, and `_writes` after event grouping/object folding, then renumber the final steps.
- `tests/test_steps.py`: add tests with explicit `SpanView` and `Bookmark` sequences.
- `tests/graph/test_steps_runner.py`: add a pure runner test using a fake graph object with `get_state_history(config)` returning `SimpleNamespace(next=..., created_at=...)` snapshots newest first; construct `WorkflowRunner(store=object(), lock=object(), graph=fake_graph)`.

**Definition of done:**
- [ ] `tests/test_steps.py`, `test_attaches_span_children_and_maps_video`: events `ingest_sources` at `t0`, `render_scene` at `t1`, `assemble_film` at `t2`; top span `video.submit` starts at `t1 - 1s` with child `video.poll`; assert it attaches to the `render_scene` step, the step’s `spans` contains both names, and the child has `parent_id` equal to the top span id.
- [ ] `tests/test_steps.py`, `test_span_without_step_becomes_own_step`: add a top span named `orphan` at `t1 + 0.5s`; assert a step with `node == "orphan"`, `events == ()`, `spans == (orphan_span,)`, and that renumbering places it by `began_at` among event steps.
- [ ] `tests/test_steps.py`, `test_waits_uses_last_top_span`: `approval_gate` step receives top span A with `attributes={"studio.outcome": "waits_for_a_person"}` at earlier time and top span B with `attributes={}` later; assert `waits is False`; a second case with only A asserts `waits is True`.
- [ ] `tests/test_steps.py`, `test_bookmarks_go_to_last_begun_step`: steps begin at `t0`, `t1`, `t2`; bookmarks at `t0.5`, `t1.5`, `t2.1`, `t2.5` with next values `a`, `b`, `c`, `d`; assert bookmarks land on steps 1, 2, 3, 3 and step 3 shows `d` only; assert a run with no bookmarks has `None` on every step.
- [ ] `tests/test_steps.py`, `test_writes_include_database_vectors_files_queue_and_traces`: build a run id `run-1`, events `run_created`, `ingest_sources` with evidence change, `dispatch_scene_renders` with new `RenderJob`, `scene_resumed` with retry `RenderJob` attempt 2, `clip_stored`, `assemble_film`, `finalize`. Assert `database` writes use row-class tables, `vectors` has `place="sources_read"` and `vector_table_name`, `files` has `runs/run-1/sources/`, `clips/` and `film/` count 2, `queue` has `advance:run-1`, `render:<job>:1` and `render:<job>:2`, and `traces` uses `store_names(settings).traces`.
- [ ] `tests/graph/test_steps_runner.py`, `test_bookmarks_are_earliest_first`: fake graph snapshots newest first with `created_at` strings and `next` tuples; assert `[b.next for b in runner.bookmarks("run-1")]` is earliest first and `next` is the first node or `None`.
- [ ] `python -m pytest tests/test_steps.py -v -k "spans or waits or bookmarks or writes"` and `python -m pytest tests/graph/test_steps_runner.py -v` pass.

**Verify:**
```bash
python -m pytest tests/test_steps.py -v -k "spans or waits or bookmarks or writes" && python -m pytest tests/graph/test_steps_runner.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: API endpoint, read helpers, and contracts

<!-- phase: 3 -->
<!-- targets: src/studio/store/run_store.py, src/studio/rag/stores.py, src/studio/api/*.py, contracts/openapi.json, frontend/src/api/schema.ts, tests/api/test_steps.py, tests/store/test_steps_store.py -->
<!-- frozen: tests/api/conftest.py, tests/graph/studio.py, tests/builders.py, contracts/domain.schema.json -->

**Goal:** A reviewer can call `GET /api/runs/{run_id}/steps`, see `RunSteps`, get 404 for a missing run, and confirm the generated contracts contain the operation.

**Changes:**
- `src/studio/store/run_store.py`: add:
  ```python
  def list_scripts(self, run_id: str) -> list[FilmScript]
  ```
  Implement it with the existing `_read` helper, `ScriptRow`, `select`, and `.where(ScriptRow.run_id == run_id).order_by(ScriptRow.version)`, so scripts are oldest first.
- `src/studio/rag/stores.py`: extract the existing pgvector base table-name expression from `PostgresVectors.__init__` into a private helper and add:
  ```python
  def vector_table(profile: EmbeddingProfile) -> str
  ```
  `vector_table` returns `f"data_{base_name}"`, because `PGVectorStore` prefixes `data_`; `PostgresVectors.__init__` must pass the same base name to `PGVectorStore`. Do not type `data_evidence_mock_64` anywhere.
- `src/studio/api/*.py`: in the run-routes module that declares `show_run_api_runs__run_id__get` and `show_audit_api_runs__run_id__audit_get` (assumed `src/studio/api/runs.py`), add:
  ```python
  @router.get("/api/runs/{run_id}/steps", response_model=RunSteps)
  def show_steps(run_id: str, ...) -> RunSteps
  ```
  Reuse the same container dependency, router instance and run-loading/access helper as `show_run`. On `RunNotFound` raise `HTTPException(status_code=404)`. Load `events = container.store.list_events(run_id)`, `scripts = container.store.list_scripts(run_id)`, `spans = container.traces.list(run_id)`, `bookmarks = container.runner.bookmarks(run_id)`, and `profile = container.catalog.embedding_profile(container.settings.embedding_profile)`. Return `build_run_steps(run_id, events=events, scripts=scripts, spans=spans, bookmarks=bookmarks, settings=container.settings, vector_table_name=vector_table(profile))`.
- `contracts/openapi.json` and `frontend/src/api/schema.ts`: regenerate by running `python -m studio.api.contract` and then `npm run types`; commit both generated files. Leave `contracts/domain.schema.json` unchanged.
- `tests/api/test_steps.py`: add the endpoint tests below. Use the `open_studio.client`/fixture client pattern used by neighbouring API tests, the `desk` fixture for setup, `desk.waiting_run()`, `desk.dispatcher.drain()` where needed, and `desk.container.tracing.force_flush()` before reading spans.
- `tests/store/test_steps_store.py`: add a store test using the same `store` fixture and `Step` construction pattern as the neighbouring `save_script` tests.

**Definition of done:**
- [ ] `tests/api/test_steps.py`, `test_steps_endpoint_returns_run_steps`: `run_id = desk.waiting_run()`, flush traces, GET `/api/runs/{run_id}/steps`; assert status 200, body has `run_id`, `stores` with all six keys, ordered `steps`, at least one `approval_gate` step, that step has `waits is True`, and `objects`/`writes` are lists.
- [ ] `tests/api/test_steps.py`, `test_steps_missing_run_is_404`: GET `/api/runs/does-not-exist/steps`; assert status 404.
- [ ] `tests/api/test_steps.py`, `test_steps_vectors_write_uses_profile_table`: start/read a run, GET steps, find the `ingest_sources` step, and assert a write with `store == "vectors"`, `place == vector_table(profile)`, `what == "new"` using the container’s real profile.
- [ ] `tests/store/test_steps_store.py`, `test_list_scripts_returns_oldest_first`: save script versions 2 then 1 for one run; assert `[script.version for script in store.list_scripts(run_id)] == [1, 2]`.
- [ ] Contract regeneration is stable: after copying the generated files to `/tmp`, re-running the two generators leaves them byte-identical.
- [ ] `python -m pytest tests/api/test_steps.py -v -k "returns_run_steps or missing_run or vectors"`, `python -m pytest tests/store/test_steps_store.py -v -k list_scripts`, and the contract `cmp` checks pass.

**Verify:**
```bash
python -m pytest tests/api/test_steps.py -v -k "returns_run_steps or missing_run or vectors" && python -m pytest tests/store/test_steps_store.py -v -k list_scripts && cp contracts/openapi.json /tmp/openapi.before.json && cp frontend/src/api/schema.ts /tmp/schema.before.ts && python -m studio.api.contract && npm run types && cmp /tmp/openapi.before.json contracts/openapi.json && cmp /tmp/schema.before.ts frontend/src/api/schema.ts
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Scenario coverage and regression

<!-- phase: 4 -->
<!-- targets: tests/api/test_steps.py -->
<!-- frozen: tests/api/conftest.py, tests/graph/studio.py, tests/builders.py, contracts/domain.schema.json -->

**Goal:** A reviewer can see the API steps tests cover approve, edit, retry, waiting, cancellation and 404, and the existing offline suite still passes.

**Changes:**
- `tests/api/test_steps.py`: add the scenario tests below. Use the same review, retry and cancel request helpers/payloads that neighbouring `tests/api/` tests already use; do not invent a new route or request field. For each scenario, call `desk.container.tracing.force_flush()` before GETting `/api/runs/{run_id}/steps`, and call `desk.dispatcher.drain()` where queued work must finish.

**Definition of done:**
- [ ] `tests/api/test_steps.py`, `test_steps_for_approve`: `run_id = desk.waiting_run()`, `desk.review(run_id, "approve")`, drain, flush, GET steps; find the `approval_gate` step and assert its `events` contains `"review_approve"`, its `actor` is the review event actor or `"agent"`, and the response remains 200 with an ordered step list.
- [ ] `tests/api/test_steps.py`, `test_steps_for_edit`: start a waiting run, send the same edit review payload as the existing edit API test, drain, flush, GET steps; assert the `approval_gate` step contains `"review_edit"` and that a `FilmScript` `ObjectChange` has `is_new is True`, `after["version"]` equal to the edited version, and `before["version"]` equal to the previous script version.
- [ ] `tests/api/test_steps.py`, `test_steps_for_retry`: create the same retry state as the existing retry API test, flush, GET steps; assert a queue write with `place` starting `"render:"` and a `RenderJob` `ObjectChange` for the retried scene/attempt, or an equivalent retry event is visible in the ordered steps.
- [ ] `tests/api/test_steps.py`, `test_steps_for_waiting_run`: `run_id = desk.waiting_run()`, flush, GET steps; assert the `approval_gate` step has `waits is True`, its last top-level span has `attributes["studio.outcome"] == "waits_for_a_person"`, and no `review_*` event appears before the decision.
- [ ] `tests/api/test_steps.py`, `test_steps_for_cancelled_run`: cancel the run using the same cancel request/helper as the existing cancellation API test, drain, flush, GET steps; assert 200 and that the ordered steps include `run_cancelled` or the cancelled run state, while the response still validates as `RunSteps`.
- [ ] `tests/api/test_steps.py`, `test_steps_missing_run_is_404` still passes from Phase 3.
- [ ] `python -m pytest tests/api/test_steps.py -v -k "approve or edit or retry or waiting or cancelled"` passes, then `python -m pytest -q && npm test` passes.

**Verify:**
```bash
python -m pytest tests/api/test_steps.py -v -k "approve or edit or retry or waiting or cancelled" && python -m pytest -q && npm test
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks

- Object folding mistakes (nested job/result/compensation fields, script-before lookup, `BOOKKEEPING`/`quote` filtering) would show wrong keys, tables, `is_new` or before/after objects; Phase 1’s `test_objects_fold_changes_and_omit_unchanged` and `test_new_script_version_uses_previous_script` catch these.
- Span mapping and ordering mistakes (`video.*`, `policy.evaluate`, own-step spans, last top span for `waits`) would attach spans to the wrong step; Phase 2’s span and waits tests catch these.
- Bookmark placement or ordering mistakes would put bookmarks on the wrong step or show an earlier bookmark; Phase 2’s bookmark test and fake runner test catch these.
- Write derivation mistakes (database table grouping, `sources_read`, `film/` count 2, queue retry key) would hide store activity; Phase 2’s writes test and Phase 3’s vectors API test catch these.
- API route or access mismatch would return 200 when it should 404, or fail to expose the operation; Phase 3’s API and contract checks catch these.
- A non-deterministic generator would leave `contracts/openapi.json` or `frontend/src/api/schema.ts` stale; Phase 3’s `/tmp` copy plus `cmp` check catches this.
- Retry/cancel/edit scenario setup may drift from existing API helper shapes; Phase 4’s scenario tests fail before the full suite is run.

## Open questions

- The supplied facts do not name the API run-routes module. The plan assumes it is `src/studio/api/runs.py`, targets `src/studio/api/*.py`, and instructs the builder to use the module that already declares `show_run_api_runs__run_id__get` and `show_audit_api_runs__run_id__audit_get`.
- The span reader method on `container.traces` is assumed to be `list(run_id)`. If the existing public reader is named differently, the builder must call that existing method and must not add a new table or span source.
- The API test client is assumed to be available as `open_studio.client`; if the neighbouring API tests use a different fixture attribute or helper, the builder must use that same pattern.
- `RunStep.number` is assumed 1-based; `began_at`/`ended_at` are the first/last event `at` for event steps, and a span-only step uses the span start and start plus duration.
- `Bookmark` is assumed to live in `src/studio/graph/runner.py`, and `store_names` in `src/studio/steps.py`, as stated by the spec’s assumptions.
- Trace writes are assumed to use `store_names(settings).traces` for steps with spans, matching the spec’s open-question assumption; database writes still report `run_spans` by its row-class table.
- Checkpoint database writes assume the store package already exposes a checkpoint row class; the plan forbids typing the table name and instructs the builder to use that existing class.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/020-behind-the-scenes-piece-1-the/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/020-behind-the-scenes-piece-1-the`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

