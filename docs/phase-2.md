# Phase 2: work that survives failure

Five pieces turn an approved script into a film, and make every way it can go wrong a state somebody can read and act on.
Read [`design.md`](design.md) first. These sections are checked against the merged code, and corrected, before each piece starts.

## Piece 8: Artifact store

Files live behind one S3 interface, so the same code runs on a laptop with MinIO and on AWS with no keys at all. Tried in a prototype with moto: use these names and shapes as they stand. Two phases: the protocol and both stores; settings, factory, bucket and readiness.

- **Dependencies**: `boto3==1.45.8`; for development `boto3-stubs[s3]==1.45.8` and `moto[s3]==5.2.7`.
- **`src/studio/artifacts/base.py`**: `ArtifactStore` gains `put_file(key, path, content_type)`, `download_to(key, path)`, which leaves no half of a file when it fails, `presign_get(key, expires_seconds) -> str` and `check()`; `ArtifactStoreUnavailable(Exception)`. `InMemoryArtifactStore` gains them too; its links start with `memory://`.
- **`keys.py`** gains `clip_key(run_id, idempotency_key)` = `runs/<run>/clips/<key>.mp4`, `film_key(run_id, script_version)` = `runs/<run>/film/<version>.mp4` and `temporary_prefix(run_id)` = `tmp/<run>/`, which a lifecycle rule may expire.
- **`s3.py`**: `S3ArtifactStore(client, bucket, presign_client=None)`, where `presign_client` knows the address that a browser can reach. One context manager turns the library's errors into ours: `404` and `NoSuchKey` are `ArtifactNotFound`; any other `ClientError`, `Boto3Error` or `BotoCoreError` is `ArtifactStoreUnavailable("can't store 'x': AccessDenied")` with the error's **code** only, because S3 quotes key ids.
  `delete` asks for 1,000 keys at a time and reads `Errors` in the answer, since S3 answers 200 even when it kept some. Lists are paged. `check()` asks for the bucket's head.
- **`factory.py`**: `make_artifact_store(settings) -> ArtifactStore`, in memory with a warning when there is no bucket; `make_s3_client(region, endpoint)` with signature `s3v4`, timeouts of 5 and 60 seconds, 3 attempts, and `addressing_style` `path` with an endpoint, else `virtual`: with boto3's own choice a signed link to a regional bucket is redirected, which breaks its signature.
- **Settings**: `s3_bucket`, `s3_region`, `s3_endpoint_url` (MinIO only) and `s3_public_endpoint_url` (used only to sign links). There is **no** setting for AWS keys: boto3's own chain finds them, which is EKS Pod Identity in the cluster.
- **`ensure_bucket.py`**: `ensure_bucket(client, bucket) -> bool`, true when it was made now; `python -m studio.artifacts.ensure_bucket` needs a bucket and an endpoint, for MinIO. On AWS, Terraform makes the bucket.
- **API**: `/readyz` gains the check `artifact store`. `ArtifactStoreUnavailable` in a request is 503 `storage_unavailable`, "the artifact store doesn't answer; try again later". `container.py` makes the store from the settings.
- **Tests** in `tests/artifacts/`: `conftest.py` has a fixture for moto, `test_store.py` runs every rule of the protocol on both stores and takes the place of `test_memory.py`; `test_s3.py`: more than 1,000 keys listed and deleted, a key that S3 kept, errors without credentials, a missing bucket, a link with the public address and one with the region's, making the bucket twice; `test_keys.py`; an upload while the store is out.

## Piece 9: Video gateway

Rendering is slow and paid, so it is submit, poll, fetch, always under the same key for the same work. Tried in a prototype against LiteLLM 1.115's routes: use these names and shapes as they stand. Three phases: lengths and catalog; mock, FFmpeg and errors; the HTTP adapters and the factory.

