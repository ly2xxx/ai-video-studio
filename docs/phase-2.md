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
- **`gateways/video.py`**: `VideoRequest(idempotency_key, prompt, duration_seconds, resolution)`; `VideoFailure(kind: RenderErrorKind, message)`; `ProviderJob(id, state: running | succeeded | failed, failure=None)`, with a failure exactly when it failed; `VideoGatewayError(failure)` for a call that didn't work;
  `VideoGateway(Protocol)`: `async submit(request) -> ProviderJob`, `async poll(provider_job_id) -> ProviderJob`, `async fetch(provider_job_id, destination: Path)`, which leaves no half of a clip.
- **`video_errors.py`**, two pure functions. `refusal_kind(status, words)`: 408 → timeout, 429 → rate_limited, 5xx → server_error, words like `moderation`, `content_policy`, `SAFETY` → content_moderation, 409 → conflict, anything else → provider_rejected. `failure_kind(words)` for a job that failed later: moderation, server_error, or else provider_rejected.
- **`http_video.py`**: `HttpVideoAdapter(http: httpx2.AsyncClient, profile, key, dialect)`, all that vendors share. It sends `Idempotency-Key` on submit and never tries again by itself: the worker does. A `VideoDialect` has `submit_path`, `body(model, request)`, `job_path(job_id)` and `read(answer: bytes) -> VendorJob(id, state, code, message, clip_url)`.
  Messages have the status and the vendor's code, never its sentences, which can quote the key: "litellm answered 400 (invalid_request_error)", "did not answer in time", "can't be reached", "did not answer with a job", "could not make the clip (SAFETY.INPUT.TEXT)". `fetch` asks for the job once more and streams into `<name>.part` first. The key goes only to the profile's own address; another one must be `https`.
- **`litellm_video.py`**: `LiteLLMVideoAdapter(http, profile, key)`: `POST videos` with `model`, `prompt`, `seconds` as text and `size`; `GET videos/<id>`; the clip at `videos/<id>/content`. LiteLLM hands the key on to no vendor, so what keeps a job from being made twice is that the worker saves the job's id at once. The docstring says so.
- **`direct_video.py`**: `DirectVideoAdapter(http, profile, key)` takes its dialect from `DIALECTS[profile.dialect]`; `GenericJsonDialect` is the example.
- **`mock_video.py`**: `MockVideoAdapter(clip_maker, failures=DEMO_FAILURES)`, with the ledger `billed` and the counter `submitted`. A job's id says length, size and key, so it outlives the process. `MockFailure(kind, when: submit | answer | poll)`: no job; a job whose answer gets lost; a job that fails later. They are found by a word in the prompt: `[busy]`, `[lost]`, `[blocked]`.
- **`studio/ffmpeg.py`**: `Ffmpeg(path="ffmpeg", timeout_seconds=300).run(*arguments)`, never through a shell; `FfmpegFailed` with its last words; the process is killed when it is too slow or its work is cancelled. **`clip_makers.py`**: `BytesClipMaker` and `FfmpegClipMaker(ffmpeg)`, whose clip is the same, byte for byte, for the same key.
- **Catalog**: `VideoProfile`, told apart by `kind`: `MockVideo`, `LiteLLMVideo` (`litellm`) and `DirectVideo` (`direct`, with `dialect`), the last two with `base_url` and `api_key_env`; all have `clip_seconds`. The file gains `litellm` (`studio-video`, lengths 4, 6 and 8). `factory.py` gains `make_video_gateway(profile, environ, http, clip_maker)`.
- **Tests**: both error tables; both adapters behind `httpx2.MockTransport`: what is sent, the same key after a lost answer, every refusal without the key, moderation through `poll`, a clip from our address and from another, no half of a file; the ledger and each failure; the same key makes the same clip; FFmpeg too slow and cancelled; the Python engine and the example's cost agree.

## Piece 10: Render worker

Rendering happens in a worker that can be stopped at any moment and carry on without paying again.

- **`src/studio/worker/render_service.py`**: `RenderService(store, video, artifacts, dispatcher, clock, retry_policy, sleep)`, `async render_scene(job_id, attempt)`. It saves `submitted` and the provider's job id before it polls; uploads the clip under its key; then saves the
  `RenderResult`. When the last scene succeeds it calls `advance_run`. It knows nothing about Arq.
- **`retry_with_same_idempotency_key`**: a transient error saves `RetryState(idempotency_key, attempt, max_attempts, last_error_kind, last_error, next_attempt_at)` and dispatches the next attempt after a capped, doubling delay. The job's key is never worked out again.
- **`human_takeover`**: a permanent error, or the last attempt failing, marks the job and the run. Other scenes finish and their clips stay.
- Work for a job in a final state, or for an older attempt, does nothing. Work for a cancelled run marks the job cancelled.
- **`arq_dispatcher.py`**: `ArqRenderDispatcher(pool)`, with job ids `render:<job>:<attempt>`, `advance:<run>:<revision>` and `compensate:<task>`.
- **`python -m studio.worker`**: Arq functions around the services; graph and database work runs in threads. Every minute `recover_stalled_work` puts back anything Postgres says is due and nobody is doing, so losing Redis loses no work.
- **Health**: port 8081 answers `/healthz` (the loop turned within 30 s) and `/readyz` (Postgres, Redis and the artifact store answer; not while stopping).
- **SIGTERM**: stop taking work, wait up to `STUDIO_WORKER_GRACE_SECONDS` (60), then cancel. A cancelled render goes on from its saved state elsewhere.
- **Tests**: the retry path, proving one key, two submits and **one** bill; retries used up; moderation with two finished clips kept; a kill after submit, then a second worker finishing with one bill; the recovery sweep. One suite runs the Arq parts on a real
  `redis-server` when it is installed (`@pytest.mark.redis`, and in `ci.yml`).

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
