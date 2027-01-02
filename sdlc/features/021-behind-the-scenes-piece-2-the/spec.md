<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/behind-the-scenes.md#rules-for-every-piece,docs/behind-the-scenes.md#facts-the-plan-must-not-guess,docs/behind-the-scenes.md#done,docs/behind-the-scenes.md#piece-2@aa4cb1a -->
## Summary
This adds a read-only “Behind the scenes” timeline tab at `/runs/:id/behind` for people who may read a run. It shows the existing steps as clips, rows for touched objects and stores, a red playhead, plain-language step details, and a chosen-step sheet, without saving anything new or changing what a run does.

## Behaviour
1. Given a reader opens `/runs/:id/behind`, when the route renders, then the “Behind the scenes” tab is selected and the scene strip from `/runs/:id` is not shown.
2. Given `RunSteps` with steps, when the timeline renders, then each step is a column heading button in `number` order showing its number, `wordsOf(step, earlier).title`, and its time.
3. Given a chosen step, when the timeline renders, then that step’s button has `aria-current="step"` and a `--stop` playhead is shown after the chosen step.
4. Given a known node, when `wordsOf(step, earlier)` is called, then it returns `{title, does, code, file}` with a title, what the node does, and where its code is.
5. Given an `approval_gate` step with `review_edit`, `review_approve`, `review_revise`, or `review_reject`, when `wordsOf` runs, then the title uses the step’s `actor` as “<actor> edits”, “<actor> approves”, “<actor> asks for changes”, or “<actor> says no”.
6. Given an `approval_gate` step with no review event, when `wordsOf` runs, then its title is “A person decides”.
7. Given an `approval_gate` step approved by the workflow rather than a person, when `wordsOf` runs, then its title is “Nobody is asked”.
8. Given an `api` step, when `wordsOf` runs, then its title follows its last known event, with `run_created` shown as “<actor> asks for a film”.
9. Given a repeated `evaluate_policy`, `draft_or_revise_script`, or `render_scene` step, when `wordsOf` sees an earlier matching step, then its title is “Check again”, “Write it again”, or “Render again”.
10. Given a step with `run_failed`, when `wordsOf` runs, then the title says the run ended with that step.
11. Given a node name not in the known node list, when `wordsOf` runs, then the title keeps that node name unchanged.
12. Given object changes, when `tracksOf(run)` builds rows, then object rows are ordered by first change, named by `ObjectChange.model`, and placed as `"<StoreNames.database>, <ObjectChange.table>"`.
13. Given a `FilmRun`, `FilmScript`, jobs, and results object row, when labels render, then `FilmRun` uses status, `FilmScript` uses version, jobs use counts by status such as “2 succeeded, 1 pending”, and results use number and `money` cost.
14. Given store writes, when store rows render, then they appear after the object rows in the approved order: Audit events, Spans with the approved additive label including `+2`, Vectors, Checkpoints with `next: <title(Bookmark.next)>`, Files, and Queue.
15. Given a track with no segments, when rows render, then that row is omitted.
16. Given a `StoreWrite` whose `count` is null, when its row label renders, then the count is omitted and no `null` word appears.
17. Given `cellsAt(track, at, steps)`, when cells are built, then each cell has `look` exactly one of `"now"`, `"kept"`, `"over"`, `"ahead"`, or `"none"`.
18. Given `cellsAt(track, at, steps)`, when cells are built, then `"now"` means begins in step `at`, `"kept"` means continues, `"over"` means ended before `at` and the track `ends`, `"ahead"` means begins later, and `"none"` means an empty stretch.
19. Given `cellsAt(track, at, steps)`, when cells are built, then their spans add up to all steps and the last cell ends at `at`, with the remainder of known content shown as `"none"`.
20. Given the timeline renders, when the legend and hidden words are inspected, then the exact words “written in this step”, “over by now”, and “not there yet” are present, and hidden words use the class `unseen`.
21. Given a user chooses a step, when the click is handled, then the address gets `?step=<number>` using `replace`.
22. Given the address has no valid `?step=<number>`, when the behind page loads, then the newest step is selected.
23. Given the run gains new steps while the behind page is open and no step was explicitly chosen, when `steps` is read again because `run.updated_at` changed, then the newest step is followed.
24. Given the first step is selected, when Back renders, then Back is disabled.
25. Given the last step is selected, when Next renders, then Next is disabled.
26. Given a step is chosen, when the timeline strip scrolls, then the timeline strip scrolls sideways to that step and the page itself does not scroll.
27. Given a step is chosen, when the sheet under the table renders, then an `aria-live` sheet shows the chosen step’s title, what it does, and where its code is.
28. Given the page is viewed at 390 px, when it renders, then only the timeline scrolls sideways and its first column stays visible.
29. Given a run with zero steps, when the behind page renders, then no clip buttons or playhead are shown and every empty track row is omitted.
30. Given the steps request fails, when the behind page renders, then `Problem` shows the error with `onRetry`.
31. Given a reader who may read the run, when the behind page renders, then it only reads existing run data and does not show an access fault.
32. Given the styles are extended, when reviewed, then they use `--ink`, `--tape`, `--petrol`, `--line`, `--pencil`, and `--stop` and add no new colour, shadow, or font.
33. Given the test suite runs offline with `makeSteps()` and `fakeStudio`, when it runs, then it covers the words, rows, cells, tab, picking, Back, Next, address, wrong number, error, continuing run, and no access fault.
34. Given `ruff check`, `ruff format --check`, `mypy`, `npm run lint`, and the existing frontend tests run, when they complete, then they stay clean and the existing tests still pass.

