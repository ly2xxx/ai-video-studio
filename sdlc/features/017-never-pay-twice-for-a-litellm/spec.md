<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/never-pay-twice.md#rules-for-this-repair,docs/never-pay-twice.md#facts-the-plan-must-not-guess,docs/never-pay-twice.md#phase-1,docs/never-pay-twice.md#phase-2,docs/never-pay-twice.md#phase-3,docs/never-pay-twice.md#phase-4@e957995 -->
## Summary
The studio will stop treating every lost clip answer as safe to retry: it retries automatically only when the provider keeps idempotency keys or surely refused the order, and otherwise uses the existing `human_takeover` state for a person. The API will also refuse unknown `Host` names with 421 `unknown_host`, while keeping health checks reachable and validating configured hosts at startup. Frontend and documentation wording will promise “not billed twice” only where the provider keeps keys.

## Behaviour
1. Given the generated domain contract, `frontend/src/domain.ts`, and `frontend/src/api/schema.ts`, when compared, then `RenderErrorKind` contains `answer_lost` as its last value and the frontend `RENDER_ERROR_KINDS` list agrees.
2. Given a saved row from before this change that lacks `keeps_idempotency_key` and `order_open`, when it is read into `VideoModelConfig` and `RenderJob`, then both fields default to `false`.
3. Given two `VideoModelConfig` values identical except for `keeps_idempotency_key`, when `idempotency_key()` is computed for each, then the keys are equal and the flag is not part of the key.
4. Given any `AnyVideo` profile, when `config()` is called, then the returned `VideoModelConfig.keeps_idempotency_key` copies the profile value and defaults to `false` unless declared.
5. Given the default catalog, when video profiles are loaded, then `mock` has `keeps_idempotency_key=true` and every other profile, including `litellm`, has it `false` unless explicitly declared.
6. Given `VideoGatewayError(failure)` without an explicit flag, when `answer_lost` is read, then it is `false`; given `VideoGatewayError(failure, answer_lost=True)`, then `answer_lost` is `true`.
7. Given `MockVideoAdapter` with a `MockFailure` whose `when="answer"`, when `submit` is called, then it creates and bills the mock job once and raises `VideoGatewayError` with `answer_lost=true`.
8. Given `HttpVideoAdapter`, when `submit` fails with `ReadTimeout`, `WriteTimeout`, any `TransportError` except `ConnectError`, `DecodingError`, a 2xx that is no job, 408, or any 5xx, then the raised `VideoGatewayError.answer_lost` is `true` and its kind and message are unchanged from existing behaviour.
9. Given `HttpVideoAdapter`, when `submit` fails with `ConnectError`, `ConnectTimeout`, `PoolTimeout`, 429, or another 4xx, then the raised `VideoGatewayError.answer_lost` is `false` and its kind and message are unchanged from existing behaviour.
10. Given a job without `provider_job_id` and with `order_open=true`, when `_step` runs before five minutes have passed since `job.updated_at`, then it returns the seconds left and submits no order.
11. Given a job without `provider_job_id` and with `order_open=true`, when `_step` runs at or after five minutes since `job.updated_at`, then the job is saved as `human_takeover` with failure kind `answer_lost`, `order_open=false`, no replacement order, finished clips kept, and the `RunStore.update_job` audit event written.
12. Given a provider that does not keep idempotency keys, a job without `provider_job_id`, and `order_open=false`, when `_step` is about to submit, then it first saves `order_open=true, provider_called=true` as `render_ordered`.
13. Given a worker dies after saving `order_open=true` but before submitting, when another worker runs `_step` before five minutes have passed, then it does not submit a second order and returns the seconds left.
14. Given `submit` returns a `ProviderJob`, when the job is saved, then `provider_job_id` is set and `order_open=false`.
15. Given a provider that does not keep idempotency keys, `job.order_open=true`, and `submit` raises `VideoGatewayError` with `answer_lost=true` and a transient kind, when handled, then the job becomes `human_takeover` with failure kind `answer_lost`, message `<why>, so the clip may be ordered and paid already`, `order_open=false`, no replacement order, finished clips kept, and the audit event written.
16. Given a provider that keeps idempotency keys and `submit` raises a transient `VideoGatewayError` including `answer_lost=true`, when handled, then the job saves `retry_with_same_idempotency_key` under the same key and `order_open=false`.
17. Given a provider that does not keep idempotency keys and `submit` raises 429 / `rate_limited` with `answer_lost=false`, when handled, then the job saves `retry_with_same_idempotency_key` and `order_open=false`.
18. Given a provider that does not keep idempotency keys and `submit` raises a non-lost non-transient error, when handled, then the existing failure path is used, `order_open=false`, and the failure kind is not `answer_lost`.
19. Given any `_needs_a_person` takeover, when it is saved, then `order_open=false`.
20. Given a saved idempotency key, when `keeps_idempotency_key` is toggled or a retry happens, then the saved key is unchanged and `test_the_key_is_pinned` still passes.
21. Given a scene whose failure is `ANSWER_LOST` and an empty resume change, when `RunService.take_over` is called through the resume route, then it succeeds with a new script version and new idempotency key and does not raise `NothingChanged`.
22. Given a scene whose failure is not `ANSWER_LOST` and an empty resume change, when the resume route receives `{}`, then it returns 422 with code `nothing_changed`.
23. Given a waiting run with a scene failure of `ANSWER_LOST`, when `next_step` is computed, then the detail ends with “Look for the clip in the provider’s account, then render the scene again, changed or as it is.” instead of “Change the prompt or the model to go on.”
24. Given `STUDIO_ALLOWED_HOSTS` is not set, when `Settings()` is created, then `allowed_hosts` is `("localhost", "127.0.0.1", "[::1]")`.
25. Given `STUDIO_ALLOWED_HOSTS` with space-separated names or addresses, when `Settings()` is created, then `allowed_hosts` contains lower-case names or addresses without ports.
26. Given `STUDIO_ALLOWED_HOSTS` that is empty, contains a port, contains a scheme, or contains `*`, when `Settings()` is created, then validation fails at startup.
27. Given a request to a non-health route with a foreign, empty, or look-alike `Host`, when it is handled, then the response is 421 with code `unknown_host`, one log line contains at most 100 characters of the rejected name rendered with `%r`, and no run is stored or enqueued.
28. Given a request with `Host` `LOCALHOST`, `localhost:8000`, `localhost.`, `[::1]`, or `[::1]:8000` and the default configured hosts, when it is handled, then it is not rejected with 421.
29. Given a request with any `Host`, when `/healthz` or `/readyz` is requested, then the health response is returned and the request is not rejected with 421.
30. Given `tests/api/conftest.py` creates the API test client, when it is used without an explicit base URL, then the request host is `localhost` and `testserver` is never the default.
31. Given `docker-compose.yml`, when inspected, then the API and frontend receive the same host list through one shared YAML anchor, using `STUDIO_ALLOWED_HOSTS` for the API and `STUDIO_HOSTS` for the frontend.
32. Given the Helm chart, when rendered with the Ingress enabled, then the helper `studio.hosts` uses `frontend.hosts` and `ingress.host` to fill the frontend’s `STUDIO_HOSTS` and the API’s `STUDIO_ALLOWED_HOSTS`.
33. Given `job.video_model.keeps_idempotency_key` is `true`, when the scene row shows the retry note, then it says “under the same key, so it isn’t billed twice”.
34. Given `job.video_model.keeps_idempotency_key` is `false`, when the scene row shows the retry note, then it says only “under the same key” and contains no “isn’t billed twice” promise.
35. Given a scene with failure `answer_lost`, when the scene row is rendered, then it shows “Look in the provider’s account first. If the clip isn’t there, render the scene again, changed or as it is. The clips that are finished stay as they are.”
36. Given a scene with failure `answer_lost` and no change made, when the resume button is used, then the request body is `{"prompt": null, "video_profile": null}`.
37. Given `README.md` and `docs/design.md`, when searched, then “retries that never pay twice” is replaced by “retries that don’t pay twice”, and their tables state that a busy provider is asked again under the same key, a lost answer is asked again under the same key only when the provider keeps the key, and otherwise goes to `human_takeover`.
38. Given the non-key-provider end-to-end `[lost]` scenario, when it runs, then it ends as `human_takeover` with three orders for three scenes and `answer_lost`; when `{}` is sent to the resume route, then that scene is ordered once more; given the `[busy]` scenario with a non-key provider, then it ends as `success`.
39. Given the existing automated test suites, when run offline, then they pass with only the expectations explicitly changed by this specification.

