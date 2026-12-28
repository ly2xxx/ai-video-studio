# Build log

## Phase 1: What is known about an order

**Status:** built.

**Files:** `src/studio/domain/{enums,policy,render}.py`, `src/studio/gateways/{catalog,http_video,litellm_video,mock_video,video}.py`, `src/studio/gateways/catalog.yaml`, `contracts/*.json`, `docs/policy.md`, `frontend/src/api/schema.ts`, `frontend/src/domain.ts`, `frontend/tests/fake-studio.ts`, `tests/builders.py`, `tests/fixtures/opa/input.json`, `tests/domain/{test_enums,test_idempotency,test_catalog_flags,test_saved_rows}.py`, `tests/gateways/test_video_errors.py`.

A model says whether its provider keeps keys, a job says whether an order is open, and a failed call says whether the answer was lost. Nothing acts on it yet, and no saved key changes.

**Verify:** `python -m pytest tests/domain tests/gateways tests/policy -q && npm exec --workspace frontend -- vitest run src/domain.test.ts && npm run typecheck --workspace frontend`: exit 0, 474 Python tests and 2 web tests passed.

**Deviations:** `VideoModelConfig` is in `domain/policy.py`, not in `domain/render.py`, so the flag is there. The key's recipe keeps its other parts (the normalised price), as the pinned key needs.
