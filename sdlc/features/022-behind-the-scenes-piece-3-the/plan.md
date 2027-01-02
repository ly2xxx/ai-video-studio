<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/behind-the-scenes.md#rules-for-every-piece,docs/behind-the-scenes.md#facts-the-plan-must-not-guess,docs/behind-the-scenes.md#done,docs/behind-the-scenes.md#piece-3@4313890 -->
## Approach
Add a pure `lib/state.ts` for state-at-step, names and nested diffs, then replace Behind page's inline step section with a `StepSheet` component that renders state, trace, writes and the Postgres inspect/copy section, plus the note under the sheet. Extend the existing `styles.css` block only with the approved variables, and prove it all with offline Vitest tests while leaving existing tests unchanged.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| The chosen step's sheet replaces the inline section, keeps its title, words and `aria-live`, and shows the state after the step: changed objects first, changed fields marked in nested objects and lists, and unchanged objects available with their values as of that step; at 390 px only the timeline scrolls sideways and its first column stays. | 1–3, 5–11, 26 | 1, 2 |
| The sheet shows the step's spans as a tree with their place in the step's time, scene, outcome and duration, including a person's wait, failed spans, and the message used when there is no span. | 12–14 | 2 |
| The sheet shows where the step wrote, using the store names, places and counts, the checkpoint's next step, and the message used when nothing was written. | 15–18 | 2 |
| On Postgres the sheet offers the inspect command for the first changed object's table, or `runs` by `id` when nothing changed, and a Clipboard Copy control that becomes Copied only when the browser has a clipboard; the note under the sheet explains that the checkpoint holds only the run's id and the trace's id is the run's. | 19–24 | 2 |
| The new pure state and sheet tests pass offline and cover new, changed and unchanged objects, nested leaves, spans and waits, failed and missing spans, writes, command presence and absence, and no access fault; the style test, typecheck and lint stay clean. | 3, 6–25, 27 | 1, 2 |
| The existing tests still pass. | 27 | 1, 2 (final full suite) |

## Phase 1: Pure state helpers

<!-- phase: 1 -->
<!-- targets: frontend/src/lib/state.ts, frontend/tests/state.test.ts -->
<!-- frozen: frontend/src/api/schema.ts, frontend/tests/fake-studio.ts, frontend/tests/behind.test.tsx, frontend/tests/steps.test.ts, frontend/tests/studio.tsx -->

**Goal:** `stateAt`, `nameOf` and `changedFields` are pure and covered offline.

**Changes:**
- `frontend/src/lib/state.ts`: create the module with:
  ```ts
  import type { ObjectChange, RunStep } from "../api/schema";

  export function stateAt(
    steps: readonly RunStep[],
    at: number,
  ): {
    model: ObjectChange["model"];
    key: ObjectChange["key"];
    table: ObjectChange["table"];
    body: ObjectChange["after"];
    since: number;
  }[];

  export function nameOf({ model, key }: Pick<ObjectChange, "model" | "key">): string;

  export function changedFields(
    before: unknown,
    after: unknown,
    path?: string,
  ): { path: string; before: unknown; after: unknown }[];
  ```
  Implement `stateAt` by iterating steps sorted by `number`, skipping `step.number > at`, and storing a `Map` keyed by `` `${change.model}\u0000${change.key ?? ""}` ``. Each stored entry is `{ model: change.model, key: change.key, table: change.table, body: change.after, since: step.number }`. Return `[...map.values()]`.
  Implement `nameOf` as `key == null ? model : `${model} ${key}``.
  Implement `changedFields` recursively with internal helpers `isRecord(value)` (`typeof value === "object" && value !== null && !Array.isArray(value)`), `joinPath(path, key)` (`path ? `${path}.${key}` : key`), and `indexPath(path, index)` (`${path}[${index}]`). Return no entry when `Object.is(before, after)`. Return `{ path, before, after }` at the current path when either side is `null` or `undefined`, when types differ, or when an array index or object key is missing on one side. Walk arrays in index order, and walk object keys from `Array.from(new Set([...Object.keys(before), ...Object.keys(after)])).sort()`. Do not throw for `null`, `undefined`, arrays or nested objects.
- `frontend/tests/state.test.ts`: import `describe`, `expect`, `it` from `vitest`; import `makeChange`, `makeStep` from `./fake-studio`; import `changedFields`, `nameOf`, `stateAt` from `../src/lib/state`.