## Interfaces
- `src/studio/domain/` existing module defining `RenderErrorKind`: add `ANSWER_LOST = "answer_lost"` as the last enum member; it remains not transient.
- `src/studio/domain/` existing module defining `VideoModelConfig`: add `keeps_idempotency_key: bool = False`; keep `idempotency_key(self) -> str` and exclude `keeps_idempotency_key` from its `model_dump(mode="json", exclude={"keeps_idempotency_key"})`.
- `src/studio/domain/` existing module defining `RenderJob`: add `order_open: bool = False`.
- `src/studio/gateways/` existing module defining `VideoGatewayError`: constructor is `def __init__(self, failure: RenderFailure, *, answer_lost: bool = False) -> None`; add attribute `answer_lost: bool`.
- `src/studio/gateways/http_video.py`: change `_error(self, kind: RenderErrorKind, told: str, lost: bool = False) -> VideoGatewayError`; keep existing kinds and messages.
- `src/studio/gateways/catalog.py`: add `AnyVideo.keeps_idempotency_key: bool = False`; keep `AnyVideo.config(self) -> VideoModelConfig` and copy the flag into it.
- `src/studio/gateways/` existing module defining `MockVideoAdapter`: for `when="answer"`, raise the adapter error with `answer_lost=True`; no signature change.
- `src/studio/gateways/litellm_video.py`: change only the relevant docstrings so one bill is promised only for a provider that keeps idempotency keys.
- `src/studio/gateways/` catalog YAML loaded by `load_catalog`: set `keeps_idempotency_key: true` for `mock` only and add the explanatory comment for the absence on `litellm`.
- `src/studio/worker/render_service.py`: add `ORDER_PATIENCE = timedelta(minutes=5)`; change `RenderService._step` and `_needs_a_person` behaviour as specified above; no public signature change is introduced.
- `src/studio/graph/service.py`: keep `RunService.take_over(self, run_id: str, scene_id: str, change: SceneChange, actor: str) -> None`; change its acceptance of empty changes only for `ANSWER_LOST`.
- `src/studio/api/views.py`: keep `ResumeScene` fields `prompt: Text | None = None` and `video_profile: Text | None = None`; remove the `_something_changes(self) -> Self` validator.
- `src/studio/domain/next_step.py`: keep `next_step(run: FilmRun, jobs: Sequence[RenderJob]) -> NextStep`; change only the `ANSWER_LOST` waiting detail.
- `src/studio/settings.py`: add `Settings.allowed_hosts: tuple[str, ...] = ("localhost", "127.0.0.1", "[::1]")`; read `STUDIO_ALLOWED_HOSTS` as space-separated text using `NoDecode` and a `BeforeValidator`, not JSON; reject invalid values at startup.
- `src/studio/api/access.py`: add `class KnownHostsOnly` with `def __init__(self, app: ASGIApp, hosts: tuple[str, ...]) -> None` and `async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None`.
- `src/studio/api/app.py`: keep `create_app(container: Container) -> FastAPI`; add `KnownHostsOnly` as the last middleware so it is asked first, and keep `/healthz` and `/readyz` open to every `Host`.
- `docker-compose.yml`: use one shared YAML anchor to supply `STUDIO_ALLOWED_HOSTS` to the API and `STUDIO_HOSTS` to the frontend.
- `deploy/helm/ai-video-studio/**`: add helper `studio.hosts`, using `frontend.hosts` and `ingress.host` when the Ingress is enabled, to fill the frontend’s `STUDIO_HOSTS` and the API’s `STUDIO_ALLOWED_HOSTS`.
- `frontend/src/domain.ts`: add `"answer_lost"` as the last value in `RENDER_ERROR_KINDS`.
- `frontend/src/api/schema.ts`: generated file; add the `answer_lost` enum value, `VideoModelConfig.keeps_idempotency_key`, and `RenderJob.order_open` by running the generators, not by hand.
- `contracts/domain.schema.json` and `contracts/openapi.json`: generated files; add the same enum value and fields by running `python -m studio.domain.contract`, `python -m studio.api.contract`, and `npm run types`.
- `frontend/src/parts/scene-row.tsx`: keep `export function SceneRow({ runId, placed }: Props)`; change its retry note and lost-answer message/button behaviour as specified above.
- `frontend/tests/fake-studio.ts`: keep `makeJob(scene: string, status: RenderJob["status"], more: Partial<RenderJob> = {}): RenderJob`; default `order_open: false`; set `keeps_idempotency_key: true` in the fake `MODEL`.
- `tests/builders.py`: `make_video_model` includes `keeps_idempotency_key=true` for the existing offline model.
- `tests/fixtures/opa/input.json` and `docs/policy.md`: their example `video_model` includes `keeps_idempotency_key: true`.
- `tests/api/conftest.py`: construct the API test client with `base_url="http://localhost"`; `testserver` is never a default.

## Out of scope
- Automatic reordering or compensation for an ambiguous lost clip order where the provider does not keep idempotency keys; a person decides.
- Making retries safe for providers that do not keep idempotency keys.
- Any “not billed twice” guarantee beyond the provider’s key-retention capability.
- New tables or migrations, new `RunStore` methods, a second record of a takeover, new domain classes for a takeover or refused `Host`, an audit event for a refused `Host`, a new error class, or settings read outside `settings.py`.
- General web hardening beyond refusing unknown `Host` names, including CORS, CSRF, TLS, or authentication changes.
- New provider adapters, billing/refund changes, or user accounts.

## Open questions
- The supplied facts do not name the exact module files under `src/studio/domain/**` and `src/studio/gateways/**` that define `RenderErrorKind`, `VideoModelConfig`, `RenderJob`, `VideoGatewayError`, `MockVideoAdapter`, or the catalog YAML path. Assumption: they remain in their existing defining modules/files within those design targets.
- The success response status and shape of the resume route are not stated. Assumption: they remain unchanged from the existing route; only empty-change acceptance for `ANSWER_LOST` changes.
- The exact `<why>` text before `", so the clip may be ordered and paid already"` is not specified. Assumption: it is the existing failure reason/message with that suffix appended.
