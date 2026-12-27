<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-2.md#piece-10@030e5a4 -->
# Intent: Render worker for durable scene rendering

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Studio operators need scene rendering to survive worker restarts, transient provider and storage failures, and Redis or process outages without paying for the same scene twice. Today rendering work is represented by jobs and a dispatcher, but there is no durable render worker that can submit, poll, retry, recover, and escalate safely. This costs money in duplicate renders and leaves runs stuck or inconsistently completed when work is interrupted.

## Outcome
Rendering runs as a durable worker loop: each step is small and resumable, a submitted provider job keeps its idempotency key and provider job id, retries and storage waits are bounded, and permanent failures lead to human takeover without discarding other scenes. Recovery queues due work, settles runs, and avoids double-billing. The same behavior is available inline without Redis for local/API-only use and through Arq/Redis worker processes with health, graceful shutdown, and JSON-serialized work. This work most likely belongs in `src/studio/worker/`.

## Done when
- `RenderService.render_scene` does one durable render step for a scene, returns the delay or `None`, and uses the video profile approved for the run; it saves the provider job id immediately, then stores the clip, records success, and settles, with retries under one idempotency key, bounded storage waits, and human takeover for permanent failures, exhausted attempts, unknown profiles, or missing keys.
- A retry, lost answer, death after submit or after clip storage, database restart, moderation, storage outage or hung storage, exhausted attempts, or slower worker leaves one bill per idempotency key, keeps other scenes' clips, and lets `StaleJob` make the slower worker yield.
- `advance_run` accepts `follow_up`, and recovery queues due runs/jobs with `follow_up=False`, settles human takeover with a `s02: …` style reason, and advances only when all scenes have succeeded.
- `InlineDispatcher` runs due work in one thread without Redis, defers waiting scenes, recovers at startup and every minute, and tries failed work twice more; the Arq path uses JSON work, `advance`/`render`/`compensate` names, recovery, `Retry(defer=...)`, a 10-at-once worker with 600-s timeout and no Arq retry limit, and keeps going through Redis absence.
- Settings, container, API, logging, run ending, health, shutdown, and CI match the approved design: a queue requires Postgres and S3, `open_container` takes a dispatcher, signed-link logging only warns, `ArtifactNotFound` ends a run, `/healthz` and `/readyz` report without addresses, SIGTERM waits up to `worker_grace_seconds` then cancels, and CI runs the Redis-marked tests.
- The existing tests still pass.

## Not in scope
- New video provider adapters or catalog kinds beyond the approved video profiles and `video_profile_of`.
- Film assembly, review UX, frontend changes, or user accounts.
- Compensation behavior beyond the existing worker queue name in the design.
- The v1 exclusions named in the approved rules: OPA sidecar, Temporal cluster, MCP server, Terraform-managed RDS or ElastiCache.
- Live network, AWS, Redis, or Postgres in default tests; real-service tests remain marked and CI-only.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/design.md#rules-for-every-piece`
- `docs/design.md#facts-the-plan-must-not-guess`
- `docs/design.md#done`
- `docs/phase-2.md#piece-10`

