<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/never-pay-twice.md#rules-for-this-repair,docs/never-pay-twice.md#facts-the-plan-must-not-guess,docs/never-pay-twice.md#phase-1,docs/never-pay-twice.md#phase-2,docs/never-pay-twice.md#phase-3,docs/never-pay-twice.md#phase-4@ef85f22 -->
## Approach
Add the contract fields and `answer_lost` classification first, then make the worker wait for a saved order and use the existing `human_takeover` path when a non-key provider’s answer is lost, then add the Host allow-list middleware and deployment wiring, and finally make the frontend and docs promise “not billed twice” only when the provider keeps keys. Regenerate contracts rather than hand-editing them, and update only the tests whose behaviour this repair explicitly changes.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| The lost-answer vocabulary and state are in the contract: `RenderErrorKind.ANSWER_LOST`, `keeps_idempotency_key` and `order_open` default false, old saved rows still read without them, generated contracts/schema and the frontend enum agree, and saved idempotency keys never change. | 1, 2, 3, 4, 5, 6, 20 | Phase 1 |
| A lost answer from a provider that does not keep idempotency keys ends in the existing `human_takeover` with `ANSWER_LOST`, saved by `RunStore.update_job` with its audit event, with no replacement order and finished clips kept; a provider that keeps keys or surely refused the order is retried under the same key. | 7, 8, 9, 15, 16, 17, 18, 19 | Phase 2 |
| An order whose answer is not saved waits up to five minutes for another worker, then goes to a person; `order_open` is saved before submitting only for providers that do not keep keys and cleared on an answer or failure; a scene with `ANSWER_LOST` can resume unchanged with a new script version and key, while any other empty change is 422 `nothing_changed`. | 10, 11, 12, 13, 14, 21, 22, 23 | Phase 2 |
| Unknown Host names are refused with 421 `unknown_host` before any handler records or enqueues work; `/healthz` and `/readyz` answer every name; configured names accept case, port, trailing dot and IPv6 forms, and invalid `allowed_hosts` values are refused at start. | 24, 25, 26, 27, 28, 29, 30, 31, 32 | Phase 3 |
| The “not billed twice” note appears only when `job.video_model.keeps_idempotency_key`; otherwise it says only “under the same key”, and the frontend lost-answer message, empty-change send, README and design wording match. | 33, 34, 35, 36, 37, 38 | Phase 4 |
| The existing tests still pass. | 39 | Phases 1–4 (final verification) |