- **Dependencies**: `httpx2==2.18.2`, the client that `openai` brings; for development `imageio-ffmpeg==0.8.2`, which carries an FFmpeg. OpenAI's own `client.videos` is not used: it is deprecated, and Sora's API ended in September 2026.
- **Lengths**: vendors make only certain lengths. `VideoModelConfig` gains `clip_seconds: tuple[int ≥ 1, …] = ()`, empty for any, and `paid_seconds(wanted)`: the shortest that is long enough, else the longest there is. `PolicyInput.estimated_render_cost_usd` counts these. `contracts/`, `tests/fixtures/opa/input.json`, the example and the Rego in `docs/policy.md` and the pinned key in `tests/domain/test_render.py` change with it.
- **`domain/render.py`** gains `RenderFailure(kind: RenderErrorKind, message)`, exported from `studio.domain`, and `RenderJob.failure: RenderFailure | None = None`, so that a stopped scene says why. The contracts change with it.
- **`gateways/video.py`**: `VideoRequest(idempotency_key, prompt, duration_seconds, resolution)`; `ProviderJob(id, state: running | succeeded | failed, failure: RenderFailure | None = None)`, with a failure exactly when it failed; `VideoGatewayError(failure)` for a call that didn't work;
  `VideoGateway(Protocol)`: `async submit(request) -> ProviderJob`, `async poll(provider_job_id) -> ProviderJob`, `async fetch(provider_job_id, destination: Path)`, which leaves no half of a clip.
- **`video_errors.py`**, two pure functions. `refusal_kind(status, words)`: 408 → timeout, 429 → rate_limited, 5xx → server_error, words like `moderation`, `content_policy`, `SAFETY` → content_moderation, 409 → conflict, anything else → provider_rejected. `failure_kind(words)` for a job that failed later: moderation, server_error, or else provider_rejected.
- **`http_video.py`**: `HttpVideoAdapter(http: httpx2.AsyncClient, profile, key, dialect)`, all that vendors share. It sends `Idempotency-Key` on submit and never tries again by itself: the worker does. A `VideoDialect` has `submit_path`, `body(model, request)`, `job_path(job_id)` and `read(answer: bytes) -> VendorJob(id, state, code, message, clip_url)`.
  Messages have the status and the vendor's code, never its sentences, which can quote the key: "litellm answered 400 (invalid_request_error)", "did not answer in time", "can't be reached", "did not answer with a job", "could not make the clip (SAFETY.INPUT.TEXT)". `fetch` asks for the job once more and streams into `<name>.part` first. The key goes only to the profile's own address; another one must be `https`.
- **`litellm_video.py`**: `LiteLLMVideoAdapter(http, profile, key)`: `POST videos` with `model`, `prompt`, `seconds` as text and `size`; `GET videos/<id>`; the clip at `videos/<id>/content`. LiteLLM hands the key on to no vendor, so what keeps a job from being made twice is that the worker saves the job's id at once. The docstring says so.
- **`direct_video.py`**: `DirectVideoAdapter(http, profile, key)` takes its dialect from `DIALECTS[profile.dialect]`; `GenericJsonDialect` is the example.
- **`mock_video.py`**: `MockVideoAdapter(clip_maker, failures=DEMO_FAILURES)`, with the ledger `billed` and the counter `submitted`. A job's id says length, size and key, so it outlives the process. `MockFailure(kind, when: submit | answer | poll)`: no job; a job whose answer gets lost; a job that fails later. They are found by a word in the prompt: `[busy]`, `[lost]`, `[blocked]`.
- **`studio/ffmpeg.py`**: `Ffmpeg(path="ffmpeg", timeout_seconds=300).run(*arguments)`, never through a shell; `FfmpegFailed` with its last words, or when it can't be started; the process is killed when it is too slow or its work is cancelled. The offline model makes a `VideoGatewayError` of it (`provider_rejected`). **`clip_makers.py`**: `BytesClipMaker` and `FfmpegClipMaker(ffmpeg)`, whose clip is the same, byte for byte, for the same key.
- **Catalog**: `VideoProfile`, told apart by `kind`: `MockVideo`, `LiteLLMVideo` (`litellm`) and `DirectVideo` (`direct`, with `dialect`), the last two with `base_url` and `api_key_env`; all have `clip_seconds`. The file gains `litellm` (`studio-video`, lengths 4, 6 and 8). `factory.py` gains `make_video_gateway(profile, environ, http, clip_maker)`.
- **Tests**: both error tables; both adapters behind `httpx2.MockTransport`: what is sent, the same key after a lost answer, every refusal without the key, moderation through `poll`, a clip from our address and from another, no half of a file; the ledger and each failure; the same key makes the same clip; FFmpeg too slow and cancelled; the Python engine and the example's cost agree.

## Piece 10: Render worker

