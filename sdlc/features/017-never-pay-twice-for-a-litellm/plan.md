<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/never-pay-twice.md#rules-for-this-repair,docs/never-pay-twice.md#facts-the-plan-must-not-guess,docs/never-pay-twice.md#phase-1,docs/never-pay-twice.md#phase-2,docs/never-pay-twice.md#phase-3,docs/never-pay-twice.md#phase-4@d7d4745 -->
## Approach
The smallest satisfying change is to add the lost-answer and order-open facts to the domain and adapters, make the worker wait on `order_open` and use the existing `human_takeover` path when a lost answer may already have cost money, allow an empty resume only for `ANSWER_LOST`, add a configured Host allow-list middleware open only on health routes, and condition the frontend/documentation “not billed twice” promise on `keeps_idempotency_key`.

## Coverage
| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| The lost-answer vocabulary and state are in the contract: `RenderErrorKind.ANSWER_LOST`, `keeps_idempotency_key` and `order_open` default false, old saved rows still read without them, generated contracts/schema and the frontend enum agree, and saved idempotency keys never change. | 1, 2, 3, 4, 5, 20 | 1 |
| A lost answer from a provider that does not keep idempotency keys ends in the existing `human_takeover` with `ANSWER_LOST`, saved by `RunStore.update_job` with its audit event, with no replacement order and finished clips kept; a provider that keeps keys or surely refused the order is retried under the same key. | 6, 7, 8, 9, 12, 14, 15, 16, 17, 18, 19, 20, 38 | 1–2 |
| An order whose answer is not saved waits up to five minutes for another worker, then goes to a person; `order_open` is saved before submitting only for providers that do not keep keys and cleared on an answer or failure; a scene with `ANSWER_LOST` can resume unchanged with a new script version and key, while any other empty change is 422 `nothing_changed`. | 10, 11, 12, 13, 21, 22, 23, 38 | 2 |
| Unknown Host names are refused with 421 `unknown_host` before any handler records or enqueues work; `/healthz` and `/readyz` answer every name; configured names accept case, port, trailing dot and IPv6 forms, and invalid `allowed_hosts` values are refused at start. | 24, 25, 26, 27, 28, 29, 30, 31, 32 | 3 |
| The “not billed twice” note appears only when `job.video_model.keeps_idempotency_key`; otherwise it says only “under the same key”, and the frontend lost-answer message, empty-change send, README and design wording match. | 33, 34, 35, 36, 37 | 4 |
| The existing tests still pass. | 39 | 1–4 |

