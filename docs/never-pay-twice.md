# Never pay twice, and answer only to known names

Two repairs from the quality check of the finished studio (issue 208). They are one feature in four phases.

1. The studio promises that a clip isn't billed twice, because an order that is sent again has the same idempotency key. LiteLLM's proxy hands no key on. When the answer to an order is lost there, the second order is a second bill.
2. The API answers to any `Host`. A website that points its own name at a studio on somebody's computer passes `OwnPagesOnly`, because the browser takes the two for one site.

## Rules for this repair

- **An order is sent again by itself only when that can't cost twice**: the provider keeps keys, or it surely refused the first order. Everything else waits for a person in the state that exists, `JobStatus.HUMAN_TAKEOVER`, saved by `RunStore.update_job`, which writes the audit event. There is no second record of a takeover.
- **Saved keys never change.** `test_the_key_is_pinned` stays as it is. Rows from before have none of the new fields, and must be read all the same.
- **Not wanted**: new tables or migrations, new `RunStore` methods, new domain classes for a takeover or a refused host, an audit event for a refused host (an audit event belongs to a run, and strangers could fill the database), a new error class, settings read anywhere but in `settings.py`.
- A test may be changed only where this document says that the behaviour changes. None is removed or skipped.
- `contracts/*.json` and `frontend/src/api/schema.ts` are generated: `python -m studio.domain.contract`, `python -m studio.api.contract`, `npm run types`. Never edit them by hand.
- Tests run offline. Verify blocks use `python -m pytest <files> -q` and `npm test`.

## Facts the plan must not guess

