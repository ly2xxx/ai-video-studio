<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-3.md#piece-14@e406342 -->
# Intent: Compose stack and end-to-end tests for the studio

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
The studio’s services and the four ways a run can go are exercised only in unit tests and separately, so nobody can bring up the same set of parts locally before deployment. That costs the team confidence in integration and lets regressions in queueing, retries, policy pauses or auto-approval reach the cluster unnoticed.

## Outcome
A developer can start the studio’s production-shaped services with one command and run one end-to-end suite that proves the four paths against a local stand-in for the video provider. The repository gains the compose stack, pinned images, CI `stack` job, smoke script, README and Makefile described in the approved piece 14 design; existing behaviour and contracts stay as they are.

## Done when
- `docker compose up --build --wait` starts postgres, redis, Garage storage, migrate, api, worker and frontend with health checks and dependencies; `migrate` runs once, every other service restarts, capabilities are dropped, ports are bound to 127.0.0.1, the worker has a `/tmp` volume and 90 seconds to stop, and no provider key falls back to the offline models; the `litellm` profile sets `num_retries: 0` and the `observability` profile adds Jaeger; `test_compose.py` proves ports stay local, services come back, and the proxy does not retry.
- `tests/e2e/test_four_paths.py` goes through the API only against a real local HTTP `FilmHouse` (profile `house`, `kind: litellm`, `RetryPolicy.delay` 0) and proves: a rejected or policy-forbidden script orders nothing; `[busy]` and `[lost]` are ordered twice under one idempotency key and appear once in the ledger; `[blocked]` waits for a person, and after a new prompt the other clips keep the same key and bytes while only one new order is paid; `auto_approve_script=true` reaches a film. Every finished run’s film is an MP4.
- The images build from digest-pinned bases and run as non-root with read-only root filesystems: one `studio` image with `api` and `worker` targets, only the worker carrying FFmpeg copied from `imageio-ffmpeg` through the `ffmpeg` dependency group that `dev` includes; one frontend image ending in `nginxinc/nginx-unprivileged`. `.dockerignore` admits only named files, and `studio.conf.template` re-resolves `api:8000` every 5 seconds, enforces `STUDIO_HOSTS` (421 except `/healthz`), sets security headers, caches assets for a year, returns 404 for missing assets, falls back to the page, and does not cap uploads.
- CI’s job `stack` runs `docker compose --profile litellm --profile observability config --quiet`, `docker compose up --build --wait --wait-timeout 300` and `scripts/smoke.sh`, showing logs on failure; smoke orders one offline film through the front end, fetches it from storage using `STUDIO_API_TOKEN`, and checks that it is an MP4.
- `README.md` explains what this is, how to start it, the four ways a run can go, and a reading order with the pieces, their books and code; `Makefile` has `install`, `check`, `format`, `evals`, `up`, `down`, `logs`, `smoke` and `help`; `test_readme.py` proves every link and make command exists.
- The existing tests still pass.

## Not in scope
- New studio behaviour or changes to the domain, store, policy, gateways, graph, worker, film, telemetry, evals, or frontend beyond what the four paths and the compose stack need.
- Production deployment: EKS manifests, Terraform, RDS, ElastiCache, a secret manager, DNS or TLS.
- User accounts or any production authentication.
- Replacing Garage or LiteLLM with other providers, or changing the existing API contract, database schema or migration history.
- Changing existing CI jobs rather than adding the `stack` job.

## Open questions
- The idea says “one command”; the design’s Makefile has `up`. Assumed the command is `make up` (equivalent to `docker compose up --build`), not a new CLI.
- The idea says “one test file”; assumed `tests/e2e/test_four_paths.py` is the only end-to-end path test and `film_house.py` is a test-only provider.
- The idea says “same parts that will run on EKS”; assumed compose mirrors the service list locally and does not reproduce EKS networking, autoscaling or managed services.
- The idea says “the four paths” without listing them; assumed they are rejection or policy denial, busy/lost retry with one paid order, blocked-wait and reprompt with one new paid order, and auto-approve to a film.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/design.md#rules-for-every-piece`
- `docs/design.md#facts-the-plan-must-not-guess`
- `docs/design.md#done`
- `docs/phase-3.md#piece-14`

