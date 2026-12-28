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

**Fix after the review:** an open order is looked at before its provider is. Before, a provider whose key or profile was gone hid that the clip may be paid already. The new test fails without the fix. The phase's Verify command: exit 0.

## Phase 3: Only known names

**Status:** built.

**Files:** `src/studio/settings.py`, `src/studio/api/{access,app}.py`, `docker-compose.yml`, `deploy/helm/ai-video-studio/{values.yaml,templates/_helpers.tpl,templates/api.yaml,templates/frontend.yaml}`, `tests/api/{conftest,test_access}.py`, `tests/store/test_settings.py`, `tests/test_compose.py`, `tests/deploy/test_chart.py`.

The API answers only to the names in `STUDIO_ALLOWED_HOSTS`, before anything else is asked, and to every name for its health. Compose and the chart give it the names that the web server has.

**Verify:** `python -m pytest tests/api/test_access.py tests/store/test_settings.py tests/test_compose.py tests/deploy/test_chart.py -q`: exit 0, 77 passed. A started API answered `/healthz` with 200 for `10.1.2.3:8000` and `evil.test`, and `/api/runs` with 421 for both and with 200 for `localhost:8080` and `[::1]:8123`.

**Deviations:**
- The names are checked by a pattern in the type and by `IPv6Address`, not by a `field_validator`. It refuses what the plan lists, and more, such as `a/b`.
- A request with two `Host` headers is refused instead of going by the first.
- The chart's test is the one that exists for the Ingress, with the API added, instead of a second one with other names.

**Fix after the review:** a configured name that ends with a dot never matched, because only the request's name lost its dot. Both are now read the same way, and a name has to begin with a letter or a digit. The phase's Verify command: exit 0, 79 passed.

## Phase 4: Promise only what is kept

**Status:** built.

**Files:** `frontend/src/parts/scene-row.tsx`, `frontend/tests/film.test.tsx`, `README.md`, `docs/design.md`.

The page says "it isn't billed twice" only of a provider that keeps keys. After a lost answer it sends the person to the provider's account first, and lets the scene be rendered again as it is.

**Verify:** `npm exec --workspace frontend -- vitest run tests/film.test.tsx && npm run typecheck --workspace frontend`: exit 0, 12 tests passed. "never pay twice" is gone from `README.md` and `docs/design.md`. Also looked at in a browser, 1200 and 390 pixels wide, with a provider that forgets keys: nothing overflows.

**Deviations:** The tests have names in the style of the file they are in, not the plan's.
