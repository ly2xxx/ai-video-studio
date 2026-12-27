<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/design.md#rules-for-every-piece@3e4cabd -->
# Intent: Never pay twice for a lost LiteLLM clip, and refuse unknown Hosts

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Run owners can be billed twice when a LiteLLM-backed video clip order is accepted by the provider but the answer is lost, because the workflow currently treats that as a retryable failure. The “not billed twice” promise is only safe for providers that keep the idempotency key, so claiming it everywhere overpromises. The API also accepts requests with Host names it does not recognize, which can route or trust the wrong caller.

## Outcome
A lost clip answer becomes a `human_takeover` for that scene instead of another order, so a person decides what happens next. The studio promises “not billed twice” only where the provider keeps the key, and makes no such promise otherwise. The API refuses unknown Host names before any handler records or enqueues work. The likely homes are `src/studio/gateways` for the provider capability and lost-answer outcome, the run workflow in `src/studio/graph`/`src/studio/worker` for `human_takeover`, and `src/studio/api` for Host refusal.

## Done when
- When a LiteLLM clip order’s answer is lost, the run records `human_takeover` for that scene and submits no replacement order.
- The “not billed twice” promise appears only for a provider configured as keeping the idempotency key; other providers show no such promise.
- An API request whose Host is outside the allowed Hosts is refused before any handler records or enqueues work.
- The new takeover and refusal outcomes are typed values recorded through `RunStore` with audit events, and are covered by deterministic, offline tests.
- The existing tests still pass.

## Not in scope
- Automatic reordering or compensation for a lost clip order.
- Making retries safe for providers that do not keep idempotency keys.
- Any “not billed twice” guarantee beyond the provider’s key-retention capability.
- General web hardening beyond refusing unknown Host names, such as CORS, CSRF, TLS or authentication changes.
- New provider adapters, billing/refund changes, or user accounts.

## Open questions
- What counts as a lost answer? Assumption: any ambiguous outcome after the order was sent where the studio cannot tell whether the provider accepted it; these stop for a person.
- How is key retention known? Assumption: a per-provider capability from configuration; unknown or absent means no “not billed twice” promise.
- Which Host names are allowed? Assumption: a configured allow-list covering local development and the deployed ingress; all others are refused.
- Does a lost answer discard already finished clips? Assumption: no; finished clips are kept, and only the affected scene waits for a person.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/design.md#rules-for-every-piece`

