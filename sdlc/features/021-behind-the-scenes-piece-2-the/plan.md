<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/behind-the-scenes.md#rules-for-every-piece,docs/behind-the-scenes.md#facts-the-plan-must-not-guess,docs/behind-the-scenes.md#done,docs/behind-the-scenes.md#piece-2@c4815a9 -->
## Approach
Implement the timeline in three small slices: first the pure `lib/steps.ts` model and its fixture, then the presentational `Tracks` table with styles, then the `/runs/:id/behind` page, route, tab, and query wiring. Nothing new is stored; the page reads the existing `RunSteps` resource and only changes the URL query string.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| The "Behind the scenes" tab at `/runs/:id/behind` shows the steps as clips, a row for each kind of object and store, and the red playhead after the chosen step; the scene strip is not shown there. | 1, 2, 3, 12, 14, 15 | 2, 3 |
| Rows follow the approved order and labels: objects by first change, `FilmRun` by status, `FilmScript` by version, jobs by how many are in which status, results by number and cost; then Audit events and Spans (`+2`), Vectors, Checkpoints (`next: …`), Files, Queue; a row with no segments is left out; the timeline is plain-language and not colour-only: every known node has a title, what it does, and where its code is; the gate reflects the person's review and says "A person decides" while it waits; unknown nodes keep their own name; cells account for every step with the approved "now", "kept", "over", "ahead", and "none" meanings; a legend and hidden words say "written in this step", "over by now", and "not there yet". | 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20 | 1, 2 |
| Choosing a step updates `?step=<number>` with replace; an absent or invalid number selects the newest step and follows a run that goes on; Back and Next are disabled at the ends; the strip scrolls sideways, not the page; an `aria-live` sheet under the table shows the chosen step's title, description, and code location. | 2, 3, 21, 22, 23, 24, 25, 26, 27 | 2, 3 |
| The tab only reads existing run data, is available to whoever may read the run, and adds no table, column, migration, event, span, setting, or schema change; styles extend `frontend/src/styles.css` with the named variables and no new colour, shadow, or font, and the page works at 390 px with only the timeline scrolling and its first column staying. | 28, 29, 30, 31, 32 | 2, 3 |
| Tests cover the words, rows, cells, tab, picking, Back and Next, address, wrong number, error, continuing run, and no access fault, offline with the named fixtures; `ruff check`, `ruff format --check`, `mypy`, and `npm run lint` stay clean. | 33, 34 | 1, 2, 3 |
| The existing tests still pass. | 34 | 1, 2, 3 |

## Phase 1: Words, rows, and cells

<!-- phase: 1 -->
<!-- targets: frontend/src/lib/steps.ts, frontend/tests/fake-studio.ts, frontend/tests/steps.test.ts -->
<!-- frozen: frontend/src/api/schema.ts, frontend/src/lib/words.ts, frontend/tests/studio.tsx, frontend/tests/**/*.test.ts, frontend/tests/**/*.test.tsx -->

**Goal:** `wordsOf`, `tracksOf`, and `cellsAt` return the approved plain-language words, ordered rows, labels, and cell looks from `RunSteps`, proved by `steps.test.ts` using `makeSteps()`.

