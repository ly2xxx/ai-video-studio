<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/behind-the-scenes.md#rules-for-every-piece,docs/behind-the-scenes.md#facts-the-plan-must-not-guess,docs/behind-the-scenes.md#done,docs/behind-the-scenes.md#piece-3@7d01dfc -->
## Summary
The chosen step on the Behind the scenes page becomes a full `StepSheet` under the timeline, replacing the existing inline section while keeping its title, words and `aria-live` behaviour. The sheet shows state after the step, the step's spans, where it wrote, and, on Postgres only, an inspect command plus a clipboard Copy control. This is frontend-only and adds no storage, schema, migration, event, span or setting.

## Behaviour
1. Given a run with at least one step and a chosen step number, when the Behind page renders, then `StepSheet` replaces the inline step section with `<section className="step-sheet" aria-live="polite" aria-labelledby="step">`, the `h2` "N. <title>", the plain description, and the `<code>` code and file from `wordsOf`.
2. Given a run with no steps, when the Behind page renders, then "No step has begun yet." is shown and no `StepSheet` is rendered.
3. Given a chosen step, when `stateAt(steps, at)` is called, then it returns one entry for the newest `model` and `key` up to that step, with `since` set to the step number that wrote it.
4. Given a `FilmRun` with a null key and a `RenderJob` with key `s01`, when `nameOf` is called, then it returns `FilmRun` and `RenderJob s01` respectively.
5. Given a step has changed more than one object, when the state section renders, then `FilmRun` comes before every other changed object's card.
6. Given a step introduced a new object, when the state section renders, then the object has an `article` card whose head shows its name on the left and "runs, new" or "scripts, new" on the right, with each field as JSON.
7. Given a step changed an object that has a `before`, when the state section renders, then changed fields are marked with `<del>` and `<ins>`, and inside a changed list or object only the changed leaves are marked.
8. Given a field value is a list or object whose JSON is longer than 100 characters, when a state card renders, then that value is folded to "N items" or "N fields" rather than shown in full.
9. Given nested objects or lists differ, when `changedFields(before, after)` is called, then it returns paths such as `scenes[1].prompt`; given one side is missing or null, then it returns the whole value at the current path.
10. Given an object has not changed since an earlier step, when the state section renders, then it appears after the changed cards under "There from before, and unchanged" as a `<details>` labelled "since step N" with all its fields as they were just then.
11. Given the chosen step changed no object, when the state section renders, then "This step has changed no object." is shown.
12. Given a step has spans, when the trace section renders, then the spans appear as the ordered tree from `treeOf`, each with its `studio.scene_id`, `studio.outcome`, duration, and a failed span says it failed.
13. Given `approval_gate` has a waiting span followed by a later span, when the trace section renders, then between them stands "Mara decides" and "no span, for nothing runs, 10.0 s" with a `--tape` bar.
14. Given a step has no spans, when the trace section renders, then "No span. The trace begins with the workflow's first step." is shown.
15. Given a step has writes, when the writes section renders, then each row shows the store name from `run.stores`, the place, and the count form "3 new rows", "1 row changed", "7 new pieces", "3 new files", "1 new name", or "new files" when the count is null.
16. Given the step has a bookmark whose `next` is not null, when the writes section renders the checkpoint row, then it adds "next: <bookmark.next>".
17. Given the step has a bookmark whose `next` is null, when the writes section renders the checkpoint row, then it adds no next-step label.
18. Given a step has no writes, when the writes section renders, then "Nothing was written." is shown.
19. Given `run.stores.database` is `Postgres` and the step has a first changed object, when "Look for yourself" renders, then it shows `docker compose exec postgres psql -U studio -c "select body from <table> where run_id = '<run_id>'"` for that object's table, except that table `runs` is asked by `id`.
20. Given `run.stores.database` is `Postgres` and the step has no changed object, when "Look for yourself" renders, then the command asks `runs` by `id = '<run_id>'`.
21. Given `run.stores.database` is not `Postgres`, when the sheet renders, then the "Look for yourself" section is absent.
22. Given `"clipboard" in navigator`, when the sheet renders, then the "Copy" button is present; when that button is clicked, then its text becomes "Copied".
23. Given `"clipboard"` is not in `navigator`, when the sheet renders, then no "Copy" button is present.
24. Given a step sheet is shown, when the page renders the note under the sheet, then the note states that the checkpoint holds only the run's id and the trace's id is the run's.
25. Given the Behind page renders a step sheet from `fakeStudio` data, when `expectNoAccessFault()` runs, then it reports no accessibility violations.
26. Given the "Behind the scenes" block in `frontend/src/styles.css` is checked, when the style test runs, then the block uses the existing variables `--ink`, `--tape`, `--petrol`, `--line`, `--pencil` and `--stop`, and contains no raw colour, `box-shadow` or `font-family`.
27. Given the frontend workspace, when `npm run typecheck --workspace frontend`, `npm run lint --workspace frontend`, the new `state.test.ts` and `sheet.test.tsx` tests, and the existing frontend tests run offline, then they all pass.

## Interfaces
```ts
// frontend/src/lib/state.ts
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

```tsx
// frontend/src/parts/step-sheet.tsx
import type { RunSteps } from "../api/schema";

export function StepSheet({ run, at }: { readonly run: RunSteps; readonly at: number });
```

```tsx
// frontend/src/pages/behind.tsx
export function BehindPage();
function Steps({ run }: { readonly run: RunSteps });
```
`Steps` now renders `<Tracks ... />`, then `<StepSheet run={run} at={at} />`, then the note under the sheet; the old inline `<section className="step-sheet" ...>` is removed from `behind.tsx`.

`frontend/src/styles.css`: extend the existing "Behind the scenes" block and `.step-sheet` with the four sheet parts, using the existing custom properties `--ink`, `--tape`, `--petrol`, `--line`, `--pencil` and `--stop`; add no new colour, `box-shadow` or `font-family`. The existing `.tracks-strip` horizontal scrolling and its first column behaviour remain the only sideways scroll at 390 px.

## Out of scope
- No backend, API, storage, table, column, migration, event, span or setting changes.
- No changes to `contracts/domain.schema.json` or `contracts/openapi.json`.
- No change to what any step does.
- No moving History or Trace off the Script and Film pages.
- No playing a run by itself.
- No linking into Jaeger.
- No editing anything.
- No page-owned list of tables.
- No new colour, font or shadow.
- No removal or weakening of existing tests.

## Open questions
None.
