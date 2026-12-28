# Build log

## Phase 1: Stop before the order

**Status:** built.

**Files:** `src/studio/store/run_store.py`, `src/studio/worker/render_service.py`, `tests/worker/test_render_service.py`.

Every order is noted just before it is sent, in the transaction that holds the run's row, and that transaction refuses when the run was cancelled. So a cancel comes either before the order, which is then never sent, or after it.

**Verify:** `python -m pytest tests/worker/test_render_service.py -q`: exit 0, 34 passed, 34 skipped (what is skipped needs Postgres). With Postgres: the whole of `tests/worker`, 93 passed. `test_a_cancel_during_an_order_is_final` fails on `main` in all its cases.

**Deviations:** none.

## Phase 2: Wait for the model

**Status:** built.

**Files:** `src/studio/graph/runner.py`, `tests/graph/test_workflow.py`.

A run whose script or embedding model is out stays where it is and writes down `model_unavailable`. The recovery asks again each minute. Half an hour after the outage began, by the audit trail's own times, the run fails with the model's error.

**Verify:** `python -m pytest tests/graph/test_workflow.py -q`: exit 0, 28 passed, 28 skipped (what is skipped needs Postgres). With Postgres: `tests/graph`, 165 passed.

**Deviations:** `ScriptRejected` ending the run at once is covered by a test that was there already.

## Phase 3: Go on as it is

**Status:** built.

**Files:** `src/studio/domain/{enums,next_step}.py`, `src/studio/graph/service.py`, `tests/domain/{test_enums,test_next_step}.py`, `tests/graph/test_takeover.py`.

Only a scene whose content was refused, or whose trouble nobody knows, still has to be changed. Every other one can be rendered again as it is, under a new version and a new key, and the run says so.

**Verify:** `python -m pytest tests/domain/test_enums.py tests/domain/test_next_step.py tests/graph/test_takeover.py -q`: exit 0, 59 passed, 26 skipped (what is skipped needs Postgres). With Postgres: `tests/graph`, 165 passed.

**Deviations:** "Any newest job has no known failure" is read as any newest job that waits for a person. A finished scene has no failure either, and with it the advice would always be to change something.
- Added after a code review of the whole change: the last of the three endings begins with "The provider may have billed an earlier order, and a new one is billed again." A clip can be made and only not stored, or be late, or its answer lost under a key. The design on `main` says so since #234, which also makes a slow script model a `ModelTooSlow`, for which no run waits.

## Phase 4: Recover the page

**Status:** built.

**Files:** `frontend/src/parts/{player,scene-row}.tsx`, `frontend/tests/film.test.tsx`, `README.md`, `docs/design.md`.

The player asks for a new link at any error and goes on at the same second. It gives up when the new link fails near the same place within a minute. The scene row and both tables say when a scene can go on as it is, and that a model that is out is waited for.

**Verify:** `npm exec --workspace frontend -- vitest run tests/film.test.tsx && npm run typecheck --workspace frontend && npm run lint --workspace frontend`: exit 0, 20 passed.

**Deviations:**
- The tests have sentences as titles, like the others in that file, in the group "when its link stops working"; the plan's names were written the Python way. Three more than planned: two errors at once ask for one new link; a film stopped at one place for long gets a new one each time; a film broken at one place isn't asked for without end.
- In the tables, a refused scene and a provider that is still out have rows of their own.
- The page's `RenderErrorKind` is a type of the API's schema, so the row compares the kind itself; there is no `needs_a_change` in the browser.
- After a code review the player remembers its place until the new film's metadata is there, because a browser says 0 for a new link, and it compares the time since the last new link instead of `expires_at`. The row warns that an earlier order may be billed.
