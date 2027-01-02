# Behind the scenes

Students can't see what the studio knew after each step of a run, what the trace saw of it, or where any of it is kept. The state isn't in LangGraph: a checkpoint holds the run's id and the next step, and the Pydantic objects are rows in Postgres. A third tab beside Script and Film shows the run as a film editor's timeline, one row for each kind of object with the place where it's kept, and under it the chosen step: its objects before and after, its spans, and where it wrote. It is built in 3 pieces, one SDLC feature each, in order, each on the code the earlier ones merged: extend those files, never redesign them.

## Rules for every piece

- **Nothing new is saved.** No table, column, migration, event, span or setting. The steps are worked out from the audit trail, the scripts, the spans and the checkpoints each time somebody asks. `contracts/domain.schema.json` doesn't change.
- **The backend says what happened and where; the page says it in words.** Table names come from the row classes (`__tablename__`), never typed a second time. The page has no list of tables.
- **It only reads.** Whoever may read a run may read its steps.
- **Tests** run offline: pytest with the fixtures named under Facts, vitest with `fakeStudio`. None is removed or weakened. `ruff check`, `ruff format --check`, `mypy` and `npm run lint` stay clean.
- **Look and feel**: extend `frontend/src/styles.css` with its own variables and no new colour: `--ink` for a step that is done, `--tape` only where a person decides, `--petrol` for what this step wrote, `--line` for what is over, a dashed `--pencil` border for what isn't there yet, `--stop` for the playhead and for errors. Archivo, narrow (`font-stretch: 78%`) inside clips and cells. White sheets on the table, no shadows, no new font. It works at 390 px: only the timeline scrolls sideways, and its first column stays.
- **Words**: plain sentences with the straight apostrophe `'`; code names (`FilmRun`, `render_jobs`) as they are in the code.
- **Never in scope**: changing what a step does, the Script and Film pages (History and Trace stay there), playing a run by itself, a link into Jaeger, editing anything.

## Facts the plan must not guess

Read from the code on 2027-01-02, and from one real run. Use these exactly.

- `AuditEvent` has `sequence at actor node event changes usage`. Its `node` is a method name of `StudioNodes` (`ingest_sources retrieve_evidence draft_or_revise_script evaluate_policy approval_gate dispatch_scene_renders assemble_film finalize stop_without_render`), or `render_scene` or `compensate` (a worker), or `api`. Events of `api`: `run_created`, `review_approve`, `review_edit`, `review_reject`, `review_revise`, `scene_resumed`, `takeover_denied`, `run_cancelled`.
- `StateChange(field, before, after)`. `field` is a bare field of `FilmRun` (`status`); a whole new object with `before=None`: `policy_decision`, `review`, `approval`, `render_jobs.<scene>`, `render_results.<scene>`, `compensation_tasks.<id>`; one field of it: `render_jobs.<scene>.status`; or `evidence`, whose `after` is a list of `EvidenceRef` without `quote`. `revision` and `updated_at` are never told (`BOOKKEEPING` in `store/changes.py`), nor is a field of a new run that is null.
- A script's text isn't in the audit trail: only the run's `script_version` changes. `ScriptRow` has `run_id`, `version`, `body`; a version never changes.
- `SpanView` (`telemetry/run_spans.py`): `id parent_id name started_at duration_ms status attributes`. A span without a parent is named like the node, or is `video.submit`, `video.poll`, `video.fetch` (rendering) or `policy.evaluate` (the API, when a scene is resumed). `approval_gate` has one that ends with `studio.outcome = waits_for_a_person`, and a second one after the decision. `evidence.ingest` has `studio.evidence.pieces`.
- `self._graph.get_state_history(config)` gives `StateSnapshot`s, the newest first: `next` is a tuple of node names, empty at the end; `created_at` is an ISO text or None (`langgraph/types.py` of 1.3.6). A run begins with two, `next` being `__start__` and `ingest_sources`; then there is one after each node. `langgraph` has no type for `thread_id`: copy `config` from `WorkflowRunner._advance`.
- `PGVectorStore` puts `data_` before the `table_name` it is given (`llama_index/vector_stores/postgres/base.py`), so the offline profile's table is `data_evidence_mock_64`.
- `Container` has `settings catalog store runner traces tracing`. `catalog.embedding_profile(settings.embedding_profile)`. `Settings`: `database_url` (`.get_secret_value()` begins with `sqlite` or `postgresql`), `s3_bucket`, `redis_url`, `otlp_endpoint`; the last three may be None.
- `tests/api/conftest.py`: `desk.waiting_run()`, `desk.review(run_id, "approve")`, `desk.dispatcher.drain()`, `desk.container.tracing.force_flush()` before spans are read. `tests/graph/studio.py`: `Studio(engine)`, `.start()`, `.review(run, command)`, `.runner`; `tests/store/` has the store's tests; `tests/builders.py` has `make_script`.
- Contracts: `python -m studio.api.contract` writes `contracts/openapi.json`, then `npm run types` writes `frontend/src/api/schema.ts`. Both are committed with the change.
- Frontend: `useRunContext()` gives `view` (`view.run`); `useAudit` in `api/queries.ts` is the pattern for reading again while a run goes on; `needsWatching(status)`; `duration(ms)`, `title(name)`, `count(n, "row")`, `RUN_WORDS`, `money` in `lib/words.ts`; `Problem` shows an error with `onRetry`. `open(path)` and `expectNoAccessFault()` in `frontend/tests/studio.tsx`.

