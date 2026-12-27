# Build log: AgentOS piece 2, run store and audit trail

## Phase 1: Settings, engine, tables and audit guards

- **Status**: done.
- **Files**: `pyproject.toml`, `uv.lock`, `src/studio/settings.py`, `src/studio/store/__init__.py`, `engine.py`, `tables.py`, `tests/conftest.py`, `tests/store/__init__.py`, `test_settings.py`, `test_engine.py`, `test_tables.py`.
- **Built**: the settings with a secret database address, the engine, the eight tables, and triggers with which the database itself refuses to change the audit trail.
- **Verify**: `python -m pytest tests/store/test_settings.py tests/store/test_engine.py tests/store/test_tables.py -v`: 7 passed, 6 skipped without Postgres; all pass with `STUDIO_TEST_POSTGRES_URL` on Postgres 16. `ruff check .`, `ruff format --check .`, `mypy`: clean.
- **Deviations**:
  - On Postgres one trigger refuses `UPDATE`, `DELETE` and also `TRUNCATE`, which the plan's row triggers would have let through.
  - The tests prove what the tables do (a record of no run, a second event with one number, a second job with one key are refused) and don't repeat the names of tables and indexes. The migration test of phase 4 compares all names with a migrated database.
  - Names of constraints and of the trigger follow the approved design's prototype.

## Phase 2: RunStore core, scripts, policy and approvals

- **Status**: done.
- **Files**: `src/studio/store/changes.py`, `src/studio/store/run_store.py`, `tests/builders.py`, `tests/store/test_run_store.py`.
- **Built**: `RunStore` with runs, steps, scripts, policy decisions, approvals and events. Every write locks the run's row, changes it and appends one event in one transaction.
- **Verify**: `python -m pytest tests/store/test_run_store.py -v`: 20 passed, 21 skipped without Postgres; 41 passed with Postgres 16. `ruff check .`, `ruff format --check .`, `mypy`: clean.
- **Deviations**:
  - The domain has no `can_transition`: `RunStore.transition` calls the domain's own `transition`, which holds the rule.
  - `RecordNotFound` and `AlreadyRecorded` take a message that names what is missing or was there before.
  - Lists are given as tuples, like every other list in the domain.
  - `save_script` records the change of `script_version`; the script itself is in `scripts`, so the event doesn't repeat it.
  - `latest_approval` is the one of the highest script version, because a version is decided once.
  - The writes are proven by one table of writes instead of one test each: each appends one event, and each leaves every table as it was when its event can't be saved.

## Phase 3: Jobs, results, compensations, events and Postgres concurrency

- **Status**: done.
- **Files**: `src/studio/store/run_store.py`, `tests/builders.py`, `tests/store/test_run_store.py`.
- **Built**: render jobs that are saved together and refuse a stale copy, one result for each job, and compensation tasks.
- **Verify**: `python -m pytest tests/store/test_run_store.py -v`: 30 passed, 31 skipped without Postgres; 61 passed with Postgres 16. `ruff check .`, `ruff format --check .`, `mypy`: clean.
- **Also checked**: without the lock on the run's row, the test with 8 threads fails on Postgres, so it does prove that writers take turns.
- **Deviations**: lists are tuples, and refusals say what is missing, as in phase 2.

## Phase 4: Alembic, CI Postgres job and final suite

- **Status**: done.
- **Files**: `pyproject.toml`, `uv.lock`, `alembic.ini`, `migrations/env.py`, `migrations/versions/0001_runs_and_audit.py`, `.github/workflows/ci.yml`, `tests/store/test_migrations.py`.
- **Built**: the first migration, written by hand, and a CI job that runs the tests marked `postgres` on a real Postgres 16.
- **Verify**: `python -m pytest tests/store/test_migrations.py -v && python -m pytest -q`: 245 passed, 41 skipped without Postgres; 286 passed with Postgres 16. `ruff check .`, `ruff format --check .`, `mypy`: clean.
- **Deviations**:
  - Migrations always need a database: writing them out as SQL (`--sql`) is refused with a clear message instead of supported.
  - Each test database is a schema of its own, so `compare_metadata` needs no filter.
  - CI's Postgres has no password, so no secret, not even a harmless one, is in the workflow.
  - `migrations/script.py.mako`, Alembic's template for new migrations, isn't in this plan. The next piece with a migration adds it.

## Review fixes

A code review of the whole piece found two mistakes. Both are fixed before phase 4.

- **Two writers of one run on SQLite**: `with_for_update` does nothing there, so a cancelled run could come back to life. `src/studio/store/engine.py` now starts each SQLite transaction with `BEGIN IMMEDIATE`. The test with 8 threads runs on SQLite too, and a new test lets two people decide at once.
- **NUL in text**: Postgres can't keep it. The domain's `Text` refuses it, in a pull request of its own to `main`, because the domain isn't part of this plan.