**Changes:**
- `frontend/src/lib/steps.ts` (new): add these exact exports and types.
  - `export interface StepWords { title: string; does: string; code: string; file: string }`
  - `export interface TrackSegment { from: number; to: number; label: string }`
  - `export interface Track { name: string; place: string; ends: boolean; segments: TrackSegment[] }`
  - `export type CellLook = "now" | "kept" | "over" | "ahead" | "none"`
  - `export interface Cell { span: number; label: string; look: CellLook }`
  - `export function wordsOf(step: RunStep, earlier: RunStep[]): StepWords`
  - `export function tracksOf(run: RunSteps): Track[]`
  - `export function cellsAt(track: Track, at: number, steps: RunStep[]): Cell[]`
  - Import `RunStep`, `RunSteps` from `../api/schema`; import `count`, `money`, `title` from `../lib/words`.
  - `wordsOf`: keep a `Record<string, { title: string; does: string; code: string; file: string }>` for every known node: `api`, `ingest_sources`, `retrieve_evidence`, `draft_or_revise_script`, `evaluate_policy`, `approval_gate`, `dispatch_scene_renders`, `render_scene`, `assemble_film`, `finalize`, `stop_without_render`, `compensate`.
  - `wordsOf` base words must include a title, what the node does, and the exact code symbol/file: `src/studio/graph/nodes.py` for graph nodes, `src/studio/graph/service.py` for `api`, `src/studio/worker/render_service.py` for `render_scene`, `src/studio/worker/compensation.py` for `compensate`.
  - `wordsOf` gate rules: if the last review event is `review_edit`, title is `` `${step.actor} edits` ``; `review_approve` is `` `${step.actor} approves` ``; `review_revise` is `` `${step.actor} asks for changes` ``; `review_reject` is `` `${step.actor} says no` ``. With no review event and `step.actor === "workflow"`, title is `"Nobody is asked"`; otherwise `"A person decides"`.
  - `wordsOf` `api` rule: use the last known event. `run_created` is `` `${step.actor} asks for a film` ``; `scene_resumed` is `` `${step.actor} resumes a scene` ``; `takeover_denied` is `` `${step.actor} is refused a takeover` ``; `run_cancelled` is `` `${step.actor} cancels the run` ``. Fall back to the base `api` words for an unknown event.
  - `wordsOf` repetition: if `earlier.some(s => s.node === step.node)`, `evaluate_policy` becomes `"Check again"`, `draft_or_revise_script` becomes `"Write it again"`, and `render_scene` becomes `"Render again"`.
  - `wordsOf` failure: if `step.events` includes `"run_failed"`, prefix the title with `"The run ended with: "` and keep the base title after it.
  - Unknown node: `title` is `step.node`, `does` is `"The studio has no plain-language description for this step."`, `code` is `step.node`, `file` is `""`.
  - `tracksOf`: collect all `step.objects` with their `step.number`. Group by `change.model`, sort groups by the smallest step number then model name. Object rows use `ends: true`, `name` = model, `place` = `` `${run.stores.database}, ${change.table}` ``. For each group, create a segment at each change step with `from = step.number` and `to = nextChangeStep - 1` or the last step number. Compute labels from all changes in that group up to and including that step:
    - `FilmRun`: `title(String(after.status ?? ""))`.
    - `FilmScript`: `version ${String(after.version ?? before.version ?? "")}`.
    - `RenderJob`: maintain `key -> status` from `change.after.status`; label is counts such as `2 succeeded, 1 pending`, statuses sorted by name, `_` replaced with space.
    - `RenderResult`: sum numeric `after.cost_usd`; label is `` `${count(numberOfResults, "result")}, ${money(totalCostUsd)}` ``.
    - Other models: `count(numberOfChanges, "row")`.
  - `tracksOf` store rows after object rows, in this exact order: Audit events, Spans, Vectors, Checkpoints, Files, Queue. Use `write.store` values `database`, `vectors`, `checkpoints`, `files`, `queue`. Database writes with `place === "audit_events"` make Audit events; `place === "run_spans"` make Spans. Skip database writes for other places. Store rows use `ends: false`, `place` = matching `run.stores` field, and one-step segments (`from = to = step.number`):
    - Audit events label: `write.count === null ? "Audit event" : count(write.count, "event")`.
    - Spans label: `write.count === null ? "span" : `+${write.count} ${write.count === 1 ? "span" : "spans"}` ``.
    - Vectors label: `write.count === null ? "vector" : count(write.count, "vector")`.
    - Checkpoints: one segment for each step with `step.bookmark?.next`; label `next: ${title(step.bookmark.next)}`; skip null `next`.
    - Files label: `write.count === null ? "file" : `+${write.count} ${write.count === 1 ? "file" : "files"}` ``.
    - Queue label: `write.count === null ? "task" : count(write.count, "task")`.
  - Omit every track whose `segments` is empty. Never print the word `null`.
  - `cellsAt`: return cells covering steps `1..steps.length`. For each step `t`, if a segment covers `t`, choose `look`: `t === at` is `"now"`; `segment.from > at` is `"ahead"`; `segment.to < at && track.ends` is `"over"`; otherwise `"kept"`. If no segment covers `t`, `look` is `"none"` and `label` is `""`. Merge consecutive steps with the same `label` and `look` into one cell with `span` = number of steps.
- `frontend/tests/fake-studio.ts`: add `export function makeSteps(): RunSteps`. It returns six steps in order from `api` to `approval_gate` where Mara edits, with `run_id = RUN`, `stores` containing `database: "Postgres"`, `vectors: "Postgres, pgvector"`, `checkpoints: "Postgres"`, `files: "runs/<run>/"`, `queue: "memory"`, `traces: "memory"`. Include object changes for `FilmRun`, `FilmScript`, `RenderJob`, and `RenderResult`; spans on each step; bookmarks whose last `next` is `"evaluate policy"`; and `StoreWrite` entries for `database/audit_events`, `database/run_spans`, `vectors`, `checkpoints`, `files`, and `queue`. Include one `StoreWrite` with `count: null` and one `Bookmark` with `next: null` to prove omission.
- `frontend/tests/steps.test.ts` (new): import `makeSteps` and test the pure functions.

