<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-2.md#piece-9@1ab2f39 -->
# Intent: Video gateway

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Rendering in the studio is slow and paid, so retrying the same scene must not create a second paid job. The studio has no single video-gateway contract for submitting, polling and fetching a scene, and vendor differences make clip lengths, costs and failures hard to handle consistently. Operators also cannot exercise the expensive render failure paths offline, which makes those paths hard to trust before production.

## Outcome
The studio has a video gateway in `studio.gateways` that submits a scene by idempotency key, polls the provider job, and fetches the finished clip without leaving partial files. Video profiles expose allowed clip lengths and paid seconds so policy estimates match what vendors can render; render jobs can carry a classified failure when a scene stops. LiteLLM, direct/generic and offline mock adapters share the same gateway contract, with safe idempotency, error reporting and key handling, and a factory chooses the adapter for a configured profile.

## Done when
- The video catalog offers mock, LiteLLM and direct/generic profiles; allowed clip lengths feed `paid_seconds(wanted)`, policy estimates, docs, examples and contracts.
- A stopped render job can carry a classified `RenderFailure` with a `RenderErrorKind` in the domain contract.
- A video gateway submits, polls and fetches under one idempotency key; a failed fetch leaves no partial clip, and provider refusals and later job failures are classified by the approved rules.
- The mock video adapter is deterministic, records submissions and billings, and reproduces submit, lost-answer and later-failure scenarios; the FFmpeg clip maker returns identical bytes for the same key and never leaves half a clip.
- LiteLLM and direct/generic adapters follow the shared HTTP video behaviour required by the design — idempotency, no self-retry, secret-safe errors, safe redirects and `.part` downloads — and the factory selects a profile’s adapter or refuses a missing key.
- The existing tests still pass.

## Not in scope
This piece does not wire the gateway into a new render workflow or change worker retry scheduling; that integration remains as it is. It does not add the deprecated OpenAI `client.videos`/Sora API, live vendor calls in tests, real credentials, a frontend for video jobs, or any of the v1 never-in-scope items: an OPA sidecar, a Temporal cluster, an MCP server, Terraform-managed RDS or ElastiCache, and user accounts.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/design.md#rules-for-every-piece`
- `docs/design.md#facts-the-plan-must-not-guess`
- `docs/design.md#done`
- `docs/phase-2.md#piece-9`

