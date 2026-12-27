<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-1.md#piece-2@4e108df -->
# Intent: Run Store and Audit Trail

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
The studio has run domain objects but no durable record of what happened to a run, why it changed, or which step caused it to stop. When a process is interrupted, operators and developers cannot reliably explain the outcome, resume safely, or prove that no work and spend were repeated. Piece 2 gives every run a transactional, queryable history so a stopped run can explain itself.

## Outcome
Every run change, decision and reason is persisted through `RunStore`, with the state change and exactly one audit event committed together and audit events protected from change or deletion by the database. The store works on SQLite for local tests and Postgres, with settings in `src/studio/settings.py`, the store in `src/studio/store/` and versioned migrations in `migrations/`.

## Done when
- A `Settings` object reads `STUDIO_DATABASE_URL` as a `SecretStr`; the engine and session factory use it, and the schema defines every table and relationship named in the approved design.
- On SQLite and Postgres, the database refuses any update or delete of an audit event, and a write that fails while its audit event is being written leaves every table unchanged.
- `RunStore` supports the approved create/get/list/transition, script, policy, approval, job, result, compensation and event operations; every successful write commits exactly one audit event in the same transaction, with the next sequence, the run id as `trace_id`, and field-level before/after changes.
- The approved refusals behave as defined: missing runs and records, duplicate scripts, approvals, idempotency keys and results, stale jobs, and invalid transitions; on Postgres, 40 events from 8 threads receive sequence numbers 2–41.
- Alembic upgrades to the full schema with no metadata difference, downgrades to empty, and the migrated audit table refuses changes; CI runs the Postgres-marked tests against the pgvector Postgres service.
- The existing tests still pass.

## Not in scope
- Running the graph or worker, calling model or rendering gateways, exposing HTTP or frontend behavior, executing compensation tasks, or deploying and provisioning Postgres.
- Changes to the Phase 1 domain behavior beyond the test builders named in the approved design.
- The v1 exclusions: an OPA sidecar, a Temporal cluster, an MCP server, Terraform-managed RDS or ElastiCache, and user accounts.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/design.md#rules-for-every-piece`
- `docs/design.md#facts-the-plan-must-not-guess`
- `docs/design.md#done`
- `docs/phase-1.md#piece-2`