**Definition of done:**
- [ ] `frontend/tests/steps.test.ts`, test `"wordsOf gives a title, description and code location for every known node"`: loop over all known node names from `makeSteps()` plus one step per known node; assert `words.title` is non-empty, `words.does` is non-empty, and `words.code`/`words.file` contain the approved symbol/file.
- [ ] `frontend/tests/steps.test.ts`, test `"wordsOf follows the review words and actor"`: copy `makeSteps().steps[5]` with `events: ["review_edit"]` and `actor: "Mara"`; assert title `"Mara edits"`; repeat for `review_approve` -> `"Mara approves"`, `review_revise` -> `"Mara asks for changes"`, `review_reject` -> `"Mara says no"`.
- [ ] `frontend/tests/steps.test.ts`, test `"wordsOf handles waiting, workflow approval, api, repeats, failures and unknown nodes"`: gate with no review event and `actor: "Mara"` gives `"A person decides"`; gate with `actor: "workflow"` gives `"Nobody is asked"`; api step with `events: ["run_created"]` and `actor: "Mara"` gives `"Mara asks for a film"`; earlier matching `evaluate_policy` gives `"Check again"`, `draft_or_revise_script` gives `"Write it again"`, `render_scene` gives `"Render again"`; `events: ["run_failed"]` title contains `"The run ended with:"`; unknown node title equals the node name.
- [ ] `frontend/tests/steps.test.ts`, test `"tracksOf orders object rows by first change and labels them"`: assert object tracks appear before store tracks; assert `FilmRun`, `FilmScript`, `RenderJob`, `RenderResult` order by first change; assert `place` starts with `"Postgres, "`; assert `FilmRun` label is a status, `FilmScript` contains `"version "`, jobs contain status counts, results contain `"result"` and `"$"`.
- [ ] `frontend/tests/steps.test.ts`, test `"tracksOf adds store rows in the approved order and omits empty ones"`: assert names in order `["Audit events", "Spans", "Vectors", "Checkpoints", "Files", "Queue"]`; assert Spans label contains `"+2"`; `Checkpoints` label contains `"next: "`; remove all queue writes and assert no `Queue` track.
- [ ] `frontend/tests/steps.test.ts`, test `"tracksOf omits a null count word"`: assert no label matches `/null/i` and the null-count row still has a non-empty label.
- [ ] `frontend/tests/steps.test.ts`, test `"cellsAt marks now, kept, over and ahead and fills none"`: call `cellsAt` with hand-built tracks and `makeSteps().steps`; assert a segment starting at `at` has a `"now"` cell, a segment spanning `at` has a `"kept"` cell, an ended segment before `at` on an `ends: true` track has `"over"`, a segment starting after `at` has `"ahead"`, and a gap has `"none"`.
- [ ] `frontend/tests/steps.test.ts`, test `"cellsAt spans cover every step"`: sum `cell.span` for every track and assert it equals `steps.length`.