**Definition of done:**
- [ ] `frontend/tests/state.test.ts`, test `stateAt keeps the newest object up to the step`: build steps with `makeStep(1, "api", { objects: [makeChange("FilmRun", null, "runs", { status: "queued" }, { status: "waiting" }, false), makeChange("RenderJob", "s01", "render_jobs", { status: "queued" }, null, true)] })` and `makeStep(2, "approval_gate", { objects: [makeChange("FilmRun", null, "runs", { status: "drafting" }, { status: "queued" }, false)] })`. Assert `stateAt(steps, 1)` has the `FilmRun` body `{ status: "queued" }` with `since: 1` and `RenderJob s01` with `since: 1`; assert `stateAt(steps, 2)` has `FilmRun` body `{ status: "drafting" }` with `since: 2` and keeps `RenderJob s01` with `since: 1`. This proves spec behaviours 3 and the unchanged-object retention used by 10.
- [ ] `frontend/tests/state.test.ts`, test `nameOf names FilmRun and keyed objects`: assert `nameOf({ model: "FilmRun", key: null }) === "FilmRun"` and `nameOf({ model: "RenderJob", key: "s01" }) === "RenderJob s01"`. This proves spec behaviour 4.
- [ ] `frontend/tests/state.test.ts`, test `changedFields finds nested leaves and whole missing values`: assert `changedFields({ scenes: [{ prompt: "a", duration: 1 }, { prompt: "old" }] }, { scenes: [{ prompt: "a", duration: 1 }, { prompt: "new" }] })` equals `[{ path: "scenes[1].prompt", before: "old", after: "new" }]`; assert `changedFields({ a: 1 }, { a: 1, b: { x: 2 } })` equals `[{ path: "b", before: undefined, after: { x: 2 } }]`; assert `changedFields({ a: { x: 1 } }, { a: null })` equals `[{ path: "a", before: { x: 1 }, after: null }]`. This proves spec behaviours 7 and 9.
- [ ] No teardown is needed for these pure tests.

