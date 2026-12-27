<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-1.md#piece-7@ad1d64c -->
# Intent: Studio API

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Operators and browser clients have no stable HTTP boundary for creating, inspecting and reviewing film runs. Without one they must reach into internals, cannot safely upload source files, cannot rely on consistent refusals, cannot audit who acted, and cannot confirm that the database is ready before work is accepted. Long-running work also risks being done inside the request that asked for it.

## Outcome
A Studio API exists in `src/studio/api/` so that any copy of the API can answer any request: it only checks, saves and queues. It exposes the approved health, readiness, model-choice, run, script, review and audit routes with typed views; returns refusals as structured API errors; protects `/api` when configured; enforces upload and body limits; records the trusted actor; and keeps work out of request handlers. A container builds every part once and closes it, an inline dispatcher runs queued work for tests and studios without Redis, and the API can generate its OpenAPI contract and start from the command line.

## Done when
- Settings, catalog, source-type checking, the inline dispatcher and the container are in place: the catalog exposes video profiles and unified model choices, uploads can be refused before being kept, and queued work runs outside the request that asked for it.
- `open_container(settings, environ)` builds every part once, provides a named database readiness check, connects the inline dispatcher to `WorkflowRunner.advance`, creates tables on SQLite, and closes everything on exit.
- The approved API routes serve health, readiness, models, run creation, run pages, run detail, scripts, review and audit with the specified status codes and typed views; validation and refusal codes match the design, with no cause leaked.
- When `STUDIO_API_TOKEN` is set, every `/api` route requires a constant-time bearer token; the trusted `X-Studio-Actor` is recorded in the audit trail; upload count, size, duplicate-name and body limits are enforced; each listed refusal is tested.
- `python -m studio.api.contract` writes `contracts/openapi.json` and a test fails when it is stale; `python -m studio.api` runs the API with the inline queue and, on `SIGTERM` after a request, finishes queued work and exits with 0.
- The existing tests still pass.

## Not in scope
- A real Redis/Arq worker queue, Temporal, an OPA sidecar, an MCP server, Terraform-managed RDS or ElastiCache, and user accounts.
- Model calls, rendering or FFmpeg work inside HTTP handlers.
- Frontend screens beyond consuming the API contract.
- New domain, graph, store or worker behaviour beyond what the approved Studio API piece requires.

## Open questions
- The one-line idea gives no separate acceptance criteria; I assumed `docs/phase-1.md#piece-7` is the complete approved scope and that this is a new intent, not a revision.
- Authentication is optional in the design; I assumed the API remains usable without `STUDIO_API_TOKEN` and that no login or user-account model is introduced.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/design.md#rules-for-every-piece`
- `docs/design.md#facts-the-plan-must-not-guess`
- `docs/design.md#done`
- `docs/phase-1.md#piece-7`

