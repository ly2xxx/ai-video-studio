<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-3.md#look-and-feel,docs/phase-3.md#piece-13@f15793b -->
# Intent: Studio web app

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
A person making a film with the studio has no browser interface: they must call the API or use scripts to start a run, read and approve a script, watch renders, fix a stuck scene, and collect the finished film. That hides the run's state, makes review and approval slow and error-prone, and leaves the typed state the backend already keeps out of reach of the person deciding. The cost is time, avoidable mistakes, and no clear place to see what to do next.

## Outcome
A web app in `frontend/` gives a person the studio's three screens over the same typed state: start a run from a brief, files or a folder, with models, refused sources explained, the meaning of skipping script approval, and existing films; watch a run with the next step as the main message, a strip of scenes, per-scene state and next try, a captioned player, history and timings, cancel with confirmation, and a way to give a stuck scene a new prompt or model; and review a script by seeing what changed, asking for changes, editing a scene, approving, or rejecting with a reason, with the policy answer and estimate before the decision. The screen and the decision stay in step: no decision while an older version or a scene form is open, and nobody's unsent words are lost to a newer version, a failed save or another person's decision. A finished film downloads as `film-<run_id>.mp4`; the client is typed from the checked-in OpenAPI contract and stops asking for fresh state at final states, on hidden tabs and after a 401 until there is a new token. The app follows the approved look and feel and gives every view its loading, empty, error and long states in words.

## Done when
- `/` starts a run from a brief, files or a folder, shows what was accepted and what was refused and why, both models, what skipping script approval means, and the films that exist; it creates a run.
- `/runs/:id` shows the next step as the main message, the strip of scenes sized by length with their seconds, one row per scene with state, attempt and next try, a player with captions that begins at the chosen scene, newest-first history, and step durations; cancelling asks first and says what is kept; a stuck scene takes a new prompt or model; a finished film downloads as `film-<run_id>.mp4`.
- `/runs/:id/script` shows what changed since another version in scenes, logline and characters, sources one click away, lets someone ask for changes, edit scenes by hand, approve, or reject with a reason, with the policy answer and estimate before the button; a decision is blocked while an older version is read or a scene's form is open, and unsent words survive a newer version, a failed save or someone else's decision.
- The OpenAPI contract and generated TypeScript client are checked in; CI's `web` job runs lint, typecheck, tests and build and fails when the client is out of date.
- Every view has loading, empty, error and long states in words; the app is usable by keyboard at 360 px and at 200%, announces changes, has no state by colour alone, moves focus into dialogs and back, respects reduced motion, and axe reports no access fault on each screen.
- The existing tests still pass.

## Not in scope
- New studio capabilities beyond what these screens need: no new domain model, policy rules, model gateways, graph nodes, worker jobs or eval cases.
- A component library, another client-side store, or a design beyond the approved look and feel; no dark mode.
- User accounts, an OPA sidecar, a Temporal cluster, an MCP server, Terraform-managed RDS or ElastiCache.
- Any screen or route not named in Piece 13; no admin, settings or account screens.
- Live model or storage calls in the browser or its tests; the tests use the fake studio.

## Open questions
- The design gives the routes and content but not the exact copy for every label; assume plain verbs, with a button saying what happens and its confirmation saying the same, per the look-and-feel words.
- The design says the identity keeps the name for `X-Studio-Actor` and the token in this browser only, but not where the token comes from; assume the person pastes the studio's API token into the identity dialog, and there are no user accounts.
- The design says `/` shows “the films there are”; assume this lists runs whose film is finished, newest first, and links to their run pages.
- The design says a stuck scene gets “a new prompt or model”; assume the existing scene-resume command takes one or both and nothing else changes.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/design.md#rules-for-every-piece`
- `docs/design.md#facts-the-plan-must-not-guess`
- `docs/design.md#done`
- `docs/phase-3.md#look-and-feel`
- `docs/phase-3.md#piece-13`

