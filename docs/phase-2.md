# Phase 2: work that survives failure

Five pieces turn an approved script into a film, and make every way it can go wrong a state somebody can read and act on.
Read [`design.md`](design.md) first. These sections are checked against the merged code, and corrected, before each piece starts.

## Piece 8: Artifact store

Files live behind one S3 interface, so the same code runs on a laptop with MinIO and on AWS with no keys at all.

- **`src/studio/artifacts/s3.py`**: `S3ArtifactStore(client, bucket, presign_client=None)` implements `ArtifactStore`, which gains `put_file(key, path, content_type)`, `download_to(key, path)` and
  `presign_get(key, expires_seconds) -> str`; the in-memory store gains them too. Large files stream; nothing reads a whole film into memory.
- **Settings**: `STUDIO_S3_BUCKET`, `STUDIO_S3_REGION`, `STUDIO_S3_ENDPOINT_URL` (MinIO only), `STUDIO_S3_PUBLIC_ENDPOINT_URL` (the address a browser can reach; used only to sign links). There is **no** setting for AWS keys: boto3's own
  chain finds them, which is EKS Pod Identity in the cluster.
- **Keys**: `runs/<run>/sources/…`, `runs/<run>/clips/<idempotency key>.mp4`, `runs/<run>/film/<version>.mp4`, and `tmp/<run>/…` for anything a lifecycle rule may expire.
- `python -m studio.artifacts.ensure_bucket` makes the bucket when it is missing and can run twice; for Compose and tests, not AWS.
- A missing key is `ArtifactNotFound`; other S3 errors are `ArtifactStoreUnavailable`, with the key and no credentials. `/readyz` checks the bucket.
- **Tests**: one contract suite runs against the in-memory store and moto; paging over more than 1,000 keys; deleting more than 1,000; the signed link uses the public address.

## Piece 9: Video gateway

Rendering is slow and paid, so it is submit, poll, fetch, and the same request can never be billed twice.

- **`src/studio/gateways/video.py`**: `class VideoGateway(Protocol)` with `async submit(VideoRequest) -> ProviderJob`, `async poll(provider_job_id) -> ProviderJob`, `async fetch(provider_job_id, destination: Path) -> None`.
  `VideoRequest(idempotency_key, prompt, duration_seconds, resolution, model)`; `ProviderJob(id, state` queued, running, succeeded or failed`, error: VideoError | None)`.
  `VideoGatewayError(kind: RenderErrorKind, message)`.
- **`error_map.py`**: one pure function from HTTP status and provider code to `RenderErrorKind`: timeouts and lost connections → timeout; 429 → rate_limited; 5xx → server_error; a moderation code → content_moderation; 409 → conflict;
  any other 4xx → provider_rejected.
- **`litellm_video.py`**: `LiteLLMVideoAdapter(client: AsyncOpenAI, profile)`, over `client.videos`, sending the key as `Idempotency-Key`. SDK retries are off: the worker owns retries.
- **`direct_video.py`**: `DirectVideoAdapter(http, profile, dialect)`. A `VideoDialect` protocol turns a request into the vendor's HTTP call and its answers into `ProviderJob`; `GenericJsonDialect` is the example. A new vendor is a new dialect.
- **`mock_video.py`**: `MockVideoAdapter(script_of_failures, clip_maker)`. It keeps a ledger of `billed` keys: submitting a known key returns the same job and bills nothing. `FfmpegClipMaker` makes a real, repeatable MP4 (a colour from the key, the
  scene's length); `BytesClipMaker` makes a few fixed bytes for fast tests. Failures are set per scene and attempt.
- **Catalog**: `VideoProfile`, a union told apart by `kind`, gains the profiles for LiteLLM (`openai`) and for a vendor (`direct`), with `base_url` and `api_key_env` beside what `MockVideo` has.
- **Tests**: a table for the error map; both HTTP adapters send the key and the same key again on a second submit; moderation arriving through `poll`; the ledger; the same key makes the same clip.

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
- **Watch**: `GET /api/runs/{id}/film` → `FilmLinks(video_url, captions_url, expires_at)`.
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