**Verify:**
```bash
npm exec --workspace frontend -- vitest run tests/steps.test.ts && npm run typecheck --workspace frontend && npm run lint --workspace frontend
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: The timeline table and its styles

<!-- phase: 2 -->
<!-- targets: frontend/src/parts/tracks.tsx, frontend/src/styles.css, frontend/tests/behind.test.tsx -->
<!-- frozen: frontend/src/lib/steps.ts, frontend/src/lib/words.ts, frontend/src/api/schema.ts, frontend/tests/fake-studio.ts, frontend/tests/steps.test.ts, frontend/tests/studio.tsx -->

**Goal:** `Tracks` renders the step clip headings, rows, playhead, controls, legend, and hidden words, and `styles.css` proves the timeline is the only sideways scroller at 390 px.

**Changes:**
- `frontend/src/parts/tracks.tsx` (new): export `export function Tracks({ run, at, onPick }: { run: RunSteps; at: number; onPick: (step: number) => void })`.
  - Import `useEffect`, `useRef` from `react`; import `RunSteps` from `../api/schema`; import `cellsAt`, `tracksOf`, `wordsOf` from `../lib/steps`; import `duration` from `../lib/words`.
  - Render a `div.tracks-strip` with `data-testid="timeline-strip"` and `ref`. Inside render `table.tracks` with `caption.unseen` text `"The steps as clips, and what each step touched."`.
  - Header row: first `th.track-name` with `scope="col"` and text `"What changed"`; then one `th` per `run.steps` step in order. Each header has `button type="button"` with the step number, `wordsOf(step, run.steps.slice(0, index)).title`, and `duration(new Date(step.ended_at).getTime() - new Date(step.began_at).getTime())`. The chosen step button has `aria-current={step.number === at ? "step" : undefined}` and `ref` when chosen. After the chosen button render `<span className="playhead" data-testid="playhead" aria-hidden="true" />`.
  - Body: one `tr` per `tracksOf(run)`. First cell is `th.track-name` with `scope="row"`, `track.name`, and `track.place`. Then `cellsAt(track, at, run.steps)` mapped to `td` with `colSpan={cell.span}`, `data-look={cell.look}`, and class `cell cell-${cell.look}`. Cell text is `cell.label`. For `cell.look === "now"` append hidden `<span className="unseen">written in this step</span>`; for `"over"` append `<span className="unseen">over by now</span>`; for `"ahead"` append `<span className="unseen">not there yet</span>`.
  - Controls: `button` `"Back"` calls `onPick(at - 1)` and is disabled when `run.steps.length === 0 || at <= run.steps[0].number`; `button` `"Next"` calls `onPick(at + 1)` and is disabled when `run.steps.length === 0 || at >= run.steps[run.steps.length - 1].number`.
  - Legend: a `p.legend` containing the exact visible words `"written in this step"`, `"over by now"`, and `"not there yet"`.
  - Effect on `[at, run.steps.length]`: if the strip ref and chosen button ref exist, set `strip.current.scrollLeft = Math.max(0, button.offsetLeft - strip.current.clientWidth / 2)`. Do not call `window.scrollTo`.
- `frontend/src/styles.css`: add the six named variables to `:root` by aliasing the studio's existing palette values already in this file: `--ink`, `--tape`, `--petrol`, `--line`, `--pencil`, `--stop`. Do not add literals, shadows, or fonts. Add `:root` declarations only as `--ink: var(...)`, etc., using the existing foreground, tape, petrol, line, muted border, and error/red variables.
  - Add `.tracks-strip { overflow-x: auto; max-width: 100%; }`, `.tracks { border-collapse: collapse; min-width: max-content; background: white; }`, `.track-name { position: sticky; left: 0; background: white; z-index: 1; }`.
  - Add `.cell[data-look="now"] { background: var(--petrol); }`, `.cell[data-look="kept"] { color: var(--ink); }`, `.cell[data-look="over"] { color: var(--line); }`, `.cell[data-look="ahead"] { border: 1px dashed var(--pencil); }`, `.playhead { background: var(--stop); }`. Use `font-stretch: 78%` on `.tracks button` and `.cell`.
  - Add `@media (max-width: 390px) { .tracks-strip { overflow-x: auto; } body { overflow-x: hidden; } }`. Keep `.track-name` sticky in that media block.
- `frontend/tests/behind.test.tsx` (new): import `render, screen` from `@testing-library/react`, `userEvent` from `@testing-library/user-event`, `readFileSync` from `node:fs`, `Tracks` from `../src/parts/tracks`, and `makeSteps` from `./fake-studio`.

**Definition of done:**
- [ ] `frontend/tests/behind.test.tsx`, test `"Tracks renders clips, rows, playhead and controls"`: `render(<Tracks run={makeSteps()} at={3} onPick={onPick} />)`; assert the chosen step button has `aria-current="step"`, `getByTestId("playhead")` exists, clicking step 2 calls `onPick(2)`, and clicking `"Next"` calls `onPick(4)`.
- [ ] `frontend/tests/behind.test.tsx`, test `"Tracks disables Back and Next at the ends"`: render with `at={1}` and assert `"Back"` is disabled; rerender with `at={6}` and assert `"Next"` is disabled.
- [ ] `frontend/tests/behind.test.tsx`, test `"Tracks shows the legend and hidden words"`: assert the exact words `"written in this step"`, `"over by now"`, and `"not there yet"` are present, and at least one has class `unseen`.
- [ ] `frontend/tests/behind.test.tsx`, test `"Tracks renders no clips or playhead for zero steps"`: render `{ ...makeSteps(), steps: [] }`; assert no step buttons, no `playhead`, and no track rows.
- [ ] `frontend/tests/behind.test.tsx`, test `"Tracks never scrolls the page"`: spy on `window.scrollTo`; click `"Next"`; assert `window.scrollTo` was not called.
- [ ] `frontend/tests/behind.test.tsx`, test `"the styles use the named variables and keep the first column still"`: read `frontend/src/styles.css`; assert it contains `--ink:`, `--tape:`, `--petrol:`, `--line:`, `--pencil:`, `--stop:`, `.tracks-strip`, `overflow-x: auto`, `.track-name`, `position: sticky`, and `max-width: 390px`.

**Verify:**
```bash
npm exec --workspace frontend -- vitest run tests/behind.test.tsx && npm run typecheck --workspace frontend && npm run lint --workspace frontend
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: The behind page, tab, and route