- `RenderService._step` (`src/studio/worker/render_service.py`) calls `video.submit(await self._request(job))` when `job.provider_job_id is None`. `VideoGatewayError` leads to `_failed(job, failure)`: a transient kind saves `retry_with_same_idempotency_key` and queues, any other goes to `_needs_a_person(job, failure)`.
- `studio.worker.recovery` queues every job in `UNFINISHED_JOBS` again, so a job that is only written down as lost, and stays `pending`, is ordered again.
- `VideoGateway.submit(request) -> ProviderJob` raises `VideoGatewayError(failure)`. Its return type stays.
- `HttpVideoAdapter` (`src/studio/gateways/http_video.py`) makes each error in `_error(kind, told)`, from `_asking` (the library's errors), `_refusal` (a status) and `_ask` (a body that is no job). The library is `httpx2`.
- `MockVideoAdapter`: a `MockFailure` with `when="answer"` makes the job, bills it, and loses the answer.
- `RunService.take_over` raises `NothingChanged` (422 `nothing_changed`) for a change that changes nothing. `ResumeScene` in `src/studio/api/views.py` refuses an empty change before that.
- `make_video_model` in `tests/builders.py` is the offline model. `tests/fixtures/opa/input.json` and the example in `docs/policy.md` are the same JSON, and a test compares it with a real `PolicyInput`.
- `tests/api/conftest.py` makes `TestClient(create_app(container), …)`, whose host is `testserver`.
- `frontend/src/domain.ts` lists every enum's values, and a test compares them with the contract. `frontend/tests/fake-studio.ts` has `MODEL` and `makeJob`.
- That test is `frontend/src/domain.test.ts`, not in `frontend/tests/`. `npm run typecheck --workspace frontend` exists.
- `idempotency_key(run_id, script_version, scene_id, video_model)` is a function in `src/studio/domain/render.py`, no method. `SceneChange` has `prompt` and `video_model`; `ResumeScene` has `prompt` and `video_profile`.
- The page's texts are written with the straight apostrophe `'`, as the tests that exist expect.
- The last middleware added in `create_app` is asked first. `answer_with(status, code, message)` makes every error's answer.
- Kubernetes calls `/healthz` and `/readyz` with the pod's address as `Host`. Nginx hands the browser's `Host` on to the API (`$http_host`, with its port), refuses names outside `STUDIO_HOSTS` with 421, and leaves its own `/healthz` open.

## Phase 1: What is known about an order

Targets: `src/studio/domain/**`, `src/studio/gateways/**`, `contracts/**`, `docs/policy.md`, `frontend/src/api/schema.ts`, `frontend/src/domain.ts`, `frontend/tests/fake-studio.ts`, `tests/builders.py`, `tests/fixtures/opa/input.json`, `tests/domain/**`, `tests/gateways/**`.

- `RenderErrorKind.ANSWER_LOST = "answer_lost"`, last in the list, not transient. Add it to `domain.ts` and to `tests/domain/test_enums.py`.
- `VideoModelConfig.keeps_idempotency_key: bool = False`: whether the provider bills an order once that comes twice under one key. `idempotency_key()` leaves it out: `model_dump(mode="json", exclude={"keeps_idempotency_key"})`.
- `RenderJob.order_open: bool = False`: an order was sent and its answer isn't saved yet.
- `AnyVideo` in `catalog.py` has `keeps_idempotency_key: bool = False` and `config()` copies it. `catalog.yaml` says `true` for `mock` only, and a comment says what it means and why `litellm` has none.
- `VideoGatewayError(failure, *, answer_lost: bool = False)` with the attribute `answer_lost`: the call may have reached the provider, and nobody knows what it did.
- `HttpVideoAdapter`: lost are `ReadTimeout`, `WriteTimeout`, every `TransportError` but `ConnectError`, `DecodingError`, a 2xx that is no job, 408 and every 5xx (a proxy says so, too, when only the vendor's answer didn't come). Not lost are `ConnectError`, `ConnectTimeout`, `PoolTimeout`, 429 and other 4xx. Kinds and messages stay as they are. `_error` gets `lost: bool = False`.
- `MockVideoAdapter` raises with `answer_lost=True` for `when="answer"`.
- The docstrings of `litellm_video.py`, `VideoRequest` and `idempotency_key` promise one bill only for a provider that keeps keys.
- The builder, the fake studio's `MODEL`, the OPA input and `docs/policy.md` say `true`. `makeJob` gets `order_open: false`.
- Tests: the key is the same with the flag on and off; the catalog's two profiles; `answer_lost` for both adapters and every case above.

Verify, exactly: `python -m pytest tests/domain tests/gateways tests/policy -q && npm exec --workspace frontend -- vitest run src/domain.test.ts && npm run typecheck --workspace frontend`

## Phase 2: A lost answer waits for a person

Targets: `src/studio/worker/render_service.py`, `src/studio/graph/service.py`, `src/studio/domain/next_step.py`, `src/studio/api/views.py`, `contracts/**`, `frontend/src/api/schema.ts`, `tests/worker/test_render_service.py`, `tests/graph/scenes.py`, `tests/graph/test_takeover.py`, `tests/domain/test_next_step.py`, `tests/api/test_film.py`, `tests/e2e/test_four_paths.py`.

- In `_step`, for a job without `provider_job_id`:
  1. When `job.order_open`, another worker sent the order. Until `ORDER_PATIENCE = timedelta(minutes=5)` after `job.updated_at`, return the seconds that are left. After that, a person takes over.
  2. Make the request. Then, only when the provider doesn't keep keys, save `order_open=True, provider_called=True` as `render_ordered`. A worker that dies now leaves a trace, and a second one gets `StaleJob`.
  3. Submit. The answer saves `order_open=False` with the provider's id.
- On `VideoGatewayError`: when `job.order_open`, `error.answer_lost` and the kind is transient, a person takes over. Otherwise it goes on as today, with `order_open=False`. So 429 is still tried again, and so is everything for a provider that keeps keys.
- Such a takeover has `RenderFailure(kind=ANSWER_LOST, message="<why>, so the clip may be ordered and paid already")`. `_needs_a_person` always saves `order_open=False`.
- `take_over` lets a scene with `ANSWER_LOST` go on unchanged: a person has looked, and decides. It gets a new script version, so a new key. For any other failure `NothingChanged` stays. `ResumeScene` loses its validator, so `{}` for another failure is 422 `nothing_changed` instead of `invalid_request`: change that row in `tests/api/test_film.py`.
- `next_step` for a waiting run with such a scene ends with "Look for the clip in the provider's account, then render the scene again, changed or as it is." instead of "Change the prompt or the model to go on."
- Tests in the worker: lost, one order, no retry, the other clips kept; refused with 429, tried again, one bill; a worker that dies after the order, the wait, then the person, and no second order. Existing tests keep passing, because the builder's model keeps keys.
- End to end: the film house keeps keys in the tests that exist, which stay as they are. With a house that doesn't: `[lost]` ends as `human_takeover` with three orders for three scenes and `answer_lost`, and `{}` to the resume route then orders that scene once more; `[busy]` ends as `success`.

Verify, exactly: `python -m pytest tests/worker/test_render_service.py tests/graph/test_takeover.py tests/domain/test_next_step.py tests/api/test_film.py tests/e2e/test_four_paths.py -q && npm run typecheck --workspace frontend`

## Phase 3: Only known names

Targets: `src/studio/settings.py`, `src/studio/api/access.py`, `src/studio/api/app.py`, `docker-compose.yml`, `deploy/helm/ai-video-studio/**`, `tests/api/conftest.py`, `tests/api/test_access.py`, `tests/store/test_settings.py`, `tests/test_compose.py`, `tests/deploy/test_chart.py`.

- `Settings.allowed_hosts`: names or addresses without a port, in small letters, from `STUDIO_ALLOWED_HOSTS` with spaces between them (`NoDecode` and a `BeforeValidator`, not JSON). Default `("localhost", "127.0.0.1", "[::1]")`. An empty list, a port, a scheme or `*` is refused at the start.
- `KnownHostsOnly(app, hosts)` in `access.py`, added last in `create_app`, so asked first. It compares the `Host` without port, without a last dot, in small letters. Anything but exactly one known name gets 421, code `unknown_host`, and one log line with at most 100 characters of the name, written with `%r`. `/healthz` and `/readyz` are open to every name.
- The API's test client uses `base_url="http://localhost"`. `testserver` is never a default.
- Compose: the API and the frontend share one value by a YAML anchor. Helm: a helper `studio.hosts` (`frontend.hosts`, and `ingress.host` when the Ingress is on) fills `STUDIO_HOSTS` of the frontend and `STUDIO_ALLOWED_HOSTS` of the API.
- Tests: a foreign, an empty and a look-alike name are refused, and no run exists afterwards; health is answered for each of them; own names with and without port, in capitals and as `[::1]:8000` work; the settings; both deployments give the API the names of the frontend.

Verify, exactly: `python -m pytest tests/api/test_access.py tests/store/test_settings.py tests/test_compose.py tests/deploy/test_chart.py -q`

## Phase 4: Promise only what is kept

Targets: `frontend/src/parts/scene-row.tsx`, `frontend/tests/film.test.tsx`, `README.md`, `docs/design.md`.

- The note of a retry says "under the same key, so it isn't billed twice" only when `job.video_model.keeps_idempotency_key`, else "under the same key".
- A scene with the failure `answer_lost` says: "Look in the provider's account first. If the clip isn't there, render the scene again, changed or as it is. The clips that are finished stay as they are." The button sends `{prompt: null, video_profile: null}` when nothing was changed.
- `README.md` and `docs/design.md`: "retries that never pay twice" becomes "retries that don't pay twice". Their tables say that a busy provider is asked again under the same key, and that a lost answer is, too, when the provider keeps the key, and goes to `human_takeover` when it doesn't.
- Tests: the note with and without the promise; a scene whose answer was lost is sent as it is.

Verify, exactly: `npm exec --workspace frontend -- vitest run tests/film.test.tsx && npm run typecheck --workspace frontend`
