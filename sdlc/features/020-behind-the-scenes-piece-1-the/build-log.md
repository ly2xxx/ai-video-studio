# Build log: 020-behind-the-scenes-piece-1-the

## Phase 1: Pure steps, actors, and folded objects

Status: done. Files: `src/studio/steps.py`, `src/studio/graph/runner.py`, `tests/test_steps.py`.

Audit events become steps, and their changes are folded into whole objects, each with what it was before the step. `store_names` says what each store is in this studio.

- `python -m pytest tests/test_steps.py -v -k "groups_events or objects_fold or new_script or store_names"`: 9 passed
- `ruff check .`, `ruff format --check .`, `mypy`: clean

Deviations from the plan:

- `AuditEvent.actor` can't be null, so no test gives one without an actor. `agent` is the actor of a step that has only spans, which is phase 2.
- `PolicyDecision` has no version of its own: its key is the run's current `script_version`, as the design says.
- The test of a changed status begins with `run_created`, as every run does, and uses real statuses. Without it the run would be new.
- `traces` is the database's name, so `SQLite` on SQLite. The plan's `Postgres` would be untrue there.
- Times are `UtcTime` and texts `Text`, as everywhere in the domain, and there is no `from __future__ import annotations`, which no file here uses.
