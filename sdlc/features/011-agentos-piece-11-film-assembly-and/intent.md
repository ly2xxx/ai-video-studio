<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-2.md#piece-11@ebee32a -->
# Intent: Film assembly and takeover

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
People running the studio can get a script approved and scenes rendered, but the run then has no way to turn those clips into a finished film, to see why it is waiting, or to change one stuck scene and continue. A stopped run costs them the film and the money already spent on renders, and abandoned clips and film objects stay in storage. Without takeover and cancellation, a person must start over or intervene outside the studio, with no record of what changed.

## Outcome
Once done, a run assembles its newest successful scene clips into one film with WebVTT captions, stores both, and finishes only after every scene has a clip that counts. A run that needs a person says what it needs; a person can resume one stuck scene with a changed prompt or video model under policy, or cancel the run, with the decision, approval and billing history kept. Recovery and cleanup make interrupted assembly, cancellation and failures leave one film at most and no temporary leftovers. The new assembly code belongs in `studio.film`.

## Done when
- A run whose scenes all have a clip that counts moves through `assembling` to `completed` with exactly one film and its WebVTT captions, built from the newest job per scene in scene order, with no superseded clip in the film.
- A run stops before assembly until every scene has a clip that counts; `next_step` explains every status, and a stuck scene leaves the run in `human_takeover` until a person resumes it or cancels.
- A takeover changes only the chosen stuck scene, records the new script version, policy decision, approval and one new render job in one transaction, counts abandoned tries against the policy limit, and refuses with `not_stuck`, `nothing_changed` or `policy_denied` as appropriate; cancellation and leftover cleanup are recorded and idempotent, even when storage is unavailable.
- The API exposes resume and cancel as 202, the film as a one-hour expiring link, captions as WebVTT, and a run view with newest jobs and `next_step`, refusing with the specified 409, 422 and 404 codes.
- A crash at every commit leaves at most one film and no scratch leftovers; `AssemblyFailed` and missing artifacts fail the run, while storage being away and `FfmpegStopped` leave it `assembling` for recovery; a cancelled run asks no model and plans no renders.
- The existing tests still pass.

## Not in scope
- A general timeline or video editor, a frontend player, or new video-model providers.
- Changing the review gate, the policy language, or the script outside the selected stuck scene.
- The v1 exclusions: an OPA sidecar, a Temporal cluster, an MCP server, Terraform-managed RDS or ElastiCache, and user accounts.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/design.md#rules-for-every-piece`
- `docs/design.md#facts-the-plan-must-not-guess`
- `docs/design.md#done`
- `docs/phase-2.md#piece-11`

