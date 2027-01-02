# Build log: 021-behind-the-scenes-piece-2-the

## Phase 1: Words, rows, and cells

Status: done. Files: `frontend/src/lib/steps.ts`, `frontend/tests/fake-studio.ts`, `frontend/tests/steps.test.ts`.

`wordsOf`, `tracksOf` and `cellsAt` turn the steps of a run into words, rows and cells, without React. `makeSteps()` gives the tests six steps of a run, as the API answers them.

- `npm exec --workspace frontend -- vitest run tests/steps.test.ts`: 22 passed
- `npm run typecheck --workspace frontend` and `npm run lint --workspace frontend`: clean

Deviations from the plan, where it contradicts the spec, the design's facts or the code:

- `cellsAt`: `now` is only a cell that begins in step `at`, and nothing known reaches beyond `at` (spec 18 and 19). The plan calls the whole chosen column `now`, and a segment that goes on after `at` `kept`.
- "Nobody is asked" goes by the event `script_auto_approved`, which `approval_gate` in `graph/nodes.py` writes. There is no actor `workflow`. A gate without any event is "A person decides" (spec 6).
- Spans are writes to the store `traces`, never to `database` at `run_spans`, as piece 1's API has it. The audit trail is found as the one table that is no object's, so that the page types no table's name.
- Labels say more than a number where the API tells it: "1 passage", "version 1 allowed, $0.60", "7 pieces", "+ 2 clips", "render ×3". "1 row" and "3 tasks" would hide what a student looks for. `FilmRun`'s status is in small letters.
- The last checkpoint says "next: nothing" and isn't left out: it was written like the others.
- `makeSteps()` has no `RenderJob` or `RenderResult`, because Mara's edit comes before the first job; the test of their labels brings its own steps. Its `stores` are named as the API names them. Null counts have their own test.
- The spans, events, folders and names of every store have one row each, and the constants for a node's words are a tuple, not an object. Types are `readonly`, as everywhere in `frontend/src`.

## Phase 2: The timeline table and its styles

Status: done. Files: `frontend/src/parts/tracks.tsx`, `frontend/src/styles.css`, `frontend/tests/behind.test.tsx`.

`Tracks` shows the steps as clips that can be picked, a row for every kind of object and store, and the red line after the chosen step. Only its own strip scrolls, and the first column stays.

- `npm exec --workspace frontend -- vitest run tests/behind.test.tsx`: 6 passed
- `npm run typecheck --workspace frontend` and `npm run lint --workspace frontend`: clean

Deviations from the plan:

- The six colours are in `:root` of `styles.css` already, with these names, so no alias was added.
- The red line is the edge of every cell in the chosen column (class `at`), because it goes through all rows. A single `span` beside the button can't do that. There are no `data-testid`s: the project's tests look for roles and words, and has none.
- The narrow layout begins below 45rem, as others in this file do, and so holds at 390 px. `body { overflow-x: hidden }` was left out: it would only hide a page that is too wide. It was looked at in a browser at 390 px, and isn't.
- `cell-now` and the others are classes only, without `data-look` beside them. A written cell has white words on `--petrol`, and `over` has `--ink` on `--line`, so that both can be read.
- The legend also has "still true from before" and "a person decides", the other two things that a colour means here.
- Back and Next stand in the first cell of the head, where they stay while the strip scrolls.
- vitest gives an empty text for an imported style sheet, and the project has no types of Node, so the test of the styles declares the one function that it needs.
