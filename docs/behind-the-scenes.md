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

Read from the code on 2027-01-02, and from real runs. Use these exactly.

- The types are in `frontend/src/api/schema.ts`, generated, and never written by hand: `RunSteps {run_id, stores, steps}`; `RunStep {number, node, actor, began_at, ended_at, waits, events, objects, spans, bookmark, writes}`, `number` from 1; `ObjectChange {model, key, table, is_new, before, after}`, `key` null for `FilmRun` only, `before` null for a new object but the version before it for a `FilmScript`; `StoreWrite {store, place, count, what}`, `count` may be null, `what` is `"new"` or `"changed"`; `Bookmark {at, next}`, `next` null at the end; `StoreNames {database, vectors, checkpoints, files, queue, traces}`, such as `"Postgres"` and `"Postgres, pgvector"`, or `"SQLite"` and `"memory"`.
- `node` is one of `ingest_sources retrieve_evidence draft_or_revise_script evaluate_policy approval_gate dispatch_scene_renders assemble_film finalize stop_without_render` (the workflow, `src/studio/graph/nodes.py`), `render_scene` (`src/studio/worker/render_service.py`), `compensate` (`src/studio/worker/compensation.py`) or `api` (`src/studio/graph/service.py`). Events of `api`: `run_created`, `scene_resumed`, `takeover_denied`, `run_cancelled`. `approval_gate` has `review_approve`, `review_edit`, `review_reject` or `review_revise` once somebody has decided, and no event at all while it waits. Any step may have `run_failed`.
- A real run with an edit has 12 steps: api, ingest_sources, retrieve_evidence, draft_or_revise_script, evaluate_policy, approval_gate (edit), evaluate_policy, approval_gate (approve), dispatch_scene_renders, render_scene, assemble_film, finalize.
- `place` of a write: a table (`runs`, `audit_events`, `run_spans`), the vector table (`data_evidence_mock_64`), `checkpoints`, a folder (`runs/<run>/sources/`, `runs/<run>/clips/`, `runs/<run>/film/`), or a name in the queue (`advance:<run>`, `render:<job>:<attempt>`).
- Spans (`SpanView`): `id parent_id name started_at duration_ms status attributes`. `studio.scene_id`, `studio.outcome` and `error.type` are the attributes worth a word. `approval_gate` has one span that ends with `studio.outcome = waits_for_a_person`, and a second one after the decision. `treeOf(spans)` in `lib/trace.ts` gives `{span, children}[]`.
- `useRunContext()` gives `view` (`view.run`); `useAudit` in `api/queries.ts` is the pattern for reading again while a run goes on; `duration(ms)`, `title(name)`, `count(n, "row")`, `money(usd)` in `lib/words.ts`; `Problem` shows an error with `onRetry`; the class `unseen` hides words from the eye only.
- Tests are in `frontend/tests`: `open(path)` and `expectNoAccessFault()` in `studio.tsx`; `fakeStudio(answers)`, `makeView(status)`, `RUN` in `fake-studio.ts`. jsdom has no layout: nothing about size or colour can be tested. Run one file with `npm test --workspace frontend -- tests/steps.test.ts`; `npm run typecheck --workspace frontend` and `npm run lint --workspace frontend` too. React's `style` takes a custom property only with `as CSSProperties`.

## Done

