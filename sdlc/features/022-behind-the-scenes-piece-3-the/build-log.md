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