## Interfaces
- `frontend/src/api/queries.ts`
  - `export function useSteps(run: FilmRun)` — returns the existing query-result shape used by `useAudit`, with `RunSteps` data, keyed by `["steps", run.id, run.updated_at]`.
- `frontend/src/lib/steps.ts`
  - `export function wordsOf(step: RunStep, earlier: RunStep[]): { title: string; does: string; code: string; file: string }`
  - `export function tracksOf(run: RunSteps): { name: string; place: string; ends: boolean; segments: { from: number; to: number; label: string }[] }[]` — `ends` is the approved design flag described under `tracksOf`.
  - `export function cellsAt(track: ReturnType<typeof tracksOf>[number], at: number, steps: RunStep[]): { span: number; label: string; look: "now" | "kept" | "over" | "ahead" | "none" }[]`
- `frontend/src/parts/tracks.tsx`
  - `export function Tracks({ run, at, onPick }: { run: RunSteps; at: number; onPick: (step: number) => void })`
- `frontend/src/pages/behind.tsx`
  - Exports the behind page component used by the route; the design supplies the file but not the export name, so see Open questions.
- `frontend/src/app.tsx`
  - Add a child route under `/runs/:id` with `path: "behind"` rendering the page from `frontend/src/pages/behind.tsx`.
- `frontend/src/pages/run.tsx`
  - Add the “Behind the scenes” tab linking to `/runs/:id/behind`; do not show the scene strip on that tab.
- `frontend/src/styles.css`
  - Add the named variables `--ink`, `--tape`, `--petrol`, `--line`, `--pencil`, and `--stop`; no new colour, shadow, or font.
- `frontend/tests/fake-studio.ts`
  - `export function makeSteps(): RunSteps` — six steps from `api` to an `approval_gate` where Mara edits, with objects, spans, bookmarks, and writes of every store.
- `frontend/tests/steps.test.ts` and `frontend/tests/behind.test.tsx`
  - Add the tests for words, rows, cells, tab, picking, Back, Next, address, wrong number, error, continuing run, and no access fault.

## Out of scope
- Changing what any step does.
- Changing the Script or Film pages; History and Trace stay there.
- Playing a run by itself.
- Linking into Jaeger.
- Editing anything in the timeline.
- Any new saved table, column, migration, event, span, setting, or schema change.
- Any new backend route or change to `RunSteps`, `RunStep`, `ObjectChange`, `StoreWrite`, `StoreNames`, or `Bookmark`.
- Any new colour, shadow, or font beyond the named CSS variables.
- Showing the scene strip on the Behind the scenes tab.

## Open questions
- The design names `frontend/src/pages/behind.tsx` but not the exported page component; assume `BehindPage`, matching `FilmPage`, `ScriptPage`, and `RunPage`.
- The exact query-result wrapper returned by `useSteps` is not shown; assume it mirrors `useAudit` and resolves to `RunSteps`.
- The exact TypeScript type of `wordsOf`’s `earlier` parameter is not shown; assume the prior steps as `RunStep[]`.
- The exact TypeScript type of `tracksOf`’s `ends` field is not shown; assume a boolean design flag with no new enum values.
- The exact prop type of `onPick` is not shown; assume `(step: number) => void`.
- The display when `Bookmark.next` is null or `StoreWrite.count` is null is not specified; assume missing parts are omitted rather than printing `null`.
- The design gives only the `run_created` example for `api` titles; assume other `api` events get plain-language titles from their event names without inventing new names beyond the design.