## Phase 1: What is known about an order
<!-- phase: 1 -->
<!-- targets: src/studio/domain/**, src/studio/gateways/**, contracts/**, docs/policy.md, frontend/src/api/schema.ts, frontend/src/domain.ts, frontend/tests/fake-studio.ts, tests/builders.py, tests/fixtures/opa/input.json, tests/domain/**, tests/gateways/** -->
<!-- frozen: none -->

**Goal:** The domain, gateways, generated contracts and frontend enum all know `answer_lost`, `keeps_idempotency_key` and `order_open`, with old rows reading as `false`.

**Changes:**
- `src/studio/domain/**` (existing modules that define `RenderErrorKind`, `VideoModelConfig`, `RenderJob`):
  - Add `ANSWER_LOST = "answer_lost"` as the last member of `RenderErrorKind`; do not add it to the transient predicate/set.
  - Add `keeps_idempotency_key: bool = False` to `VideoModelConfig`.
  - Keep `idempotency_key(self) -> str`; compute it from `self.model_dump(mode="json", exclude={"keeps_idempotency_key"})` so the flag is excluded.
  - Add `order_open: bool = False` to `RenderJob`.
- `src/studio/gateways/catalog.py`:
  - Add `keeps_idempotency_key: bool = False` to `AnyVideo`.
  - In `AnyVideo.config(self) -> VideoModelConfig`, copy `keeps_idempotency_key=self.keeps_idempotency_key`.
- The catalog YAML used by `load_catalog` (existing `src/studio/gateways/catalog.yaml` or `DEFAULT_CATALOG`):
  - Set `keeps_idempotency_key: true` for `mock` only.
  - Add a comment saying the flag means the provider bills once when the same idempotency key is sent twice; `litellm` intentionally has no such promise.
- `src/studio/gateways/**` (existing module defining `VideoGatewayError`):
  - Change the constructor to `def __init__(self, failure: RenderFailure, *, answer_lost: bool = False) -> None`.
  - Store `self.answer_lost: bool = answer_lost` and keep the existing failure attribute.
- `src/studio/gateways/http_video.py`:
  - Change `_error(self, kind: RenderErrorKind, told: str, lost: bool = False) -> VideoGatewayError`; pass `answer_lost=lost`.
  - Keep all existing `kind` and message values unchanged.
  - Mark `lost=True` for: `httpx2.ReadTimeout`, `httpx2.WriteTimeout`, every `httpx2.TransportError` except `httpx2.ConnectError`, `httpx2.DecodingError`, a 2xx body that is not a job, HTTP 408, and every HTTP 5xx.
  - Mark `lost=False` for: `httpx2.ConnectError`, `httpx2.ConnectTimeout`, `httpx2.PoolTimeout`, HTTP 429, and all other 4xx.
- The existing module defining `MockVideoAdapter`: for `MockFailure(when="answer")`, create and bill the job once as today, then raise the adapter error with `answer_lost=True`.
- `src/studio/gateways/litellm_video.py`: update only docstrings so a single bill is promised only for a provider that keeps idempotency keys.
- `tests/builders.py`: `make_video_model` sets `keeps_idempotency_key=true` for the existing offline model.
- `tests/fixtures/opa/input.json` and the example in `docs/policy.md`: add `"keeps_idempotency_key": true` to `video_model`.
- `frontend/src/domain.ts`: append `"answer_lost"` as the last value of `RENDER_ERROR_KINDS`.
- `frontend/tests/fake-studio.ts`: set `keeps_idempotency_key: true` in the fake `MODEL`; `makeJob` defaults `order_open: false`.
- Regenerate, never hand-edit: run `python -m studio.domain.contract`, `python -m studio.api.contract`, and `npm run types`; commit changes in `contracts/domain.schema.json`, `contracts/openapi.json`, and `frontend/src/api/schema.ts`.

**Definition of done:**
- [ ] `tests/domain/test_enums.py`, test `test_answer_lost_is_last_and_not_transient`: assert `list(RenderErrorKind)[-1] is RenderErrorKind.ANSWER_LOST`, `RenderErrorKind.ANSWER_LOST.value == "answer_lost"`, and that the existing transient predicate returns `False` for it.
- [ ] `tests/domain/test_order_contract.py`, test `test_old_rows_default_new_flags_false`: take a valid `VideoModelConfig` payload from `make_video_model(...).model_dump(mode="json")` and a valid render-job payload from the existing builder, delete `keeps_idempotency_key`/`order_open`, validate with `model_validate`, and assert both fields are `False`.
- [ ] `tests/domain/test_order_contract.py`, test `test_idempotency_key_ignores_keeps_flag`: create two `VideoModelConfig` values identical except `keeps_idempotency_key`, assert `first.idempotency_key() == second.idempotency_key()`, and do not change `test_the_key_is_pinned`.
- [ ] `tests/gateways/test_catalog_keys.py`, test `test_only_mock_keeps_idempotency_key`: call `load_catalog()`, assert `video_profile("mock").config().keeps_idempotency_key is True`, `video_profile("litellm").config().keeps_idempotency_key is False`, and every other video profile is `False`.
- [ ] `tests/gateways/test_answer_lost.py`, test `test_video_gateway_error_defaults_and_explicit_answer_lost`: assert `VideoGatewayError(failure).answer_lost is False` and `VideoGatewayError(failure, answer_lost=True).answer_lost is True`.
- [ ] `tests/gateways/test_answer_lost.py`, test `test_mock_answer_failure_is_lost`: use `MockVideoAdapter` with `MockFailure(when="answer")`; assert exactly one billed mock job exists and the raised `VideoGatewayError.answer_lost is True`.
- [ ] `tests/gateways/test_answer_lost.py`, parametrized `test_http_submit_marks_lost_and_not_lost`: cover every exception/status listed above; assert only the lost set has `answer_lost is True`, all other cases `False`, and existing kind/message assertions still hold. Use `async with httpx2.AsyncClient(transport=httpx2.MockTransport(handler))` or existing gateway fixtures; close clients in the test/fixture.
- [ ] `frontend/tests/domain.test.ts` still passes, proving `frontend/src/domain.ts` agrees with the generated contract.
- [ ] `npm run typecheck --workspace frontend` passes with the regenerated `frontend/src/api/schema.ts` and fake studio shape.

**Verify:**
```bash
python -m pytest tests/domain tests/gateways -q
npm exec --workspace frontend -- vitest run tests/domain.test.ts
npm run typecheck --workspace frontend
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: A lost answer waits for a person
<!-- phase: 2 -->
<!-- targets: src/studio/worker/render_service.py, src/studio/graph/service.py, src/studio/domain/next_step.py, src/studio/api/views.py, contracts/**, frontend/src/api/schema.ts, tests/worker/test_render_service.py, tests/graph/scenes.py, tests/graph/test_takeover.py, tests/domain/test_next_step.py, tests/api/test_film.py, tests/e2e/test_four_paths.py -->
<!-- frozen: none -->

**Goal:** A non-key provider’s lost answer becomes `human_takeover` with `ANSWER_LOST` after the order is saved and waited on, while key-keeping providers and sure refusals keep retrying safely.

**Changes:**
- `src/studio/worker/render_service.py`:
  - Add module-level `ORDER_PATIENCE = timedelta(minutes=5)`.
  - In `_step`, for a job with `job.provider_job_id is None`:
    1. If `job.order_open` is `True`, do not submit. Compute `remaining = ORDER_PATIENCE - (now - job.updated_at)`. If `remaining > timedelta(0)`, return `remaining.total_seconds()` as the existing seconds-left numeric wake-up. At or after five minutes, call `_needs_a_person(job, RenderFailure(kind=RenderErrorKind.ANSWER_LOST, message="the order was sent but its answer was not saved within five minutes, so the clip may be ordered and paid already"))`; do not submit a replacement order; keep finished clips.
    2. Build the request as today. Only when `job.video_model.keeps_idempotency_key is False`, before calling `submit`, save the job with `order_open=True`, `provider_called=True`, and the existing `render_ordered` audit event via `RunStore.update_job`.
    3. Call `video.submit(await self._request(job))`. On `ProviderJob`, save `provider_job_id=<provider id>` and `order_open=False`.
  - On `VideoGatewayError as error`:
    - If `job.order_open is True` and `error.answer_lost is True` and `error.failure.kind` is transient, call `_needs_a_person(job, RenderFailure(kind=RenderErrorKind.ANSWER_LOST, message=f"{error.failure.message}, so the clip may be ordered and paid already"))`; no replacement order; keep finished clips.
    - Otherwise use the existing failure path, but always save `order_open=False`. Transient kinds still save `retry_with_same_idempotency_key` and queue; non-transient kinds still use the existing failure path.
  - `_needs_a_person(job, failure)` always saves `order_open=False` before saving the takeover.
- `src/studio/graph/service.py`:
  - Keep `RunService.take_over(self, run_id: str, scene_id: str, change: SceneChange, actor: str) -> None`.
  - Change only the empty-change guard: if `change.prompt is None and change.video_profile is None` and the scene’s saved failure kind is `RenderErrorKind.ANSWER_LOST`, proceed, creating a new script version and therefore a new idempotency key. For every other empty change, keep raising `NothingChanged(scene_id)`.
- `src/studio/api/views.py`:
  - Keep `ResumeScene` fields `prompt: Text | None = None` and `video_profile: Text | None = None`.
  - Remove the `_something_changes(self) -> Self` validator so an empty body reaches `RunService.take_over` and becomes 422 `nothing_changed` for non-`ANSWER_LOST` scenes.
- `src/studio/domain/next_step.py`:
  - For a waiting run whose scene failure is `ANSWER_LOST`, make the detail end with exactly: `Look for the clip in the provider’s account, then render the scene again, changed or as it is.`
  - Replace the old `Change the prompt or the model to go on.` ending only for that case.
- Regenerate contracts/schema after the API/domain change with `python -m studio.domain.contract`, `python -m studio.api.contract`, and `npm run types`; commit any diff.

**Definition of done:**
- [ ] `tests/worker/test_render_service.py`, test `test_lost_answer_from_non_key_provider_goes_to_person_once`: non-key model, `order_open=True`, submit raises transient `VideoGatewayError(answer_lost=True)`; assert one `human_takeover` with failure kind `ANSWER_LOST`, message ends with `, so the clip may be ordered and paid already`, `order_open is False`, no replacement order, finished clips unchanged, and the `RunStore.update_job` audit event exists.
- [ ] `tests/worker/test_render_service.py`, test `test_key_provider_lost_answer_retries_same_key`: key-keeping model, transient lost answer; assert `retry_with_same_idempotency_key`, same saved key, `order_open is False`, and the job is queued.
- [ ] `tests/worker/test_render_service.py`, test `test_non_key_provider_429_retries_without_lost`: non-key model, 429/`rate_limited` with `answer_lost=False`; assert retry under the same key, `order_open is False`, and no `ANSWER_LOST`.
- [ ] `tests/worker/test_render_service.py`, test `test_order_open_waits_then_person_no_second_submit`: save `order_open=True` with `updated_at` less than five minutes ago; assert `_step` returns seconds left and calls `submit` zero times. Set `updated_at` to five minutes ago; assert one `human_takeover`, `ANSWER_LOST`, `order_open=False`, and still zero submits.
- [ ] `tests/worker/test_render_service.py`, test `test_non_key_order_saved_before_submit`: non-key model with `order_open=False`; intercept the save before `submit`; assert `order_open=True`, `provider_called=True`, and the `render_ordered` event exists. On successful `ProviderJob`, assert `provider_job_id` set and `order_open=False`.
- [ ] `tests/graph/test_takeover.py`, test `test_answer_lost_resumes_unchanged_with_new_key`: scene failure `ANSWER_LOST`, `SceneChange(prompt=None, video_profile=None)`; assert success, new script version, new idempotency key, and no `NothingChanged`.
- [ ] `tests/graph/test_takeover.py` and `tests/api/test_film.py`, test `test_other_empty_change_is_422_nothing_changed`: non-`ANSWER_LOST` scene, send `{}` to the resume route; assert 422 and code `nothing_changed`; update the existing expectation row that previously expected `invalid_request`.
- [ ] `tests/domain/test_next_step.py`, test `test_answer_lost_wait_detail`: waiting run with an `ANSWER_LOST` scene; assert the detail ends with the exact new sentence.
- [ ] `tests/e2e/test_four_paths.py`: with a non-key film house, `[lost]` ends as `human_takeover` with three orders for three scenes and `answer_lost`; sending `{}` to the resume route orders that scene once more. With `[busy]`, it ends as `success`. Existing key-keeping scenarios stay unchanged.

**Verify:**
```bash
python -m pytest tests/worker/test_render_service.py tests/graph/test_takeover.py tests/domain/test_next_step.py tests/api/test_film.py tests/e2e/test_four_paths.py -q
npm run typecheck --workspace frontend
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Only known names
<!-- phase: 3 -->
<!-- targets: src/studio/settings.py, src/studio/api/access.py, src/studio/api/app.py, docker-compose.yml, deploy/helm/ai-video-studio/**, tests/api/conftest.py, tests/api/test_access.py, tests/store/test_settings.py, tests/test_compose.py, tests/deploy/test_chart.py -->
<!-- frozen: none -->

**Goal:** The API refuses unknown `Host` names with 421 `unknown_host` before handlers run, keeps health checks open, and both deployments derive the API and frontend host lists from one shared source.

**Changes:**
- `src/studio/settings.py`:
  - Add `def _allowed_hosts(value: object) -> tuple[str, ...]` using `NoDecode` and `BeforeValidator`.
  - Parse a string with `value.split()`, lower-case each item, and reject: an empty result, any item containing `"*"`, any item containing `"://"`, and any item with a port. A bracketed IPv6 literal such as `[::1]` is valid; `[::1]:8000`, `localhost:8000`, `http://localhost`, and `""` are invalid.
  - Add `Settings.allowed_hosts: Annotated[tuple[str, ...], NoDecode, BeforeValidator(_allowed_hosts)] = ("localhost", "127.0.0.1", "[::1]")`.
- `src/studio/api/access.py`:
  - Add:
    - `class KnownHostsOnly`
    - `def __init__(self, app: ASGIApp, hosts: tuple[str, ...]) -> None`
    - `async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None`
  - In `__call__`, if `scope["type"] != "http"` or `scope["path"] in {"/healthz", "/readyz"}`, pass through.
  - Read the `host` entry from `scope["headers"]` bytes, decode with `latin-1`, normalize by lower-casing, stripping one trailing dot, and removing the port: for `[...]`, keep through the closing `]`; otherwise split on the first `:`. Missing/empty host is rejected.
  - If the normalized host is not exactly one of `self.hosts`, send the existing `answer_with(421, "unknown_host", "unknown host")` response and one `logger.warning("unknown host %r", raw_host[:100])` line; do not call the wrapped app.
- `src/studio/api/app.py`:
  - Keep `create_app(container: Container) -> FastAPI`.
  - Add `app.add_middleware(KnownHostsOnly, hosts=container.settings.allowed_hosts)` as the last `add_middleware` call so it is asked first.
  - Keep `/healthz` and `/readyz` served by `_health_routes` and open to every `Host`.
- `tests/api/conftest.py`: construct `TestClient(create_app(container), base_url="http://localhost")`; never use the default `testserver`.
- `docker-compose.yml`:
  - Add one shared YAML anchor, e.g. `x-studio-hosts: &studio-hosts "localhost 127.0.0.1 [::1]"`.
  - Give the API service (the one built from `docker/studio.Dockerfile`) `STUDIO_ALLOWED_HOSTS: *studio-hosts`.
  - Give the frontend service (the one built from `docker/frontend.Dockerfile`) `STUDIO_HOSTS: *studio-hosts`.
- `deploy/helm/ai-video-studio/**`:
  - Add helper `studio.hosts` that starts from `.Values.frontend.hosts` and appends `.Values.ingress.host` when `.Values.ingress.enabled` and the host is non-empty; join with spaces.
  - Set the frontend env `STUDIO_HOSTS` to `{{ include "studio.hosts" . | quote }}`.
  - Set the API env `STUDIO_ALLOWED_HOSTS` to the same include.

**Definition of done:**
- [ ] `tests/store/test_settings.py`, test `test_allowed_hosts_default`: with `STUDIO_ALLOWED_HOSTS` unset, assert `Settings().allowed_hosts == ("localhost", "127.0.0.1", "[::1]")`.
- [ ] `tests/store/test_settings.py`, test `test_allowed_hosts_parses_and_normalizes`: set `STUDIO_ALLOWED_HOSTS="LOCALHOST example.test [::1]"`; assert lower-case tuple without ports.
- [ ] `tests/store/test_settings.py`, parametrized `test_allowed_hosts_rejects_invalid`: cover `""`, `"localhost:8000"`, `"http://localhost"`, `"*"`; assert `ValidationError` at `Settings()` construction.
- [ ] `tests/api/test_access.py`, test `test_foreign_empty_and_lookalike_hosts_are_421`: create clients with `base_url="http://foreign.test"`, an empty/foreign host header, and `http://localhost.evil.test`; call a non-health route; assert `421`, JSON code `unknown_host`, and the store has no new run. Add a `caplog` assertion that one line contains `%r` output and at most 100 characters of the rejected name.
- [ ] `tests/api/test_access.py`, parametrized `test_known_host_forms_accepted`: with default settings, call a harmless route using `base_url` or `Host` values `LOCALHOST`, `localhost:8000`, `localhost.`, `[::1]`, `[::1]:8000`; assert not 421.
- [ ] `tests/api/test_access.py`, test `test_health_is_open_to_every_host`: call `/healthz` and `/readyz` with `foreign.test`, empty host, and look-alike host; assert the health response is returned and not 421.
- [ ] `tests/api/conftest.py` change is proven by existing API tests continuing to run with `localhost` as the request host.
- [ ] `tests/test_compose.py`, test `test_compose_shares_host_anchor`: parse `docker-compose.yml`; assert the API `STUDIO_ALLOWED_HOSTS` and frontend `STUDIO_HOSTS` resolve to the same anchor value.
- [ ] `tests/deploy/test_chart.py`, test `test_helm_hosts_helper_feeds_both_services`: render the chart with Ingress enabled; assert the frontend `STUDIO_HOSTS` and API `STUDIO_ALLOWED_HOSTS` values equal `studio.hosts` from `frontend.hosts` plus `ingress.host`.

**Verify:**
```bash
python -m pytest tests/api/test_access.py tests/api/test_film.py tests/store/test_settings.py tests/test_compose.py tests/deploy/test_chart.py -q
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Promise only what is kept
<!-- phase: 4 -->
<!-- targets: frontend/src/parts/scene-row.tsx, frontend/tests/film.test.tsx, README.md, docs/design.md -->
<!-- frozen: none -->

**Goal:** The frontend and docs say “not billed twice” only when the provider keeps idempotency keys, and an unchanged lost-answer scene sends `{"prompt": null, "video_profile": null}`.

**Changes:**
- `frontend/src/parts/scene-row.tsx`:
  - Keep `export function SceneRow({ runId, placed }: Props)`.
  - For the retry note, render `under the same key, so it isn’t billed twice` only when `job.video_model.keeps_idempotency_key` is `true`; otherwise render exactly `under the same key` with no “isn’t billed twice” text.
  - For a scene whose failure kind is `answer_lost`, render exactly: `Look in the provider’s account first. If the clip isn’t there, render the scene again, changed or as it is. The clips that are finished stay as they are.`
  - For the resume action, when the prompt and video profile have not changed, send `{"prompt": null, "video_profile": null}`; when one changed, send that value and `null` for the unchanged field.
- `README.md` and `docs/design.md`:
  - Replace `retries that never pay twice` with `retries that don't pay twice`.
  - In their tables, state that a busy provider is asked again under the same key; a lost answer is asked again under the same key only when the provider keeps the key; otherwise it goes to `human_takeover`.

**Definition of done:**
- [ ] `frontend/tests/film.test.tsx`, test `test_retry_note_promises_no_double_bill_when_key_kept`: render `SceneRow` with `makeJob(..., { video_model: { ...MODEL, keeps_idempotency_key: true } })`; assert `under the same key, so it isn’t billed twice` is shown.
- [ ] `frontend/tests/film.test.tsx`, test `test_retry_note_has_no_double_bill_promise_without_key`: render with `keeps_idempotency_key: false`; assert `under the same key` is shown and `queryByText(/isn’t billed twice/)` is `null`.
- [ ] `frontend/tests/film.test.tsx`, test `test_answer_lost_scene_shows_person_message_and_resumes_unchanged`: render an `answer_lost` scene; assert the exact lost-answer message; click resume without editing; assert the captured request body equals `{"prompt": null, "video_profile": null}`. Use `fakeStudio` and the existing `Call` body capture; testing-library cleanup is automatic.
- [ ] `README.md` and `docs/design.md` contain `retries that don't pay twice`, contain `human_takeover`, and no longer contain `retries that never pay twice`.

**Verify:**
```bash
npm exec --workspace frontend -- vitest run tests/film.test.tsx
npm run typecheck --workspace frontend
for f in README.md docs/design.md; do
  grep -Fq "retries that don't pay twice" "$f"
  grep -Fq "human_takeover" "$f"
done
test -z "$(grep -F "retries that never pay twice" README.md docs/design.md || true)"
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Generated contract drift: Phase 1’s generators plus `frontend/tests/domain.test.ts` and type-check catch a hand-edited or stale schema.
- Middleware order: adding `KnownHostsOnly` anywhere but last would let handlers run before the Host check; Phase 3’s “no new run” assertions catch it.
- Host normalization edge cases: Phase 3 tests cover case, port, trailing dot, IPv4, and bracketed IPv6; invalid settings are rejected at startup.
- Worker race after `order_open=True`: Phase 2’s “dies after order” test proves a second worker waits and does not submit twice.
- Existing tests changed too broadly: Phase 2 updates only the empty-resume expectation and non-key e2e paths; final verification reruns every phase and the whole suite.
- Frontend wording and null body: Phase 4’s two note tests and captured resume body catch both the promise and empty-change bugs.

## Open questions
- The supplied facts do not name the exact module files under `src/studio/domain/**` and `src/studio/gateways/**` for `RenderErrorKind`, `VideoModelConfig`, `RenderJob`, `VideoGatewayError`, `MockVideoAdapter`, or the catalog YAML. Assumption: keep them in their existing defining modules/files inside those target globs; do not invent new modules.
- The resume route’s success response status and shape are not stated. Assumption: unchanged from the existing route; only empty-change acceptance for `ANSWER_LOST` changes.
- The exact `<why>` text before `, so the clip may be ordered and paid already` is not specified. Assumption: use the existing failure message; for the five-minute wait timeout use `the order was sent but its answer was not saved within five minutes`.
- Docker Compose service names are not quoted in the supplied facts. Assumption: target the API service built from `docker/studio.Dockerfile` and the frontend service built from `docker/frontend.Dockerfile`, keeping their existing names.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/017-never-pay-twice-for-a-litellm/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/017-never-pay-twice-for-a-litellm`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