<!-- phase: 3 -->
<!-- targets: frontend/src/api/queries.ts, frontend/src/pages/behind.tsx, frontend/src/app.tsx, frontend/src/pages/run.tsx, frontend/tests/behind.test.tsx -->
<!-- frozen: frontend/src/lib/steps.ts, frontend/src/parts/tracks.tsx, frontend/src/styles.css, frontend/src/api/schema.ts, frontend/tests/fake-studio.ts, frontend/tests/steps.test.ts, frontend/tests/studio.tsx -->

**Goal:** `/runs/:id/behind` is selected by the new tab, reads `RunSteps` through `useSteps`, chooses a step through `?step=`, follows a continuing run, and shows the live chosen-step sheet without an access fault.

**Changes:**
- `frontend/src/api/queries.ts`: add `export function useSteps(run: FilmRun)`. Use the same `useQuery` and API-client imports already used by `useAudit`; `queryKey: ["steps", run.id, run.updated_at]`; `queryFn` fetches `GET /api/runs/${run.id}/steps` and resolves to `RunSteps`; use the same `enabled` and `refetchInterval` pattern as `useAudit`. Import `FilmRun` and `RunSteps` from `./schema` if not already imported.
- `frontend/src/pages/behind.tsx` (new): export `export function BehindPage()`.
  - Import `useSearchParams` from `react-router-dom`; import `useSteps` from `../api/queries`; import `Problem` from the same module `run.tsx` imports it from; import `Tracks` from `../parts/tracks`; import `wordsOf` from `../lib/steps`; import `useRunContext` from `./run`.
  - Read `const { view } = useRunContext(); const run = view.run; const query = useSteps(run); const [params, setParams] = useSearchParams();`
  - If `query.error` is set, return `<Problem error={query.error} onRetry={query.refetch} />`.
  - If `query.data` is not yet available, render a `section.behind` with `h1` `"Behind the scenes"` and `p` `"Loading the steps."`.
  - With data, `const steps = query.data.steps; const newest = steps.length ? steps[steps.length - 1].number : 0; const asked = Number(params.get("step")); const chosen = steps.some(step => step.number === asked) ? asked : newest; const chosenStep = steps.find(step => step.number === chosen); const earlier = chosenStep ? steps.filter(step => step.number < chosen) : []; const words = chosenStep ? wordsOf(chosenStep, earlier) : null;`
  - `const pick = (step: number) => { const next = new URLSearchParams(params); next.set("step", String(step)); setParams(next, { replace: true }); };`
  - Render `h1` `"Behind the scenes"`, `<Tracks run={query.data} at={chosen} onPick={pick} />`, and when `words` exists a `<section aria-live="polite" aria-atomic="true" data-testid="step-sheet">` showing `words.title`, `words.does`, and `` `${words.code} (${words.file})` ``.
- `frontend/src/app.tsx`: import `BehindPage`; add `{ path: "behind", element: <BehindPage /> }` to the existing `/runs/:id` route's `children` array. Keep the existing parent `RunPage` and its outlet.
- `frontend/src/pages/run.tsx`: import `Link` and `useLocation` from `react-router-dom`. Compute `const behind = location.pathname.endsWith("/behind");`. Add a tab link with text `"Behind the scenes"`, `to={`/runs/${view.run.id}/behind`}`, and `aria-current={behind ? "page" : undefined}`. Wrap the existing scene strip in `{!behind && <div data-testid="scene-strip">...</div>}` so it is absent on the behind route. Keep the existing `<Outlet context={...} />` rendering the child route.
- `frontend/tests/behind.test.tsx`: extend with page tests using `open`, `expectNoAccessFault`, `fakeStudio`, `makeView`, `makeSteps`, and `RUN`.