Rendering happens in a worker that can be stopped at any moment and carry on without paying again. Tried in a prototype on real Postgres and Redis: use these names and shapes as they stand. Four phases: the render service; recovery and the container; the queue; the process and its health.

- **Dependencies**: `arq==0.28.0`, `anyio==4.16.0`. `pyproject.toml` gains the marker `redis: needs a real Redis at STUDIO_TEST_REDIS_URL`, and pytest ignores one warning, `Call to deprecated close`, because Arq closes Redis the old way. The job `postgres` in `ci.yml` gains a `redis:7-alpine` service and that variable.
- **`worker/render_service.py`**: `RenderService(store, artifacts, video: Callable[[str], VideoGateway], dispatcher, retry_policy=None, clock=utc_now)`. `async render_scene(job_id, attempt) -> float | None` does **one step** and says in how many seconds to ask again; `None`: nothing left to do. So no place in the queue is held while a provider works. It knows nothing about Arq.
  - Submit, then save `submitted` with the provider's job id at once (`render_submitted`); later steps only poll that id. Then the clip under `clip_key(run, key)`, `add_result` (`clip_stored`), `succeeded` (`render_succeeded`), `settle`, in this order, so that dying between two of them costs nothing. The prompt is the scene's, and a line `Name: description` for each of its characters. The length is `paid_seconds(...)`.
  - `RetryPolicy(max_attempts=5, first_delay_seconds=10, longest_delay_seconds=300, patience=30 min)`, `delay(attempt, key)`: doubled each time, capped, and up to half more by the key, so that ten scenes don't all come back at once. `POLL_SECONDS = 5`, `TROUBLE_SECONDS = 30`.
  - **`retry_with_same_idempotency_key`**: a transient failure saves `RetryState` and the next attempt, then queues it. A job that failed at the provider loses its `provider_job_id`; one that only took too long keeps it and is asked about again. When only the asking failed, or the storage is away, it waits `TROUBLE_SECONDS` and costs no attempt.
  - **`human_takeover`**: a permanent failure, the last attempt, an unknown profile or a missing key. Other scenes finish, and their clips stay.
  - A job in a final state or an older attempt does nothing; a cancelled run's job becomes `cancelled`; on `StaleJob` the slower of two workers gives way.
