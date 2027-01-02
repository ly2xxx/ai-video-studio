<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/behind-the-scenes.md#rules-for-every-piece,docs/behind-the-scenes.md#facts-the-plan-must-not-guess,docs/behind-the-scenes.md#done,docs/behind-the-scenes.md#piece-2@abf6b84 -->
# Intent: Behind the scenes piece 2 — the timeline

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
People looking at a run can see the film and a few outcomes, but not the path that produced them: which step ran, where a person decided, what objects and stores changed, and how far the run has got. They have to read logs, traces, or code to explain it, which makes teaching, reviewing, and diagnosing a run slower and less trustworthy. The studio promises a behind-the-scenes view, and that view is not yet on the run page.

## Outcome
A "Behind the scenes" tab at `/runs/:id/behind` shows the run as a timeline: each step is a clip, rows show the objects and stores it touched, and a red playhead marks the chosen step. It uses the existing step data and read access, saves nothing new, changes nothing about the run, and speaks in plain words with the studio's existing visual language. The work belongs in the existing frontend run pages. It works at 390 px with only the timeline scrolling sideways and its first column staying visible, and it never relies on colour alone.

## Done when
- The "Behind the scenes" tab at `/runs/:id/behind` shows the steps as clips, a row for each kind of object and store, and the red playhead after the chosen step; the scene strip is not shown there.
- Rows follow the approved order and labels: objects by first change, `FilmRun` by status, `FilmScript` by version, jobs by how many are in which status, results by number and cost; then Audit events and Spans (`+2`), Vectors, Checkpoints (`next: …`), Files, Queue; a row with no segments is left out; the timeline is plain-language and not colour-only: every known node has a title, what it does, and where its code is; the gate reflects the person's review and says "A person decides" while it waits; unknown nodes keep their own name; cells account for every step with the approved "now", "kept", "over", "ahead", and "none" meanings; a legend and hidden words say "written in this step", "over by now", and "not there yet".
- Choosing a step updates `?step=<number>` with replace; an absent or invalid number selects the newest step and follows a run that goes on; Back and Next are disabled at the ends; the strip scrolls sideways, not the page; an `aria-live` sheet under the table shows the chosen step's title, description, and code location.
- The tab only reads existing run data, is available to whoever may read the run, and adds no table, column, migration, event, span, setting, or schema change; styles extend `frontend/src/styles.css` with the named variables and no new colour, shadow, or font, and the page works at 390 px with only the timeline scrolling and its first column staying.
- Tests cover the words, rows, cells, tab, picking, Back and Next, address, wrong number, error, continuing run, and no access fault, offline with the named fixtures; `ruff check`, `ruff format --check`, `mypy`, and `npm run lint` stay clean.
- The existing tests still pass.

## Not in scope
Changing what a step does; the Script and Film pages (History and Trace stay there); playing a run by itself; a link into Jaeger; editing anything; any new saved table, column, migration, event, span, setting, or schema change; new colours, shadows, or fonts.

## Open questions
- The gate wording examples name “Mara”; I assume “Mara” is illustrative and the displayed name comes from the step’s `actor`.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/behind-the-scenes.md#rules-for-every-piece`
- `docs/behind-the-scenes.md#facts-the-plan-must-not-guess`
- `docs/behind-the-scenes.md#done`
- `docs/behind-the-scenes.md#piece-2`

