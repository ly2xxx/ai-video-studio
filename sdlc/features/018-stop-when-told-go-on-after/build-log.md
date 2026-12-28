# Build log

## Phase 1: Stop before the order

**Status:** built.

**Files:** `src/studio/store/run_store.py`, `src/studio/worker/render_service.py`, `tests/worker/test_render_service.py`.

Every order is noted just before it is sent, in the transaction that holds the run's row, and that transaction refuses when the run was cancelled. So a cancel comes either before the order, which is then never sent, or after it.

**Verify:** `python -m pytest tests/worker/test_render_service.py -q`: exit 0, 34 passed, 34 skipped (what is skipped needs Postgres). With Postgres: the whole of `tests/worker`, 93 passed. `test_a_cancel_during_an_order_is_final` fails on `main` in all its cases.

**Deviations:** none.