- **`worker/recovery.py`**: `settle(store, dispatcher, run_id)`: the run is `human_takeover` as soon as one scene's newest job is, with the reason `s02: …`; when all have succeeded, `advance_run`. `recover_stalled_work(store, dispatcher, clock=utc_now) -> int` queues again every run and job that Postgres says is due. `RunStore` gains `list_runs_in(statuses)` and `list_jobs_in(statuses)`.
- **`worker/arq_dispatcher.py`**: `open_queue(url)` gives an `ArqRenderDispatcher(portal, redis)`, which any thread can call: its connection has a loop of its own (`anyio`'s blocking portal). Names are `advance:<run>`, then `advance:<run>:next` when that one is under way already; `render:<job>:<attempt>`; `compensate:<task>`.
  When Redis is away it logs a warning and goes on: the work is in Postgres, and the recovery finds it. Work is **JSON**: Arq's default is pickle, with which whoever can write to Redis could run code in the worker.
- **`worker/process.py`**, `python -m studio.worker`: `work(container, queue)` runs an Arq `Worker` with 10 at once, `job_timeout` 600 s, `keep_result=0` (Arq takes no work of a name whose result it still has) and no limit of tries, because the studio counts attempts itself. A step that wants more time raises `Retry(defer=seconds)`. Graph and database work runs in threads. `recover_stalled_work` runs at the start and every minute.
- **`worker/health.py`**: `Pulse` and `health_server(pulse, checks, is_stopping, port)` in a thread of its own, on `STUDIO_WORKER_HEALTH_PORT` (8081): `/healthz` (the loop turned within 30 s), `/readyz` (Postgres, Redis and the artifact store answer; not while stopping). An answer names what is away, never an address.
- **SIGTERM**: take nothing new, wait up to `STUDIO_WORKER_GRACE_SECONDS` (60), then cancel; Arq puts that work back. After a hard kill it waits until Arq's own mark ends, up to 10 minutes.
- **`Settings`** gains `redis_url`, `worker_grace_seconds`, `worker_health_port` and `ffmpeg`. A queue without Postgres and an S3 bucket is refused, because another process does the work. Without `redis_url` the API does the work itself: `InlineDispatcher.connect(Hands(advance, render))`, `worker/local.py` and `worker/rendering.py`. `open_container(settings, environ, dispatcher)` now takes the dispatcher; `Container` gains `environ` (not in its `repr`), `artifacts` and `runner`. The API's `/readyz` doesn't ask Redis.
- **Tests**: `tests/worker/test_render_service.py` on both databases, every case above with a ledger of what was billed: one key and one bill through a retry, a lost answer, a death after submit and after the clip; retries used up; moderation with the other clips kept; the slower worker; the recovery. `test_health.py`. `test_process.py` on real Postgres and Redis, with a storage from moto:
  from the API to the clips; a second worker goes on where the first was stopped; an emptied queue loses nothing; a decision made while the run is worked on isn't lost; the dispatcher with Redis away.

## Piece 11: Film assembly and takeover

A stopped run tells you what it needs, and goes on from the scene that failed.

- **Graph**: `assemble_film` and `finalize` complete the lifecycle; the graph is compiled with `interrupt_before=["assemble_film"]`, and `advance` goes on only when every scene has a result.
- **`src/studio/film/assembler.py`**: `FilmAssembler(ffmpeg_path, scratch_dir, timeout_seconds)`: downloads the clips in scene order into a temporary folder, joins them to one MP4 (H.264, one size, fast start), writes WebVTT captions from the narration, uploads both and always removes the
  folder. FFmpeg gets an argument list, never a shell string; a failure is `AssemblyFailed` with the last lines of its output.
- **Take over**: `POST /api/runs/{id}/scenes/{scene}/resume` with `ResumeScene(prompt=None, video_profile=None)`, at least one. The policy looks at the changed script first: a denial is 422 with its violations, and the run stays where it is. Otherwise a new script version and one
  new `RenderJob` (so a new key) are saved, and only that scene renders. Finished clips are used as they are.
- **Cancel**: `POST /api/runs/{id}/cancel`, from any state that isn't final. Unsent jobs are cancelled; `CompensationTask`s say which clips are kept for reuse and which temporary objects to delete, and the worker carries them out, safely twice.
- **Watch**: `GET /api/runs/{id}/film` → `FilmLinks(video_url, expires_at)`; `GET /api/runs/{id}/captions` answers the WebVTT itself, because a browser refuses a `<track>` from another address.
- `RunView` gains `next_step: NextStep(path, headline, detail, provider_called, actions)`, worked out by one pure function from stored state: why it stopped, whether the provider was called, and what can be done now.
- **Tests**: a real two-clip film whose length is checked; scratch space is empty after success and after failure; take over with a new prompt and with a new model, billing only the new scene; a denied edit; cancel in each state; compensation run twice; `next_step` for every status.

## Piece 12: Traces and evals

Traces show what the agent did. Evals show whether it still does it.

- **`src/studio/telemetry/`**: `setup.py` (`make_tracer_provider(settings, exporters)`; OTLP over HTTP when `STUDIO_OTLP_ENDPOINT` is set), `traced.py` (wrappers with the same protocols around the index, the scripting and video gateways, the policy engine and the graph's nodes, so no business
  code mentions tracing), `run_spans.py` (an exporter that saves spans with `studio.run_id` in table `run_spans`).
- **One trace per run**: the run's id is the trace id, so work in several processes over several days is one trace, and `AuditEvent.trace_id` finds it.
- Spans carry ids, counts, model, tokens, cost, attempt, idempotency key and outcome; never prompts, document text or keys. A failing exporter is logged and never stops a run.
- **`GET /api/runs/{id}/trace`** → `RunTrace(run_id, spans: list[SpanView])`, in order of start, with parent ids.
- **`src/studio/evals/`**: `cases.yaml`, `checks.py`, `python -m studio.evals` (a table, `--json`, exit 1 on a failure). Checks: (a) every script validates as `FilmScript`; (b) every scene cites evidence that exists **and whose quote is in the source**; (c) an auto-approved run over
  budget is stopped before any render call, proved by the mock's empty ledger. It uses the real graph with mock gateways; `--live <profile>` uses a real model and is never run in CI.
- **`ci.yml`** runs the evals.
- **Tests**: one run gives one trace with the expected tree; no span has the prompt or the key; each check fails on a case broken on purpose.
