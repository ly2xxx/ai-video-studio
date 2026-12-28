<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,intent.md,docs/never-pay-twice.md#rules-for-this-repair,docs/never-pay-twice.md#facts-the-plan-must-not-guess,docs/never-pay-twice.md#phase-1,docs/never-pay-twice.md#phase-2,docs/never-pay-twice.md#phase-3,docs/never-pay-twice.md#phase-4@2b6fd39 -->
# Intent: Never pay twice for a lost clip, and answer only to known Hosts

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Run owners can be billed twice when a video clip order is accepted by the provider but the answer is lost, because the workflow currently treats that as a retryable failure. The “not billed twice” promise is only safe for providers that keep the idempotency key, so claiming it everywhere overpromises and hides cases where a person must check the provider’s account. The API also accepts requests with Host names it does not recognize, so it can route or trust the wrong caller and record or enqueue work for them.

## Outcome
An ambiguous lost clip answer is retried automatically only when doing so cannot cost twice: the provider keeps the idempotency key, or it surely refused the first order. Otherwise the affected scene waits in the existing `human_takeover` state for a person, finished clips are kept, and the studio claims “not billed twice” only where the provider keeps keys. The API accepts only configured Host names before any handler records or enqueues work, while health checks stay reachable; likely homes are the domain/gateway contract, the worker and graph takeover path, the API settings/access layer, and the frontend scene row.

## Done when
- The lost-answer vocabulary and state are in the contract: `RenderErrorKind.ANSWER_LOST`, `keeps_idempotency_key` and `order_open` default false, old saved rows still read without them, generated contracts/schema and the frontend enum agree, and saved idempotency keys never change.
- A lost answer from a provider that does not keep idempotency keys ends in the existing `human_takeover` with `ANSWER_LOST`, saved by `RunStore.update_job` with its audit event, with no replacement order and finished clips kept; a provider that keeps keys or surely refused the order is retried under the same key.
- An order whose answer is not saved waits up to five minutes for another worker, then goes to a person; `order_open` is saved before submitting only for providers that do not keep keys and cleared on an answer or failure; a scene with `ANSWER_LOST` can resume unchanged with a new script version and key, while any other empty change is 422 `nothing_changed`.
- Unknown Host names are refused with 421 `unknown_host` before any handler records or enqueues work; `/healthz` and `/readyz` answer every name; configured names accept case, port, trailing dot and IPv6 forms, and invalid `allowed_hosts` values are refused at start.
- The “not billed twice” note appears only when `job.video_model.keeps_idempotency_key`; otherwise it says only “under the same key”, and the frontend lost-answer message, empty-change send, README and design wording match.
- The existing tests still pass.

## Not in scope
- Automatic reordering or compensation for an ambiguous lost clip order where the provider does not keep idempotency keys; a person decides.
- Making retries safe for providers that do not keep idempotency keys.
- Any “not billed twice” guarantee beyond the provider’s key-retention capability.
- New tables or migrations, new `RunStore` methods, a second record of a takeover, new domain classes for a takeover or a refused Host, an audit event for a refused Host, a new error class, or settings read outside `settings.py`.
- General web hardening beyond refusing unknown Host names, such as CORS, CSRF, TLS or authentication changes.
- New provider adapters, billing/refund changes, or user accounts.

## Open questions
- **Changed:** The previous intent’s blanket “lost answer becomes a person’s decision” is narrowed to the approved repair rules: retry automatically only when the provider keeps the key or surely refused the order; otherwise use the existing `human_takeover`. The Host rule is now a configured allow-list with 421 `unknown_host`, open health checks, and invalid settings refused at start. The “not billed twice” wording is conditional, and the Done-when checks were tightened to `docs/never-pay-twice.md` phases 1–4.
- No further open questions; the approved design fixes the defaults for key retention (false unless declared), allowed Hosts (`localhost`, `127.0.0.1`, `[::1]`), and order patience (five minutes).

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/never-pay-twice.md#rules-for-this-repair`
- `docs/never-pay-twice.md#facts-the-plan-must-not-guess`
- `docs/never-pay-twice.md#phase-1`
- `docs/never-pay-twice.md#phase-2`
- `docs/never-pay-twice.md#phase-3`
- `docs/never-pay-twice.md#phase-4`