## Done

Nothing yet.

## Piece 1: The steps of a run

`GET /api/runs/{run_id}/steps` tells a run step by step: the objects before and after, the spans, the bookmark, and what went into which store.

- `src/studio/steps.py`, `DomainModel`s: `ObjectChange(model: Text, key: Text | None, table: Text, is_new: bool, before: dict | None, after: dict)`; `StoreWrite(store: Literal["database","vectors","checkpoints","files","queue","traces"], place: Text, count: int | None, what: Literal["new","changed"])`; `RunStep(number, node: Text, actor: Text, began_at, ended_at, waits: bool, events: tuple[Text, ...], objects, spans: tuple[SpanView, ...], bookmark: Bookmark | None, writes)`; `StoreNames` with one `Text` for each store; `RunSteps(run_id, stores: StoreNames, steps)`.
- **Steps**: events in order; neighbours of one node are one step. `review_*` belongs to `approval_gate`. `actor` is that of the step's first event, or `agent`.
- **Objects**: fold the changes. `before` is the object before the step, `after` the one at its end; both have every field of the model except `BOOKKEEPING` (and `quote`), null where nothing was told. Keys: none for `FilmRun`, the id for `EvidenceRef`, the scene for `RenderJob` and `RenderResult`, the script's version for `FilmScript`, `PolicyDecision`, `ScriptReview`, `ApprovalGrant`, the id for `CompensationTask`. A new `script_version` brings a `FilmScript` with the version before it as `before`. `is_new` means a new row. One that ends as it began is left out.
- **Spans**: a top one goes, with its children, to the first step of its node whose last event isn't before its start (`video.*` is `render_scene`, `policy.evaluate` is `api`); without one it is a step of its own, in its place by time. `waits` is true when the step's last top span waits for a person.
- **Bookmarks**: `Bookmark(at, next: Text | None)` and `WorkflowRunner.bookmarks(run_id)`, the earliest first. Each goes to the last graph step that had begun, or to the first one; the step shows its last.
- **Writes**: rows by table from `objects`, `audit_events`, `run_spans`, `checkpoints`; pgvector's table at `sources_read`; files `runs/<run>/sources/` at `run_created`, `clips/` for each `clip_stored`, `film/` (2) when `finalize` follows `assemble_film`; queue `advance:<run>` at `run_created`, each `review_*` and when `assemble_film` follows `render_scene`, `render:<job>:<attempt>` for each new job and retry.
- `RunStore.list_scripts(run_id)`, the oldest first. `vector_table(profile)` in `rag/stores.py`, used by `PostgresVectors`, too. `store_names(settings)`: `Postgres` or `SQLite`; `Postgres, pgvector`, `Postgres, LangGraph`, `S3 bucket`, `Redis`, or `memory`; traces `Postgres` and, with an endpoint, `Postgres and Jaeger`.
- Tests: `tests/test_steps.py` (pure), `tests/api/test_steps.py` (approve, edit, a retry, a run that waits, a cancelled one, 404), beside those of the store and the runner.

