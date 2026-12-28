<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/after-an-outage.md#rules-for-this-repair,docs/after-an-outage.md#facts-the-plan-must-not-guess,docs/after-an-outage.md#phase-1,docs/after-an-outage.md#phase-2,docs/after-an-outage.md#phase-3,docs/after-an-outage.md#phase-4@4f2ab03 -->
# Intent: Stop cleanly and carry on after an outage

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
People running a film can cancel, yet an order already in flight may still be sent and billed; a temporary model outage or a stuck scene can leave the run needing manual repair; and a film whose playback link fails can stop even when the file is fine. They need cancellation to be final before any new order, outages to be waited out without losing work or paying twice, and ordinary playback failures to recover without losing the place. The cost is unwanted charges, runs that need a person to unpick them, and films that cannot be watched.

## Outcome
A saved cancel prevents any later order for that run; a model that is unavailable is retried for up to thirty minutes before the run fails; a scene that failed for a reason that does not require a change can be resumed as it is with a new version and key; and the player recovers once from a failed link before reporting a problem. The documented failure behaviour in `README.md` and `docs/design.md` matches the code.

## Done when
- A cancel saved before or during an order leaves the job cancelled, records `render_cancelled`, sends no further order, and keeps `provider_called` as it was, including for providers with and without idempotency keys and on a retry after `rate_limited`.
- When a model is unavailable, the run stays where it is, records `model_unavailable` with the node and usage, is queued again by recovery, and fails after thirty minutes without progress; other stop errors, `ModelRefused` and `ScriptRejected` end the run immediately.
- `RenderErrorKind.needs_a_change` is true only for `content_moderation`; an unchanged scene can be resumed for every other known failure with a new version and key, while `content_moderation` or no known failure requires changing the prompt or model, and the next-step wording follows that split with `answer_lost` still asking the person to check the provider account first.
- On a playback error the player requests a new link regardless of `expires_at`, resumes at the same second, retries once before showing "The film can't be played", and calls `video.load()` when the URL text is unchanged; the scene row and the README/design tables show the approved failure wording.
- The exact verify commands for the four approved phases pass: worker render-service tests, workflow tests, domain/graph takeover tests, and the frontend film tests plus typecheck and lint.
- The existing tests still pass.

## Not in scope
- New tables, columns or migrations, new fields in domain objects, new run or job statuses, a second queue or timer, a new setting, or new dependencies.
- Changes under `contracts/` or `frontend/src/api/schema.ts`.
- Changing saved idempotency keys or the never-pay-twice rules, or removing or skipping tests.
- A general player redesign or new UI beyond the specified link recovery and scene-row wording.

## Open questions
None; the approved design fixes the behaviour, boundaries and wording.

## Read with this
The idea names these files. Follow them where they are more exact than this intent.
- `docs/after-an-outage.md`

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/after-an-outage.md#rules-for-this-repair`
- `docs/after-an-outage.md#facts-the-plan-must-not-guess`
- `docs/after-an-outage.md#phase-1`
- `docs/after-an-outage.md#phase-2`
- `docs/after-an-outage.md#phase-3`
- `docs/after-an-outage.md#phase-4`