## Phase 1: What is known about an order
<!-- phase: 1 -->
<!-- targets: src/studio/domain/**, src/studio/gateways/**, contracts/domain.schema.json, contracts/openapi.json, docs/policy.md, frontend/src/api/schema.ts, frontend/src/domain.ts, frontend/tests/fake-studio.ts, tests/builders.py, tests/fixtures/opa/input.json, tests/domain/test_enums.py, tests/domain/test_idempotency.py, tests/domain/test_catalog_flags.py, tests/domain/test_saved_rows.py, tests/gateways/test_video_errors.py -->
<!-- frozen: frontend/src/domain.test.ts, tests/domain/test_render.py, tests/policy/** -->

**Goal:** The domain, adapters, generated contracts, frontend enum and fixtures all agree about `answer_lost`, `keeps_idempotency_key`, and `order_open`, while saved idempotency keys stay unchanged.

**Changes:**
- `src/studio/domain/` existing module that defines `RenderErrorKind`: add `ANSWER_LOST = "answer_lost"` as the last enum member; do not add it to any transient-kind set.
- `src/studio/domain/render.py`:
  - Add `keeps_idempotency_key: bool = False` to `VideoModelConfig`.
  - Keep `idempotency_key(run_id: str, script_version: int, scene_id: str, video_model: VideoModelConfig) -> str` as the key function; compute it from `video_model.model_dump(mode="json", exclude={"keeps_idempotency_key"})` so the flag is not part of the digest.
  - Add `order_open: bool = False` to `RenderJob`.
- `src/studio/gateways/catalog.py`: add `keeps_idempotency_key: bool = False` to `AnyVideo`; `config(self) -> VideoModelConfig` copies the flag into `VideoModelConfig`.
- The catalog YAML loaded by `load_catalog` (existing file under `src/studio/gateways/`): set `keeps_idempotency_key: true` only for `mock`; add a comment that absence means `false` and that `litellm` does not declare it.
- `src/studio/gateways/` existing module defining `VideoGatewayError`: constructor becomes `def __init__(self, failure: RenderFailure, *, answer_lost: bool = False) -> None`; store `self.answer_lost = answer_lost`.
- `src/studio/gateways/http_video.py`:
  - Change `_error(self, kind: RenderErrorKind, told: str, lost: bool = False) -> VideoGatewayError`.
  - In `_asking`, pass `lost=True` for `ReadTimeout`, `WriteTimeout`, `DecodingError`, and every `TransportError` except `ConnectError`; pass `lost=False` for `ConnectError`, `ConnectTimeout`, and `PoolTimeout`; check not-lost cases first.
  - In `_refusal`, pass `lost=True` for 408 and every 5xx; pass `lost=False` for 429 and other 4xx.
  - In `_ask`, pass `lost=True` when a 2xx answer is not a job.
  - Keep every existing kind and message unchanged.
- `src/studio/gateways/` existing module defining `MockVideoAdapter`: for `MockFailure(when="answer")`, create and bill the mock job once, then raise `VideoGatewayError(failure, answer_lost=True)`.
- `src/studio/gateways/litellm_video.py`: update only the relevant docstrings so one bill is promised only for a provider that keeps idempotency keys.
- Generated files: run `python -m studio.domain.contract`, `python -m studio.api.contract`, and `npm run types`; do not hand-edit `contracts/domain.schema.json`, `contracts/openapi.json`, or `frontend/src/api/schema.ts`.
- `frontend/src/domain.ts`: add `"answer_lost"` as the last value in `RENDER_ERROR_KINDS`.
- `frontend/tests/fake-studio.ts`: set `keeps_idempotency_key: true` in the fake `MODEL`; make `makeJob(scene, status, more = {})` default `order_open: false` before spreading `...more`.
- `tests/builders.py`: `make_video_model` sets `keeps_idempotency_key=True`.
- `tests/fixtures/opa/input.json` and `docs/policy.md`: their example `video_model` includes `keeps_idempotency_key: true`.

**Definition of done:**
- [ ] `tests/domain/test_enums.py`, test `test_answer_lost_is_last_and_not_transient`: assert `list(RenderErrorKind)[-1] is RenderErrorKind.ANSWER_LOST` and `RenderErrorKind.ANSWER_LOST.value == "answer_lost"` proves spec behaviour 1.
- [ ] `tests/domain/test_saved_rows.py`, test `test_old_rows_default_new_flags_false`: take a valid `VideoModelConfig` dump, remove `keeps_idempotency_key`, `model_validate` it and assert the flag is `False`; take a `plan_render(...)` job dump, remove `order_open`, `RenderJob.model_validate` it and assert `order_open is False`.
- [ ] `tests/domain/test_idempotency.py`, test `test_keeps_idempotency_key_does_not_change_key`: build two `VideoModelConfig` values identical except `keeps_idempotency_key`, assert `idempotency_key("run-1", 3, "s01", with_flag)` equals `idempotency_key("run-1", 3, "s01", without_flag)`.
- [ ] `tests/domain/test_catalog_flags.py`, test `test_mock_keeps_key_and_others_do_not`: `load_catalog()`; assert `catalog.video_profile("mock").config().keeps_idempotency_key is True`; for every other video profile, including `litellm`, assert it is `False`.
- [ ] `tests/gateways/test_video_errors.py`, test `test_mock_answer_failure_is_lost`: use the existing `MockVideoAdapter` fixture with `MockFailure(when="answer")`; call `await adapter.submit(request)` inside `pytest.raises(VideoGatewayError)`; assert `error.answer_lost is True` and the mock ledger shows exactly one created and billed job.
- [ ] `tests/gateways/test_video_errors.py`, test `test_http_lost_classification`: use the existing `httpx2` test transport/fixture; parameterize lost cases (`ReadTimeout`, `WriteTimeout`, `ConnectError` is not lost, non-connect `TransportError`, `DecodingError`, 2xx non-job, 408, 500, 503) and not-lost cases (`ConnectError`, `ConnectTimeout`, `PoolTimeout`, 429, 400, 404); assert `error.answer_lost` matches, and existing kind/message remain unchanged. Close async clients in the fixture teardown with `await client.aclose()`.
- [ ] `frontend/src/domain.test.ts` (existing, frozen) proves `RENDER_ERROR_KINDS` agrees with the generated contract; it must pass unchanged.
- [ ] Generated-file check: the three generator commands above have been run and leave no uncommitted manual edits in `contracts/domain.schema.json`, `contracts/openapi.json`, or `frontend/src/api/schema.ts`.

**Verify:**
```bash
python -m pytest tests/domain tests/gateways tests/policy -q && npm exec --workspace frontend -- vitest run src/domain.test.ts && npm run typecheck --workspace frontend
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: A lost answer waits for a person
<!-- phase: 2 -->
<!-- targets: src/studio/worker/render_service.py, src/studio/graph/service.py, src/studio/domain/next_step.py, src/studio/api/views.py, contracts/domain.schema.json, contracts/openapi.json, frontend/src/api/schema.ts, tests/worker/test_render_service.py, tests/graph/scenes.py, tests/graph/test_takeover.py, tests/domain/test_next_step.py, tests/api/test_film.py, tests/e2e/film_house.py, tests/e2e/test_four_paths.py -->
<!-- frozen: tests/domain/test_render.py, tests/domain/test_enums.py, tests/gateways/test_video_errors.py -->

**Goal:** A lost order waits five minutes, then reaches the existing `human_takeover` with `ANSWER_LOST` and no second order, while providers that keep keys or surely refuse are retried under the same key; `ANSWER_LOST` scenes can be resumed unchanged.

**Changes:**
- `src/studio/worker/render_service.py`:
  - Add module constant `ORDER_PATIENCE = timedelta(minutes=5)`.
  - In `_step`, when `job.provider_job_id is None` and `job.order_open` is true: compute the elapsed time from `job.updated_at`; before `ORDER_PATIENCE`, return the positive seconds left in the existing wait return slot and call no gateway. At or after `ORDER_PATIENCE`, call `_needs_a_person` with `RenderFailure(kind=RenderErrorKind.ANSWER_LOST, message="the order was sent but its answer was not saved within five minutes, so the clip may be ordered and paid already")`, save `order_open=False`, submit no order, keep finished clips, and rely on `RunStore.update_job` for the audit event.
  - When `job.provider_job_id is None` and `job.order_open` is false: build the existing request; only when `job.video_model.keeps_idempotency_key is False`, first save the job with `order_open=True`, `provider_called=True`, and the existing `render_ordered` save path, then submit. When the provider keeps keys, do not pre-save `order_open=True`.
  - On `ProviderJob` returned by `submit`, save the provider id and `order_open=False`.
  - On `VideoGatewayError`: if `job.order_open` and `error.answer_lost` and the error kind is transient, call `_needs_a_person(job, RenderFailure(kind=RenderErrorKind.ANSWER_LOST, message=f"{error.failure.message}, so the clip may be ordered and paid already"))`; if `error.failure.message` is empty, use `"the answer was lost, so the clip may be ordered and paid already"`. Otherwise use the existing failure path, with `order_open=False`.
  - `_needs_a_person` always saves `order_open=False`; `_failed` also saves `order_open=False`.
- `src/studio/graph/service.py`: keep `RunService.take_over(self, run_id: str, scene_id: str, change: SceneChange, actor: str) -> None`; replace the unconditional empty-change `NothingChanged` check with: raise `NothingChanged` only when `change.prompt is None`, `change.video_model is None`, and the scene’s latest job failure kind is not `RenderErrorKind.ANSWER_LOST`. For `ANSWER_LOST`, continue the existing takeover path, using the scene’s current prompt/model when the change is empty, producing a new script version and therefore a new idempotency key.
- `src/studio/api/views.py`: keep `ResumeScene` fields `prompt: Text | None = None` and `video_profile: Text | None = None`; remove `_something_changes(self) -> Self`.
- `src/studio/domain/next_step.py`: keep `next_step(run: FilmRun, jobs: Sequence[RenderJob]) -> NextStep`; for a waiting run whose scene failure is `ANSWER_LOST`, make the detail end with exactly `"Look for the clip in the provider's account, then render the scene again, changed or as it is."` instead of `"Change the prompt or the model to go on."`
- Generated files: run `python -m studio.domain.contract`, `python -m studio.api.contract`, and `npm run types` after the `views.py` change; do not hand-edit generated files.
- `tests/graph/scenes.py`: add a helper that produces a scene whose latest job failure is `RenderFailure(kind=RenderErrorKind.ANSWER_LOST, message="lost")`, reusing the existing scene builders.
- `tests/e2e/film_house.py`: let the fake house carry `VideoModelConfig(keeps_idempotency_key=False)` for the non-key scenarios; keep the existing tests’ default key-keeping house unchanged.

**Definition of done:**
- [ ] `tests/worker/test_render_service.py`, test `test_lost_answer_without_key_provider_takes_over_and_keeps_finished_clips`: model has `keeps_idempotency_key=False`; submit raises `VideoGatewayError(RenderFailure(kind=RenderErrorKind.TIMEOUT, message="the provider timed out"), answer_lost=True)`; assert saved status is `JobStatus.HUMAN_TAKEOVER`, failure kind is `RenderErrorKind.ANSWER_LOST`, failure message is `"the provider timed out, so the clip may be ordered and paid already"`, `order_open is False`, `submit` was called once, finished clip rows are unchanged, and the `RunStore.update_job` audit event exists.
- [ ] `tests/worker/test_render_service.py`, test `test_order_open_waits_then_takes_over_without_second_order`: job has `provider_job_id=None`, `order_open=True`, `updated_at=now - ORDER_PATIENCE + timedelta(minutes=1)`; assert `_step` returns positive seconds and `submit` was not called. Then set `updated_at=now - ORDER_PATIENCE - timedelta(seconds=1)`; assert `human_takeover`, `ANSWER_LOST`, `order_open=False`, `submit` still not called, finished clips kept, and audit event written.
- [ ] `tests/worker/test_render_service.py`, test `test_order_open_saved_before_submit_only_without_key_provider`: use a gateway callback that inspects the stored job during `submit`. With `keeps_idempotency_key=False`, assert the stored job already has `order_open=True`, `provider_called=True`, and the existing `render_ordered` save; with `keeps_idempotency_key=True`, assert that pre-submit save did not occur.
- [ ] `tests/worker/test_render_service.py`, test `test_provider_answer_clears_order_open`: submit returns a `ProviderJob`; assert saved `provider_job_id` is set and `order_open is False`.
- [ ] `tests/worker/test_render_service.py`, test `test_busy_refusal_retries_same_key_and_clears_order_open`: model does not keep keys; submit raises `VideoGatewayError(RenderFailure(kind=RenderErrorKind.RATE_LIMITED, message="busy"), answer_lost=False)`; assert saved status is `JobStatus.RETRY_SCHEDULED`/`retry_with_same_idempotency_key`, `order_open is False`, the idempotency key is unchanged, and submit was called once.
- [ ] `tests/worker/test_render_service.py`, test `test_key_provider_lost_answer_retries_same_key`: model keeps keys; submit raises transient `VideoGatewayError(..., answer_lost=True)`; assert retry under the same key and `order_open is False`.
- [ ] `tests/worker/test_render_service.py`, test `test_non_lost_non_transient_without_key_uses_existing_failure_and_clears_order_open`: submit raises `VideoGatewayError(RenderFailure(kind=RenderErrorKind.PROVIDER_REJECTED, message="no"), answer_lost=False)`; assert the existing failure path is used, `order_open is False`, and failure kind is not `ANSWER_LOST`.
- [ ] `tests/graph/test_takeover.py`, test `test_answer_lost_scene_resumes_empty_change_with_new_version_and_key`: build an `ANSWER_LOST` scene; call `RunService.take_over(..., SceneChange(prompt=None, video_model=None), actor)`; assert no `NothingChanged`, script version increments, new idempotency key differs from the old key, and the scene prompt/model are unchanged.
- [ ] `tests/api/test_film.py`, test `test_empty_resume_for_other_failure_is_nothing_changed`: POST `{}` to the resume route for a scene whose failure is not `ANSWER_LOST`; assert 422 and response JSON code `nothing_changed`. Change the existing row that expected `invalid_request`.
- [ ] `tests/api/test_film.py`, test `test_empty_resume_for_answer_lost_succeeds`: POST `{}` to the resume route for an `ANSWER_LOST` scene; assert the existing success status for the route, and assert a new script version and new key are observable through the store.
- [ ] `tests/domain/test_next_step.py`, test `test_answer_lost_waiting_detail`: waiting run with an `ANSWER_LOST` scene; assert `detail.endswith("Look for the clip in the provider's account, then render the scene again, changed or as it is.")` and does not contain `"Change the prompt or the model to go on."`.
- [ ] `tests/e2e/test_four_paths.py`, test `test_non_key_provider_lost_path`: `[lost]` with a house whose `VideoModelConfig.keeps_idempotency_key=False`; assert run ends `human_takeover`, exactly three orders for three scenes, latest failure kind `answer_lost`; POST `{}` to the resume route and assert that scene is ordered once more. Also add `test_non_key_provider_busy_path`: `[busy]` with the non-key house ends `success`. Tear down the house through the existing e2e fixture.

**Verify:**
```bash
python -m pytest tests/worker/test_render_service.py tests/graph/test_takeover.py tests/domain/test_next_step.py tests/api/test_film.py tests/e2e/test_four_paths.py -q && npm run typecheck --workspace frontend
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Only known names
<!-- phase: 3 -->
<!-- targets: src/studio/settings.py, src/studio/api/access.py, src/studio/api/app.py, docker-compose.yml, deploy/helm/ai-video-studio/**, tests/api/conftest.py, tests/api/test_access.py, tests/store/test_settings.py, tests/test_compose.py, tests/deploy/test_chart.py -->
<!-- frozen: tests/api/test_film.py, tests/worker/test_render_service.py, tests/graph/test_takeover.py, tests/domain/test_next_step.py -->

**Goal:** Unknown `Host` names are refused with 421 `unknown_host` before any run write, health routes stay open, and configured host forms are accepted.

**Changes:**
- `src/studio/settings.py`: add `allowed_hosts: tuple[str, ...] = ("localhost", "127.0.0.1", "[::1]")`. Read `STUDIO_ALLOWED_HOSTS` as space-separated text with `NoDecode` and `BeforeValidator`, not JSON. Example exact helpers:
  ```python
  def _split_allowed_hosts(value: object) -> object:
      if isinstance(value, str):
          return tuple(part.lower() for part in value.split())
      return value

  AllowedHosts = Annotated[tuple[str, ...], NoDecode, BeforeValidator(_split_allowed_hosts)]
  ```
  Add a `field_validator("allowed_hosts")` that rejects an empty tuple, any empty item, any item containing `"://"` or `"*"`, any item with a port, and invalid bracketed IPv6. For bracketed IPv6, parse `host[1:-1]` with `ipaddress.IPv6Address`; for non-bracketed hosts, reject any `":"`.
- `src/studio/api/access.py`: add `class KnownHostsOnly` with `def __init__(self, app: ASGIApp, hosts: tuple[str, ...]) -> None` and `async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None`.
  - Pass through non-HTTP scopes and paths `/healthz` and `/readyz`.
  - Read the first `Host` header from `scope["headers"]`; decode with latin-1; strip whitespace.
  - Normalize the request host by removing a bracketed IPv6 port (`[::1]:8000` to `[::1]`), removing a non-bracketed port, removing one trailing dot, and lower-casing. Compare only against configured hosts normalized the same way.
  - On no host or no exact match: write exactly one warning via module logger using `logger.warning("unknown host %r", shown)` where `shown = host[:100]`, then build the error response with the existing `answer_with(421, "unknown_host", "unknown host")` helper and await it as an ASGI app. Do not write any run, job, or audit event.
- `src/studio/api/app.py`: in `create_app(container: Container) -> FastAPI`, add `KnownHostsOnly` as the last middleware added, so it is asked first. Pass the configured `allowed_hosts` tuple from the existing settings access already available to `create_app`. Keep `/healthz` and `/readyz` reachable for every `Host`.
- `docker-compose.yml`: add one shared YAML anchor, for example `x-studio-hosts: &studio-hosts "localhost 127.0.0.1 [::1]"`; set the API environment `STUDIO_ALLOWED_HOSTS: *studio-hosts` and the frontend environment `STUDIO_HOSTS: *studio-hosts`.
- `deploy/helm/ai-video-studio/**`: add helper `studio.hosts` that starts from `frontend.hosts` and appends `ingress.host` when the Ingress is enabled, then joins with spaces. Use it for the frontend’s `STUDIO_HOSTS` and the API’s `STUDIO_ALLOWED_HOSTS`.
- `tests/api/conftest.py`: construct the API test client with `TestClient(create_app(container), base_url="http://localhost")`; `testserver` is never the default.

**Definition of done:**
- [ ] `tests/store/test_settings.py`, test `test_allowed_hosts_default`: with `STUDIO_ALLOWED_HOSTS` unset, `Settings().allowed_hosts == ("localhost", "127.0.0.1", "[::1]")`.
- [ ] `tests/store/test_settings.py`, test `test_allowed_hosts_space_separated_lowercase_without_ports`: set `STUDIO_ALLOWED_HOSTS="Example.COM [::1] 127.0.0.1"`; assert the tuple is lower-case and contains no ports.
- [ ] `tests/store/test_settings.py`, test `test_invalid_allowed_hosts_refused_at_start`: parameterize `""`, `"localhost:8000"`, `"http://localhost"`, and `"*"`; assert `Settings()` raises `pydantic.ValidationError`.
- [ ] `tests/api/test_access.py`, test `test_foreign_empty_and_lookalike_hosts_are_refused`: with the localhost-based client, send a write request to `/api/runs` with `Host: evil.test`, `Host: ""`, and `Host: localhost.evil`; assert 421, JSON code `unknown_host`, no run stored, and with `caplog` exactly one warning containing the `repr` of at most 100 characters of the rejected name.
- [ ] `tests/api/test_access.py`, test `test_health_open_to_any_host`: for each rejected host above, GET `/healthz` and `/readyz`; assert not 421 and the normal health response.
- [ ] `tests/api/test_access.py`, test `test_configured_host_forms_are_not_refused`: for `LOCALHOST`, `localhost:8000`, `localhost.`, `[::1]`, and `[::1]:8000`, GET `/api/models`; assert status is not 421 and ideally 200.
- [ ] `tests/test_compose.py`, test `test_compose_shares_host_anchor`: parse `docker-compose.yml` with YAML; assert the anchor exists and the API `STUDIO_ALLOWED_HOSTS` value equals the frontend `STUDIO_HOSTS` value.
- [ ] `tests/deploy/test_chart.py`, test `test_ingress_enabled_hosts_match`: render the Helm chart with Ingress enabled, `frontend.hosts=["film.example"]`, and `ingress.host="studio.example"`; assert frontend `STUDIO_HOSTS` and API `STUDIO_ALLOWED_HOSTS` both equal `studio.hosts` output and include both names.

**Verify:**
```bash
python -m pytest tests/api/test_access.py tests/store/test_settings.py tests/test_compose.py tests/deploy/test_chart.py -q
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Promise only what is kept
<!-- phase: 4 -->
<!-- targets: frontend/src/parts/scene-row.tsx, frontend/tests/film.test.tsx, README.md, docs/design.md -->
<!-- frozen: frontend/src/domain.ts, frontend/src/api/schema.ts, tests/domain/test_render.py -->

**Goal:** The scene row and docs promise “not billed twice” only when the provider keeps idempotency keys, and an unchanged `ANSWER_LOST` resume sends explicit null fields.

**Changes:**
- `frontend/src/parts/scene-row.tsx`: keep `export function SceneRow({ runId, placed }: Props)`.
  - For a retry note, when `job.video_model.keeps_idempotency_key` is true, render exactly `"under the same key, so it isn't billed twice"`; when false, render exactly `"under the same key"` with no “billed twice” promise.
  - For a scene whose failure kind is `answer_lost`, render exactly `"Look in the provider's account first. If the clip isn't there, render the scene again, changed or as it is. The clips that are finished stay as they are."`
  - For the resume button with no changed prompt or profile, send the body `{"prompt": null, "video_profile": null}`; always include both keys, using `null` for an unchanged field.
- `README.md` and `docs/design.md`: replace `"retries that never pay twice"` with `"retries that don't pay twice"`. Update the outcome tables to say: a busy provider is asked again under the same key; a lost answer is asked again under the same key only when the provider keeps the key, and otherwise goes to `human_takeover`. Use the straight apostrophe `'`.

**Definition of done:**
- [ ] `frontend/tests/film.test.tsx`, test `test_retry_note_promises_only_with_key`: render a row with a retry state and `video_model.keeps_idempotency_key: true`; assert it contains `"under the same key, so it isn't billed twice"`. Render the same row with the flag false; assert it contains `"under the same key"` and does not contain `"isn't billed twice"`.
- [ ] `frontend/tests/film.test.tsx`, test `test_answer_lost_message_and_empty_resume_body`: render a scene with failure kind `answer_lost`; assert the exact lost-answer message from the Changes block; click resume without editing; assert the intercepted fake studio call body deep-equals `{"prompt": null, "video_profile": null}`.
- [ ] Observable documentation check: `test -z "$(rg -n 'retries that never pay twice' README.md docs/design.md || true)"` succeeds, and `rg -n "retries that don't pay twice" README.md docs/design.md` finds both files.

**Verify:**
```bash
npm exec --workspace frontend -- vitest run tests/film.test.tsx && npm run typecheck --workspace frontend
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Contract/frontend drift after adding enum and fields is caught by `frontend/src/domain.test.ts`, `npm run typecheck --workspace frontend`, and the generated-file checks in Phase 1.
- HTTP exception classification may accidentally mark a safe refusal as lost; Phase 1’s parameterized `tests/gateways/test_video_errors.py` asserts both lost and not-lost cases while preserving existing kinds/messages.
- Worker `order_open` ordering or timing may double-submit; Phase 2’s pre-submit callback test and order-open wait test fail on a second `submit`.
- Empty resume handling may regress non-`ANSWER_LOST` scenes; Phase 2’s API test asserts 422 `nothing_changed`, and Phase 4’s frontend test asserts the explicit null body.
- Host normalization may reject valid IPv6/port/trailing-dot forms or let look-alikes through; Phase 3’s `tests/api/test_access.py` covers both accepted and rejected forms.
- Helm and Compose can drift from the API setting; Phase 3’s chart and Compose tests render/parse both and compare the shared host list.
- Wording tests may fail on curly apostrophes; Phase 4 requires the straight apostrophe `'` exactly as the existing frontend tests expect.

## Open questions
- The exact module filenames under `src/studio/domain/**` and `src/studio/gateways/**`, and the catalog YAML path, are not shown in the supplied facts. Assumption: the existing defining modules and default catalog file under those globs are used; exported names in the plan are exact.
- `_step`’s existing wait return type and the exact `RunStore.update_job` call signature are not shown. Assumption: keep both unchanged and use the existing wait return slot and update/audit path.
- The timeout takeover message for an `order_open` job after five minutes is not specified. Assumption: use `"the order was sent but its answer was not saved within five minutes, so the clip may be ordered and paid already"`; the spec requires the kind `ANSWER_LOST`, not a specific timeout message.
- Individual Helm deployment/helper filenames are not listed. Assumption: implement `studio.hosts` and the two environment values in the existing chart templates under `deploy/helm/ai-video-studio/**`.
- The frontend’s exact `STUDIO_HOSTS` separator is not shown. Assumption: use the same space-separated host list as the API because the approved design says one shared host list through one YAML anchor.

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