**Piece 1** (#250): `GET /api/runs/{run_id}/steps` answers with `RunSteps`, 404 for a run that isn't there. `src/studio/steps.py` has `build_run_steps`, `store_names` and the models; `WorkflowRunner.bookmarks(run_id)`, `RunStore.list_scripts(run_id)` and `vector_table(profile)` feed it. `contracts/openapi.json` and `frontend/src/api/schema.ts` have the types, `RunSteps`, `RunStep`, `ObjectChange`, `StoreWrite`, `StoreNames` and `Bookmark`. `tests/api/test_access.py` compares routes instead of counting them (#248), so a new route needs no change there.

**Piece 2** (#256): the tab at `/runs/:id/behind`, `useSteps(run)`, and:

- `frontend/src/lib/steps.ts`: `wordsOf(step, earlier)`, `tracksOf(run)`, `cellsAt(track, at, steps)`. `frontend/src/parts/tracks.tsx`: `Tracks({ run, at, onPick })`.
- `frontend/src/pages/behind.tsx`: `BehindPage`, and in it `Steps({ run })`, which holds the chosen number `at` (from 1, the place in `run.steps`) and shows `Tracks` and then `<section className="step-sheet" aria-live="polite" aria-labelledby="step">` with the `h2` "6. Mara edits" (`id="step"`), what it does, and `<code>` with where its code is. Piece 3 has taken this section into `parts/step-sheet.tsx`.
- `frontend/src/styles.css`: the block "Behind the scenes", with `.step-sheet`, just before the last `@media (width < 30rem)`. `frontend/tests/behind.test.tsx` fails when that block has a colour that is no variable, a `box-shadow` or a `font-family`.
- `frontend/tests/fake-studio.ts`: `makeSteps(more?)`, six steps with everything that the sheet shows, `makeStep(number, node, more?)`, `makeChange(model, key, table, after, before?, is_new?)`, `makeSpan(id, name, second, ms, more?)`. In step 6 Mara edits: `FilmRun` from `awaiting_approval` to `drafting`, a new `ScriptReview 1`, and `FilmScript 2`, whose `scenes[1].prompt` differs; two spans of `approval_gate` with a wait of ten seconds between them.

**Piece 3** (#261): `StepSheet({ run, at })` in `frontend/src/parts/step-sheet.tsx`, under the timeline, and `stateAt`, `nameOf` and `changedFields` in `frontend/src/lib/state.ts`. Nothing is left to build.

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

Files: `frontend/src/` `api/queries.ts`, `lib/steps.ts`, `parts/tracks.tsx`, `pages/behind.tsx`, `pages/run.tsx`, `app.tsx`, `styles.css`; `frontend/tests/` `fake-studio.ts`, `steps.test.ts`, `behind.test.tsx`.

- `useSteps(run)` in `queries.ts`, key `["steps", run.id, run.updated_at]`, read again as `useAudit` is.
- `lib/steps.ts`, pure:
  - `wordsOf(step, earlier): {title, does, code, file}` for every node. The gate goes by the review ("Mara edits", "Mara approves", "Mara asks for changes", "Mara says no"), "A person decides" while it waits, "Nobody is asked" when the workflow approves by itself. `api` goes by its last known event ("Mara asks for a film"). "Check again", "Write it again", "Render again" the second time. A step with `run_failed` says that the run ended with it. A node nobody knows keeps its own name.
  - `tracksOf(run): {name, place, ends, segments: {from, to, label}[]}[]`, `from` and `to` being step numbers. `ends`: the next segment takes the place of the one before; otherwise they add up.
  - `cellsAt(track, at, steps): {span, label, look}[]`, `look` being `"now"` (begins in step `at`), `"kept"`, `"over"` (ended before `at`, and `ends`), `"ahead"` (begins later) or `"none"` (an empty stretch). The spans add up to `steps`, and a cell always ends at `at`: what is known stops there, and the rest of it is `none`.
- Rows: objects in the order of their first change, named by model, `place` being `"<database>, <table>"`: `FilmRun` by status, `FilmScript` by version, jobs by how many are in which status ("2 succeeded, 1 pending"), results by number and cost; then Audit events and Spans (`+2`, they add up), Vectors, Checkpoints (`next: evaluate policy`), Files (they add up), Queue. A row without segments is left out.
- `parts/tracks.tsx`: `<Tracks run at onPick>`, a `<table>` with a caption; each step is a column heading with a button (number, title), `aria-current="step"`, and its time. Back and Next beside it, disabled at the ends. Choosing a step scrolls the strip sideways to it, never the page. The look is never told by colour alone: a legend, and hidden words for "written in this step", "over by now" and "not there yet".
- `pages/behind.tsx`: the chosen step is `?step=6` in the address (`replace`), so a teacher can send it; without it, or with a wrong number, the newest, which follows a run that goes on. Under the table an `aria-live` sheet has the step's title, what it does and where its code is.
- `pages/run.tsx`: the tab; the strip of scenes isn't shown there, because two strips confuse.
- Tests: `steps.test.ts` (words, rows, cells) and `behind.test.tsx` (the tab, picking, Back and Next, the address, a wrong number, an error, a run that goes on, no access fault). `makeSteps()` in `fake-studio.ts`: six steps, from `api` to an `approval_gate` where Mara edits, with objects, spans, bookmarks and writes of every store.

## Piece 3: The step's sheet

Under the timeline, all there is to know about the chosen step, and how to see it with one's own eyes.

Files: `frontend/src/` `lib/state.ts`, `parts/step-sheet.tsx`, `pages/behind.tsx`, `styles.css`; `frontend/tests/` `state.test.ts`, `sheet.test.tsx`. Two phases: first `state.ts` with its tests, then all the rest.

- `lib/state.ts`, pure: `stateAt(steps, at): {model, key, table, body, since}[]`, the newest of each object up to step `at`, `since` being the number of the step that wrote it; `nameOf({model, key})` gives `RenderJob s01`, or `FilmRun` when the key is null; `changedFields(before, after, path?)` gives `{path, before, after}[]`, going into objects and lists (`scenes[1].prompt`), a whole value where one side is missing or null.
- `parts/step-sheet.tsx`: `<StepSheet run at>` takes the place of piece 2's section and keeps its title, words and `aria-live`. Four parts, each a `section` with an `h3`:
  - **The state after this step**: a card (`article`, `h4`) for each changed object, its name on the left of the head and "runs, changed" or "scripts, new" on the right; every field as JSON, one longer than 100 characters folded ("3 items", "7 fields"); a changed one marked, with `<del>` and `<ins>` when there is a `before`, and for a list or an object only the leaves that changed. `FilmRun` always comes first. Then "There from before, and unchanged": a `<details>` for each other object ("since step 3"), with all its fields as they were just then. "This step has changed no object." when there is none.
  - **What the trace saw**: an ordered list of the step's spans as a tree (`treeOf`), each with a bar placed in the step's time, its scene, its outcome and its duration; a failed one says so. Between the span that waits and the next one stands "Mara decides" with a `--tape` bar: "no span, for nothing runs, 10.0 s". Without spans: "No span. The trace begins with the workflow's first step."
  - **Where it went**: a table of `writes`: the store's name from `run.stores`, the place, and "3 new rows", "1 row changed", "7 new pieces", "3 new files", "1 new name" (queue), or "new files" without a count; the checkpoint adds "next: evaluate_policy". "Nothing was written." when there is none.
  - **Look for yourself**, only when `stores.database` is `Postgres`: `docker compose exec postgres psql -U studio -c "select body from render_jobs where run_id = '…'"` for the first changed object's table (`runs` is asked by `id`, and is the table when nothing changed), and a button "Copy" that becomes "Copied". The button is there only when `"clipboard" in navigator`: a page that came without HTTPS has no clipboard.
- Under the sheet, in `behind.tsx`, a note says what surprises: the checkpoint holds only the run's id, and the trace's id is the run's.
- Tests: `state.test.ts` and `sheet.test.tsx` (a new object, a changed one, a leaf in a script, unchanged ones opened, spans and the wait, a failed span, no span, the writes, the command and its absence, no access fault). None reads a size or a colour.
