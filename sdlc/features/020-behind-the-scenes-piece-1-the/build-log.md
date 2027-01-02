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

## Phase 2: Spans, waits, bookmarks, and writes

Status: done. Files: `src/studio/steps.py`, `src/studio/graph/runner.py`, `tests/test_steps.py`, `tests/graph/test_steps_runner.py`.

Each step now has its part of the trace, the checkpoint it ended with, and what it put where. `WorkflowRunner.bookmarks` reads the checkpoints from LangGraph, the earliest first.

- `python -m pytest tests/test_steps.py -v -k "spans or waits or bookmarks or writes"`: passed
- `python -m pytest tests/graph/test_steps_runner.py -v`: passed (the Postgres half is skipped without a Postgres; CI has one)
- `ruff check .`, `ruff format --check .`, `mypy`: clean

Deviations from the plan, where it contradicts the design or the code:

- There is no row class for checkpoints: LangGraph makes that table. They are a write to the store `checkpoints`, as the design says, and counted from the bookmarks.
- `place` is the vector table, and `sources_read` is the event that fills it. The count is the span's `studio.evidence.pieces`, and None when no span tells it.
- Spans are a write to the store `traces`, and not to `database` as well, or the same rows would be told twice.
- `video.submit`, `video.poll` and `video.fetch` are top spans: they are attached by node, with every span below them and not only the direct children.
- A span without a step joins the step right before it when that is of the same node, so that a render that has only just been sent does not become a second step.
- A step begins and ends with its spans as well as its events: the gate's wait for a person is in the span.
- `film/` stands at `assemble_film`, which writes the film, and only when `finalize` follows.
- The bookmark steps are the workflow's own: `api`, `render_scene` and `compensate` have no checkpoints.

## Phase 3: API endpoint, read helpers, and contracts

Status: done. Files: `src/studio/api/app.py`, `src/studio/store/run_store.py`, `src/studio/rag/stores.py`, `contracts/openapi.json`, `frontend/src/api/schema.ts`, `tests/api/test_steps.py`, `tests/store/test_steps_store.py`.

`GET /api/runs/{run_id}/steps` answers with `RunSteps`, for whoever may read the run. `RunStore.list_scripts` and `vector_table` are the two readers it lacked.

- `python -m pytest tests/api/test_steps.py -v -k "returns_run_steps or missing_run or vectors"`: 3 passed
- `python -m pytest tests/store/test_steps_store.py -v -k list_scripts`: passed (the Postgres half is skipped without a Postgres; CI has one)
- `python -m studio.api.contract && npm run types`, twice: the same bytes
- `ruff check .`, `ruff format --check .`, `mypy`: clean

Deviations from the plan:

- The routes are in `src/studio/api/app.py`; there is no `runs.py`. A missing run becomes a 404 in `errors.py`, so the handler raises nothing itself.
- `container.traces.trace(run_id).spans` reads the spans. There is no `list`.
- Versions of a script are saved in order, since the store refuses others, so the test does not save 2 before 1.
- A test with Postgres also checks that `vector_table` names the table that is really made.

## Phase 4: Scenario coverage and regression

Status: done. Files: `tests/api/test_steps.py`.

The steps are read over the API after an approval, an edit, a retry, a scene that a person resumes, a wait and a cancellation. Each test looks at what the audit trail, the trace and the checkpoints tell together.

- `python -m pytest tests/api/test_steps.py -v -k "approve or edit or retry or waiting or cancelled"`: 5 passed
- `python -m pytest -q && npm test`: passed

Deviations from the plan:

- A waiting run's gate has no events at all, so the test says just that.
- One scenario more, a scene that a person resumes: its `policy.evaluate` span belongs to `api`, which no other scenario shows.
- `tests/api/test_access.py` expected exactly 12 routes and is no target of this plan. It now compares the described routes with the served ones, changed on `main` in #248 and merged into this branch.