**Definition of done:**
- [ ] `frontend/tests/behind.test.tsx`, test `"the behind tab is selected and the scene strip is hidden"`: `const page = open(`/runs/${RUN}/behind`)` with `fakeStudio` answering the run and steps; assert `page.getByRole("link", { name: "Behind the scenes" })` has `aria-current="page"` and `page.queryByTestId("scene-strip")` is null.
- [ ] `frontend/tests/behind.test.tsx`, test `"picking a step replaces the address and updates the sheet"`: open the behind page; click the step 2 button; assert the address search is `?step=2`, the step 2 button has `aria-current="step"`, and `getByTestId("step-sheet")` contains that step's title, description, and code location.
- [ ] `frontend/tests/behind.test.tsx`, test `"a missing or wrong step selects the newest step"`: open `/runs/${RUN}/behind` and assert the newest step button is current; open `/runs/${RUN}/behind?step=99` and assert the newest step button is still current.
- [ ] `frontend/tests/behind.test.tsx`, test `"Back and Next stop at the ends"`: open `?step=1` and assert `"Back"` disabled; open `?step=6` and assert `"Next"` disabled.
- [ ] `frontend/tests/behind.test.tsx`, test `"the chosen step sheet is live"`: open `?step=6`; assert the sheet has `aria-live="polite"` and contains `"Mara edits"`, the description, and the code location.
- [ ] `frontend/tests/behind.test.tsx`, test `"an error shows Problem with retry"`: make the steps answer a `refusal(500, "steps_failed")`; open the behind page; assert an error message is shown and a retry control is present.
- [ ] `frontend/tests/behind.test.tsx`, test `"a continuing run follows the newest step"`: render the behind page with six steps and no `?step`; update the steps answer to seven steps and the run answer's `updated_at`; assert the seventh step becomes current without an explicit choice.
- [ ] `frontend/tests/behind.test.tsx`, test `"the behind page shows no access fault"`: open the behind page and `await expectNoAccessFault()`.

**Verify:**
```bash
npm exec --workspace frontend -- vitest run tests/behind.test.tsx && npm run typecheck --workspace frontend && npm run lint --workspace frontend
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- `tracksOf` labels depend on the exact `ObjectChange.after` field names (`status`, `version`, `cost_usd`). Phase 1's fixture and tests pin those names; if the real schema differs, phase 1's type-check or fixture test fails before the page is built.
- `useSteps` must mirror `useAudit`'s query wrapper and refetch behaviour. Phase 3's continuing-run test fails if the query key or refetch interval is wrong.
- `cellsAt` has an ambiguous "last cell ends at `at`" phrase in the spec. Phase 1 tests assert the span total equals `steps.length` and cover all five looks; the assumption is recorded under Open questions.
- The sticky first column cannot be measured in jsdom. Phase 2 checks the named CSS selectors and declarations, not computed layout; real 390 px review is still visual.
- Adding a child route requires the existing `RunPage` route to render an outlet. Phase 3's tab test fails if the child page does not render.
- `open` and `fakeStudio` must be used in their existing answer shape. Phase 3 tests rely on the existing test helpers and will fail at collection if imports or answer keys are wrong.

## Open questions
- The design names `frontend/src/pages/behind.tsx` but not the exported component. Assumption: export `BehindPage`, matching `FilmPage`, `ScriptPage`, and `RunPage`.
- The exact `useSteps` query wrapper and API-client helper are not shown. Assumption: copy `useAudit`'s `useQuery` and fetch helper exactly, changing only the key and path.
- `cellsAt` says spans add up to all steps and "a cell always ends at `at`". Assumption: cells cover `1..steps.length` so `"ahead"` can exist; the last cell ends at `steps.length`, and the chosen-step cell ends at `at` when `at` is the last step.
- The workflow-approval title needs a workflow actor. Assumption: a workflow approval has `step.actor === "workflow"`; a human approval with no review event is `"A person decides"`.
- `Bookmark.next` and `StoreWrite.count` may be null. Assumption: omit the missing part rather than print `null`; Checkpoints with `next: null` produce no checkpoint segment.
- The exact existing colour variable names for the six aliases are not shown. Assumption: `styles.css` already has foreground, tape, petrol, line, muted border, and error/red values; the phase aliases them rather than adding literals.
- The exact `Problem` module path and props are not shown beyond "shows an error with `onRetry`". Assumption: import it from the same module `run.tsx` uses and pass `error` and `onRetry`.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/021-behind-the-scenes-piece-2-the/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/021-behind-the-scenes-piece-2-the`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