## Piece 2: The timeline

The tab "Behind the scenes" at `/runs/:id/behind`: the steps as clips, a row for each kind of object and store, and the red playhead after the chosen step.

- `useSteps(run)` in `queries.ts`, key `["steps", run.id, run.updated_at]`, read again as `useAudit` is.
- `lib/steps.ts`: `wordsOf(step, earlier)` gives `{title, does, code, file}` for every node, by the review for `approval_gate` ("Mara edits", "Mara approves", "A person decides" while it waits) and "Check again" the second time; `tracksOf(run)` gives `{name, place, ends, segments: {from, to, label}[]}`; `cellsAt(track, at, steps)` gives the cells of a row, `{span, label, look: "now" | "kept" | "over" | "ahead" | "none"}`, whose spans add up to the number of steps. Nothing that is known reaches beyond `at`.
- Rows: the objects in the order of their first change, `FilmRun` by status, scripts by version, jobs by how many are in which status, results by cost; then audit events and spans (`+2`), vectors, checkpoints (`next: …`), files, queue. `place` is the store's name and the table. A row without anything is left out.
- `parts/tracks.tsx`: a `<table>` with a caption; each step is a column heading with a button, `aria-current="step"`, its title and its time. Back and Next beside it. The look is never told by colour alone: a legend, and hidden words for "written in this step" and "not there yet".
- `pages/behind.tsx`: the chosen step is `?step=6` in the address (`replace`), so a teacher can send it; without it, the newest, which follows a run that goes on. A wrong number means the newest. Under the table stand the step's title, what it does and where its code is, in an `aria-live` sheet.
- `pages/run.tsx`: the tab; the strip of scenes isn't shown there, because two strips confuse.
- Tests: `frontend/tests/steps.test.ts` (words, rows, cells) and `behind.test.tsx` (the tab, picking, Back and Next, the address, a wrong number, an error, a run that goes on, no access fault). `makeSteps()` in `fake-studio.ts`.

## Piece 3: The step's sheet

Under the timeline, all there is to know about the chosen step, and how to see it with one's own eyes.

- `lib/state.ts`: `stateAt(steps, at)`, the newest of each object up to that step; `changedFields(before, after)` gives `{path, before, after}[]`, going into objects and lists (`scenes[1].prompt`), a whole value where one side is missing.
- `parts/step-sheet.tsx`, in the sheet of piece 2, with four parts:
  - **The state after this step**: a card for each changed object, its model on the left of the head and its table on the right; every field as JSON, a changed one marked, with `<del>` and `<ins>` when the object was there before, and for a list or an object only the leaves that changed. `FilmRun` stays in the first column. Then "There from before, and unchanged": a `<details>` for each other object with all its fields as they were just then.
  - **What the trace saw**: the step's spans as a tree, each with a bar placed in the step's time, its duration, its scene and its outcome; a failed one says so. While a person decided, a `--tape` bar says that nothing ran. Without spans: "No span. The trace begins with the workflow's first step."
  - **Where it went**: a table of `writes`: the store's name, the place, and "3 new rows" or "1 row changed"; the checkpoint says what comes next.
  - **Look for yourself**, only when `stores.database` is `Postgres`: `docker compose exec postgres psql -U studio -c "select body from render_jobs where run_id = '…'"` for the first changed object's table (`runs` is asked by `id`), and a button that copies it.
- A note says what surprises: the checkpoint holds only the run's id, and the trace's id is the run's.
- Tests: `frontend/tests/state.test.ts` and `sheet.test.tsx` (a new object, a changed one, a leaf in a script, unchanged ones opened, spans and the wait, no span, the command and its absence, no access fault).
