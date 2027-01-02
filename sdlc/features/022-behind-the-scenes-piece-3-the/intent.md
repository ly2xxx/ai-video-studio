<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/behind-the-scenes.md#rules-for-every-piece,docs/behind-the-scenes.md#facts-the-plan-must-not-guess,docs/behind-the-scenes.md#done,docs/behind-the-scenes.md#piece-3@09d196d -->
# Intent: The step's sheet

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
People reviewing a run can see the timeline, but when they pick a step they cannot see the state it left, what the trace recorded, where its writes went, or how to inspect the data themselves. That makes the behind-the-scenes view useful for orientation but weak for debugging and learning, because reviewers have to guess or leave the page to find the rest.

## Outcome
Once this is done, choosing a step shows a full sheet under the timeline, in place of the existing inline section, keeping the same title, words and live-region behaviour. The sheet shows the state after the step, the trace it produced, where it wrote, and, on Postgres only, a command to look at the first changed object's row for oneself, with a note under the sheet about the checkpoint and trace id. This belongs in the frontend Behind the scenes page and adds no new storage, schema, migration, event, span or setting.

## Done when
- The chosen step's sheet replaces the inline section, keeps its title, words and `aria-live`, and shows the state after the step: changed objects first, changed fields marked in nested objects and lists, and unchanged objects available with their values as of that step; at 390 px only the timeline scrolls sideways and its first column stays.
- The sheet shows the step's spans as a tree with their place in the step's time, scene, outcome and duration, including a person's wait, failed spans, and the message used when there is no span.
- The sheet shows where the step wrote, using the store names, places and counts, the checkpoint's next step, and the message used when nothing was written.
- On Postgres the sheet offers the inspect command for the first changed object's table, or `runs` by `id` when nothing changed, and a Clipboard Copy control that becomes Copied only when the browser has a clipboard; the note under the sheet explains that the checkpoint holds only the run's id and the trace's id is the run's.
- The new pure state and sheet tests pass offline and cover new, changed and unchanged objects, nested leaves, spans and waits, failed and missing spans, writes, command presence and absence, and no access fault; the style test, typecheck and lint stay clean.
- The existing tests still pass.

## Not in scope
Changing what any step does; adding storage, tables, columns, migrations, events, spans or settings; changing `contracts/domain.schema.json`; moving History or Trace off the Script and Film pages; playing a run by itself; linking into Jaeger; editing anything; adding a page-owned list of tables; adding a new colour, font or shadow.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/behind-the-scenes.md#rules-for-every-piece`
- `docs/behind-the-scenes.md#facts-the-plan-must-not-guess`
- `docs/behind-the-scenes.md#done`
- `docs/behind-the-scenes.md#piece-3`

