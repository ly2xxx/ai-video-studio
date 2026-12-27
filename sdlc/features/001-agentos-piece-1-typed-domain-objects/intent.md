<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/phase-1.md#piece-1@af38e9f -->
# Intent: AgentOS Piece 1 — Typed Domain Objects

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
The studio's creative and operational concepts—scripts, policy decisions, render jobs, runs, and audit events—need one checked vocabulary shared by Python and the browser. Without typed domain objects, invalid data can be accepted, the two halves can drift, and later workflow, persistence, and UI pieces must guess at shapes. This costs the owner and implementers rework and makes failures appear later than they should.

## Outcome
A typed domain vocabulary exists in `src/studio/domain/` for scripts, policy, renders, runs, and audit events, with invalid scripts, approvals, and status transitions refused at the boundary. A browser-facing JSON Schema and matching TypeScript types/value lists are kept in sync by tests, and CI enforces the Python and frontend quality gates so later pieces can import these objects instead of passing dicts or JSON text.

## Done when
- The Piece 1 project skeleton is in place: the `studio` Python package with locked dependencies and strict pytest, ruff, and mypy settings; the root and `frontend/` npm workspace with strict TypeScript, lockfiles, and `.nvmrc` set to 22.
- `src/studio/domain/` exports every public name for `base`, `enums`, `script`, `policy`, `render`, `run`, and `audit`, using frozen extra-forbidden domain models, `evolve`, `new_id()`, and timezone-aware UTC times.
- Tests demonstrate the approved invariants: invalid scripts are refused, approval `allow` matches the absence of violations, rejections require a reason, idempotency keys are stable and change with any of their four parts, and every status pair matches `ALLOWED_TRANSITIONS`.
- `python -m studio.domain.contract` writes `contracts/domain.schema.json`, a pytest fails when it is stale, and a Vitest test compares `frontend/src/domain.ts` value lists with the contract.
- CI runs on pull requests and pushes to `main` with read-only permissions and passes ruff, mypy, pytest, `npm run typecheck`, and `npm test`.
- The existing tests still pass.

## Not in scope
Runtime persistence or migrations, API endpoints, graph or worker execution, frontend UI beyond the TypeScript domain types and list check, provider or model calls, RAG, gateways, artifacts, secret handling, and later AgentOS pieces. Also excluded are the v1 exclusions named in the approved rules: an OPA sidecar, a Temporal cluster, an MCP server, Terraform-managed RDS or ElastiCache, and user accounts.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/design.md#rules-for-every-piece`
- `docs/design.md#facts-the-plan-must-not-guess`
- `docs/phase-1.md#piece-1`

