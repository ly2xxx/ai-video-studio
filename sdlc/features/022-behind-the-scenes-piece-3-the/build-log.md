# Build log: 022-behind-the-scenes-piece-3-the

## Phase 1: Pure state helpers

Status: done. Files: `frontend/src/lib/state.ts`, `frontend/tests/state.test.ts`.

`stateAt` gives every object as it was after a step, and `changedFields` the smallest parts that differ between two values. `nameOf` is what an object is called on the page.

- `npm exec --workspace frontend -- vitest run tests/state.test.ts`: 6 passed
- `npm run typecheck --workspace frontend` and `npm run lint --workspace frontend`: clean

Deviations from the plan, none of which changes what the functions answer:

- Changed fields come in the order of the object, not in that of the alphabet, as the cards show them.
- The steps aren't sorted again: the API gives them in order, and `tracksOf` relies on it too.
- The test of `stateAt` uses the six steps of `makeSteps()` instead of two steps of its own.

## Phase 2: The step sheet

Status: done. Files: `frontend/src/parts/step-sheet.tsx`, `frontend/src/pages/behind.tsx`, `frontend/src/styles.css`, `frontend/tests/sheet.test.tsx`.

Under the timeline the sheet shows the objects after the chosen step, with what they were before, the step's spans, what was written where, and the command that reads it from Postgres. It takes the place of piece 2's short section, whose title and words it keeps.

- `npm exec --workspace frontend -- vitest run tests/sheet.test.tsx tests/behind.test.tsx`: 32 passed
- `npm run typecheck --workspace frontend` and `npm run lint --workspace frontend`: clean
- `python -m pytest -q && npm test`, with phase 1's Verify block (`--full`): passed
- Looked at in Chromium with two runs of a studio on SQLite, at 1280 and 390 px, with every fold open: no sideways scroll of the page, no error in the console, and axe finds nothing, contrast included.

Deviations from the plan:

- A folded value is a `<details>` that opens, so "3 items" hides nothing for good.
- `null` that became a value is shown as `<del>null</del>`, because null is what the row held.
- "Mara decides" takes the name from the step's actor. Names of spans stay as they are in the code, and don't go through `title`.
- A span has failed when its status is `error`, too, and not only when it has an `error.type`.
- The spans are one list with a depth for each, not lists in lists, so that the bars share one scale.
- The note under the sheet also says why: everything else is in the database, and either id finds the other.
- The classes are `card`, `fields`, `lanes`, `writes` and `look`. `--table` and `--sheet`, two more variables of the same file, are grounds for what is marked and for white words.
- The tests open the page instead of the part alone, as the other tests of this project do.
- Not tried: the psql command against a real Postgres, as there is no Docker here. Table, column and user were read in `store/tables.py` and `docker-compose.yml`.