**Verify:**
```bash
npm exec --workspace frontend -- vitest run tests/state.test.ts && npm run typecheck --workspace frontend && npm run lint --workspace frontend
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: The step sheet

<!-- phase: 2 -->
<!-- targets: frontend/src/parts/step-sheet.tsx, frontend/src/pages/behind.tsx, frontend/src/styles.css, frontend/tests/sheet.test.tsx -->
<!-- frozen: frontend/src/api/schema.ts, frontend/src/lib/state.ts, frontend/src/lib/steps.ts, frontend/src/lib/trace.ts, frontend/src/lib/words.ts, frontend/tests/behind.test.tsx, frontend/tests/steps.test.ts, frontend/tests/fake-studio.ts, frontend/tests/studio.tsx -->

**Goal:** The chosen step renders a complete sheet under the timeline and replaces the old inline section, with offline tests and the style test still clean.

**Changes:**
- `frontend/src/parts/step-sheet.tsx`: create `StepSheet` with:
  ```tsx
  import { useState } from "react";
  import type { ObjectChange, RunStep, RunSteps, StoreWrite } from "../api/schema";
  import { changedFields, nameOf, stateAt } from "../lib/state";
  import { wordsOf } from "../lib/steps";
  import { treeOf } from "../lib/trace";
  import { duration, title } from "../lib/words";

  export function StepSheet({ run, at }: { readonly run: RunSteps; readonly at: number });
  ```
  Find the chosen step with `const index = run.steps.findIndex((step) => step.number === at);` and return `null` when `index < 0`. Use `const step = run.steps[index];` and `const words = wordsOf(step, run.steps.slice(0, index));`. Render exactly:
  ```tsx
  <section className="step-sheet" aria-live="polite" aria-labelledby="step">
    <h2 id="step">{step.number}. {words.title}</h2>
    <p>{words.does}</p>
    <p><code>{words.code}</code> {words.file}</p>
    <StateSection run={run} at={at} step={step} />
    <TraceSection step={step} />
    <WritesSection run={run} step={step} />
    <LookForYourself run={run} step={step} />
  </section>
  ```
  `StateSection({ run, at, step })` calls `stateAt(run.steps, at)`. Changed cards come from `step.objects` sorted with every `model === "FilmRun"` first, then the rest in original order. If `step.objects.length === 0`, render `<p>This step has changed no object.</p>`. Otherwise each changed object renders `<article className="state-card">` with `<header><h4>{nameOf(change)}</h4><span>{change.table}, {change.is_new ? "new" : "changed"}</span></header>` and fields below. Unchanged entries are state entries whose `(model, key)` is not among `step.objects`; under `<h4>There from before, and unchanged</h4>`, render `<details><summary>since step {entry.since}</summary><article className="state-card"><header><h4>{nameOf(entry)}</h4></header>...fields...</article></details>`. If there are no unchanged entries, render no details block.
  `Fields` renders each value as JSON text via `JSON.stringify(value) ?? "undefined"`. For arrays whose JSON length is greater than 100 characters, render `${value.length} items`; for plain objects whose JSON length is greater than 100 characters, render `${Object.keys(value).length} fields`. For new objects (`change.is_new === true` or `change.before == null`) render each top-level field as JSON/folded with no `<del>`/`<ins>`. For changed objects with a `before`, call `changedFields(change.before, change.after)` and mark only exact changed leaves: render `<del>{json(before)}</del>` when `before !== undefined && before !== null`, then `<ins>{json(after)}</ins>` when `after !== undefined && after !== null`. For a changed list or object with descendant changes, render the changed leaves under that field rather than all unchanged siblings; this keeps only leaves marked. Use the literal text `There from before, and unchanged`, `This step has changed no object.`, and `since step N`.
  `TraceSection({ step })` renders `<section><h3>What the trace saw</h3>...</section>`. When `step.spans.length === 0`, render `<p>No span. The trace begins with the workflow's first step.</p>`. Otherwise call `treeOf(step.spans)` and render nested `<ol className="span-tree">`. Each span row shows `title(span.name)`, `String(span.attributes["studio.scene_id"])` when present, `String(span.attributes["studio.outcome"])` when present, and `duration(span.duration_ms)`. A span is treated as failed when `span.attributes["error.type"]` is non-empty; render `<span className="span-failed">failed: {String(span.attributes["error.type"])}</span>`. Place each span bar with inline `style={{ left: `${left}%`, width: `${width}%` }}` computed from `Date.parse(span.started_at)`, `Date.parse(step.began_at)`, `Date.parse(step.ended_at)` and `span.duration_ms`, clamped between `0` and `100`. After the first top-level span whose `studio.outcome === "waits_for_a_person"`, when a later top-level span exists, render a wait row containing `Mara decides`, a `<span className="wait-bar" />`, and `no span, for nothing runs, {duration(waitMs)}` where `waitMs = Math.max(0, Date.parse(next.started_at) - (Date.parse(wait.started_at) + wait.duration_ms))` with `0` for invalid dates.
  `WritesSection({ run, step })` renders `<section><h3>Where it went</h3>...</section>`. When `step.writes.length === 0`, render `<p>Nothing was written.</p>`. Otherwise render a `<table>` with headers `Store`, `Place`, `Write`. For each `StoreWrite`, store name is `(run.stores as Record<string, string>)[write.store] ?? write.store`; place is `<code>{write.place}</code>`. Write label:
  - noun is `"row"` for `database`, `"piece"` for `vectors`, `"file"` for `files`, `"name"` for `queue`, otherwise `"row"`;
  - `count == null` and `what === "new"` gives `new ${noun}s`;
  - `count == null` and `what === "changed"` gives `${noun}s changed`;
  - `what === "new"` gives `${count} new ${count === 1 ? noun : `${noun}s`}`;
  - `what === "changed"` gives `${count} ${count === 1 ? noun : `${noun}s`} changed`.
  For a row with `write.store === "checkpoints"` and `step.bookmark?.next != null`, append ` next: {step.bookmark.next}`; when `next` is null, append nothing.
  `LookForYourself({ run, step })` returns `null` unless `run.stores.database === "Postgres"`. Otherwise render `<section className="look-for-yourself"><h3>Look for yourself</h3><code>{command}</code><CopyButton text={command} /></section>`. `command` uses the first `step.objects[0]`: when absent or `table === "runs"`, use `docker compose exec postgres psql -U studio -c "select body from runs where id = '${run.run_id}'"`; otherwise use `docker compose exec postgres psql -U studio -c "select body from ${first.table} where run_id = '${run.run_id}'"`. `CopyButton({ text })` returns `null` when `!("clipboard" in navigator)`. Otherwise render `<button type="button">` whose text is `Copied` after a successful click and `Copy` before it; on click call `void navigator.clipboard.writeText(text).then(() => setCopied(true)).catch(() => {})`.
