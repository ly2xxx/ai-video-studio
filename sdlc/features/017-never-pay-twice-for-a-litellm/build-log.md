# Build log

## Phase 1: What is known about an order

**Status:** built.

**Files:** `src/studio/domain/{enums,policy,render}.py`, `src/studio/gateways/{catalog,http_video,litellm_video,mock_video,video}.py`, `src/studio/gateways/catalog.yaml`, `contracts/*.json`, `docs/policy.md`, `frontend/src/api/schema.ts`, `frontend/src/domain.ts`, `frontend/tests/fake-studio.ts`, `tests/builders.py`, `tests/fixtures/opa/input.json`, `tests/domain/{test_enums,test_idempotency,test_catalog_flags,test_saved_rows}.py`, `tests/gateways/test_video_errors.py`.

A model says whether its provider keeps keys, a job says whether an order is open, and a failed call says whether the answer was lost. Nothing acts on it yet, and no saved key changes.

**Verify:** `python -m pytest tests/domain tests/gateways tests/policy -q && npm exec --workspace frontend -- vitest run src/domain.test.ts && npm run typecheck --workspace frontend`: exit 0, 475 Python tests and 2 web tests passed.

**Deviations:** `VideoModelConfig` is in `domain/policy.py`, not in `domain/render.py`, so the flag is there. The key's recipe keeps its other parts (the normalised price), as the pinned key needs.

## Phase 2: A lost answer waits for a person

**Status:** built.

**Files:** `src/studio/worker/render_service.py`, `src/studio/graph/service.py`, `src/studio/domain/next_step.py`, `src/studio/api/views.py`, `contracts/openapi.json`, `frontend/src/api/schema.ts`, `tests/worker/test_render_service.py`, `tests/graph/{scenes,test_takeover}.py`, `tests/domain/test_next_step.py`, `tests/api/test_film.py`, `tests/e2e/test_four_paths.py`. (Also a count in phase 1's log: 475 Python tests, not 474.)

A provider that forgets keys gets an order once: it is written down before it is sent, and when its answer is lost, or the worker dies, a person decides. That person may render the scene again as it is.

**Verify:** `python -m pytest tests/worker/test_render_service.py tests/graph/test_takeover.py tests/domain/test_next_step.py tests/api/test_film.py tests/e2e/test_four_paths.py -q && npm run typecheck --workspace frontend`: exit 0, 84 passed, 48 skipped (they need Postgres). With Postgres and Redis: 132 passed. Without the new branch in `_step`, the worker's and the end-to-end test of a lost answer fail.

**Deviations:**
- `take_over` still refuses a change that repeats the same prompt or model (`NothingChanged`), not only an empty one, as an existing test asks. Only `ANSWER_LOST` lifts it.
- `tests/e2e/film_house.py` didn't have to change: whether the house keeps keys is said in the test's catalog.
- `test_provider_answer_clears_order_open` is part of `test_order_open_saved_before_submit_only_without_key_provider`. One more test than planned: two workers with one message order once.
- A failure always has a message (`Text`), so there is no wording for an empty one.