- `frontend/src/pages/behind.tsx`: import `StepSheet` from `../parts/step-sheet`. Remove the old inline `<section className="step-sheet" aria-live="polite" aria-labelledby="step">` block from `Steps`. Make `Steps` render, in order: `<Tracks run={run} at={chosen} onPick={setAt} />`, `<StepSheet run={run} at={chosen} />`, then `<p className="step-note">The checkpoint holds only the run's id. The trace's id is the run's.</p>`. If `run.steps.length === 0`, render `<p>No step has begun yet.</p>` and no `Tracks` or `StepSheet`. Clamp `chosen` to `Math.min(Math.max(at, 1), run.steps.length)`. Keep `BehindPage` unchanged otherwise.
- `frontend/src/styles.css`: extend the existing `Behind the scenes` block and `.step-sheet` with rules using only `var(--ink)`, `var(--tape)`, `var(--petrol)`, `var(--line)`, `var(--pencil)` and `var(--stop)`. Add `.step-sheet { display: grid; gap: 1rem; min-width: 0; }`, `.step-sheet section { min-width: 0; }`, `.step-sheet .state-card { border: 1px solid var(--line); padding: 0.75rem; }`, `.step-sheet .state-card > header { display: flex; justify-content: space-between; gap: 0.5rem; }`, `.step-sheet del { color: var(--stop); }`, `.step-sheet ins { color: var(--petrol); text-decoration: none; }`, `.step-sheet .span-bar { background: var(--petrol); }`, `.step-sheet .wait-bar { background: var(--tape); }`, `.step-sheet .span-failed { color: var(--stop); }`, `.step-sheet .look-for-yourself { border-top: 1px dashed var(--pencil); padding-top: 0.75rem; }`, `.step-sheet .span-tree .span-tree { padding-left: 1rem; border-left: 1px dashed var(--pencil); }`, `.step-sheet table { width: 100%; border-collapse: collapse; table-layout: fixed; }`, `.step-sheet th, .step-sheet td { text-align: left; vertical-align: top; padding: 0.25rem 0; border-bottom: 1px solid var(--line); }`, `.step-sheet code { white-space: pre-wrap; overflow-wrap: anywhere; }`, and `.step-note { color: var(--pencil); }`. Use `border-radius: 999px` and `height: 0.5rem` on bars. Add no raw colour, no `box-shadow`, no `font-family`. Do not change `.tracks-strip` horizontal scrolling or its first column.
- `frontend/tests/sheet.test.tsx`: import `cleanup`, `fireEvent`, `render`, `screen`, `within` from `@testing-library/react`; import `afterEach`, `describe`, `expect`, `it`, `vi` from `vitest`; import `StepSheet` from `../src/parts/step-sheet`; import `expectNoAccessFault`, `open` from `./studio`; import `RUN`, `fakeStudio`, `makeChange`, `makeSpan`, `makeStep`, `makeSteps` from `./fake-studio`. Run `afterEach(() => { cleanup(); Reflect.deleteProperty(navigator, "clipboard"); });`.

**Definition of done:**
- [ ] `frontend/tests/sheet.test.tsx`, test `keeps the title and shows changed objects first, nested leaves marked`: render `<StepSheet run={makeSteps()} at={6} />`. Assert `screen.getByRole("heading", { level: 2 })` has text matching `/6\. Mara edits/`; assert the sheet region has `aria-live="polite"`; assert the `FilmRun` heading is before the `FilmScript 2` heading using `filmRun.compareDocumentPosition(script) & Node.DOCUMENT_POSITION_FOLLOWING`; assert the `FilmScript 2` card contains at least one `<del>` and one `<ins>`; assert `ScriptReview 1` is present and its card tag text ends with `new`. This proves spec behaviours 1, 5, 6, 7 and 8.
- [ ] `frontend/tests/sheet.test.tsx`, test `folds long fields and shows unchanged objects`: build step 1 with `makeStep(1, "api", { objects: [makeChange("RenderJob", "s01", "render_jobs", { status: "queued", notes: Array.from({ length: 3 }, () => "x".repeat(40)) }, null, true)] })` and step 2 with `makeStep(2, "approval_gate", { objects: [makeChange("FilmRun", null, "runs", { status: "drafting" }, { status: "queued" }, false)] })`; render at `2`; assert `There from before, and unchanged`, `since step 1`, `"queued"` inside that details, and `3 items` for the long list. Build a second run whose chosen step has `objects: []`; assert `This step has changed no object.` This proves spec behaviours 8, 10 and 11.
- [ ] `frontend/tests/sheet.test.tsx`, test `shows span tree, wait, failed span and missing span`: build `makeStep(1, "approval_gate", { spans: [makeSpan("a", "approval_gate", 0, 2000, { attributes: { "studio.scene_id": "s01", "studio.outcome": "waits_for_a_person" } }), makeSpan("b", "approval_gate", 12, 1000, { attributes: { "studio.scene_id": "s01", "studio.outcome": "review_approve", "error.type": "ProviderError" } })] })`; render and assert `Mara decides`, `no span, for nothing runs, 10.0 s`, `waits_for_a_person`, `review_approve`, and text matching `/failed/i`. Render a step with `spans: []` and assert `No span. The trace begins with the workflow's first step.`. This proves spec behaviours 12–14.
- [ ] `frontend/tests/sheet.test.tsx`, test `shows writes and checkpoint next`: build writes `[{ store: "database", place: "runs", count: 3, what: "new" }, { store: "database", place: "runs", count: 1, what: "changed" }, { store: "vectors", place: "data_evidence_mock_64", count: 7, what: "new" }, { store: "files", place: "runs/r/sources/", count: 3, what: "new" }, { store: "queue", place: "advance:r", count: 1, what: "new" }, { store: "files", place: "runs/r/film/", count: null, what: "new" }, { store: "checkpoints", place: "checkpoints", count: 1, what: "new" }]` and `bookmark: { at: "2027-01-02T00:00:00Z", next: "evaluate_policy" }`; assert `Postgres`, `Postgres, pgvector`, `3 new rows`, `1 row changed`, `7 new pieces`, `3 new files`, `1 new name`, `new files`, and `next: evaluate_policy`. Render the same step with `bookmark.next: null` and assert no text matching `/next:/`. Render `writes: []` and assert `Nothing was written.`. This proves spec behaviours 15–18.
- [ ] `frontend/tests/sheet.test.tsx`, test `shows and copies the Postgres command, and omits it elsewhere`: build a `Postgres` run with one changed `RenderJob` in table `render_jobs`, render, and assert the code text equals `docker compose exec postgres psql -U studio -c "select body from render_jobs where run_id = '${RUN}'"`. Build a step with `objects: []` and assert the command asks `runs` by `id = '${RUN}'`. Build a `SQLite` run and assert no `Look for yourself` heading and no `Copy` button. Define `const writeText = vi.fn().mockResolvedValue(undefined); Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });` render Postgres, `fireEvent.click(screen.getByRole("button", { name: "Copy" }))`, await `screen.findByRole("button", { name: "Copied" })`, and assert `writeText` was called with the command. Teardown is the `afterEach` deleting `navigator.clipboard`. This proves spec behaviours 19–23.
- [ ] `frontend/tests/sheet.test.tsx`, test `Behind page shows the note and has no access fault`: call `fakeStudio` using the same answer setup as `frontend/tests/behind.test.tsx` but with `makeSteps()` for the steps answer, then `await open(`/runs/${RUN}/behind`)`; assert `The checkpoint holds only the run's id. The trace's id is the run's.` and `await expectNoAccessFault()`. This proves spec behaviours 24–25.
- [ ] `frontend/tests/sheet.test.tsx`, test `shows no step message without a sheet`: call `fakeStudio` as above with `makeSteps({ steps: [] })`, `await open(`/runs/${RUN}/behind`)`, assert `No step has begun yet.`, and assert `document.querySelector(".step-sheet") === null`. This proves spec behaviour 2.
- [ ] `frontend/tests/behind.test.tsx` style test still passes: the extended CSS block uses the existing variables `--ink`, `--tape`, `--petrol`, `--line`, `--pencil`, `--stop`, contains no raw colour, no `box-shadow`, and no `font-family`. `npm run typecheck --workspace frontend` and `npm run lint --workspace frontend` pass. This proves spec behaviours 26–27.

**Verify:**
```bash
npm exec --workspace frontend -- vitest run tests/sheet.test.tsx tests/behind.test.tsx && npm run typecheck --workspace frontend && npm run lint --workspace frontend
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- `changedFields` path joining and missing/null handling are easy to get subtly wrong; Phase 1 tests cover `scenes[1].prompt`, missing keys, null values, and unchanged retention.
- The sheet could render a changed nested list in full and violate the 100-character folding rule; Phase 2 tests cover a long unchanged list and changed nested leaves.
- The wait row depends on span timestamps and `studio.outcome === "waits_for_a_person"`; Phase 2 tests use a documented waiting span and assert the exact `10.0 s` text.
- The Postgres command table choice depends on the first changed object; Phase 2 tests cover a non-`runs` table, the `runs` fallback by `id`, and non-Postgres absence.
- Clipboard support is environment-sensitive; Phase 2 tests explicitly define and delete `navigator.clipboard`, and assert both button presence and absence.
- The CSS block could accidentally introduce a raw colour, shadow or font declaration; Phase 2 runs the existing `behind.test.tsx` style test.
- The page test depends on the existing `fakeStudio` fixture shape; it reuses the frozen `frontend/tests/behind.test.tsx` setup and does not modify it.

## Open questions
None.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/022-behind-the-scenes-piece-3-the/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/022-behind-the-scenes-piece-3-the`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

