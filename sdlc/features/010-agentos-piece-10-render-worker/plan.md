<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-2.md#piece-10@9305af0 -->
## Approach
Implement the approved three-phase render-worker slice: Phase 1 makes one scene’s render step durable and adds due-work recovery; Phase 2 removes Redis from local/API use and wires settings, container, logging, runner, and `InlineDispatcher`; Phase 3 adds the Arq/Redis dispatcher, worker process, health server, SIGTERM handling, and CI Redis service. Every phase proves its behaviour with offline pytest tests and leaves existing tests passing.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `RenderService.render_scene` does one durable render step, saves the provider id, stores the clip, records success, settles, retries under one key, bounds storage waits, and escalates permanent failures/unknown profiles/missing keys. | 1–17, 22–23 | 1 |
| A retry, lost answer, death after submit or clip storage, database restart, moderation, storage outage/hang, exhausted attempts, or slower worker leaves one bill per idempotency key and lets `StaleJob` make the slower worker yield. | 18–21 | 1 |
| `advance_run` accepts `follow_up`, recovery queues due runs/jobs with `follow_up=False`, settles human takeover with `s02: …`, and advances only when all scenes succeed. | 24–27 | 1 |
| `InlineDispatcher` runs due work in one thread without Redis, defers waiting scenes, recovers at startup and every minute, retries failed work twice more; the Arq path uses JSON work, `advance`/`render`/`compensate` names, recovery, `Retry(defer=...)`, a 10-at-once worker with 600-s timeout and no Arq retry limit, and keeps going through Redis absence. | 28–30, 35–37, 40 | 2, 3 |
| Settings, container, API, logging, run ending, health, shutdown, and CI match the approved design: queue requires Postgres and S3, `open_container` takes a dispatcher, signed-link logging warns only, `ArtifactNotFound` ends a run, `/healthz`/`/readyz` report without addresses, SIGTERM waits up to `worker_grace_seconds`, and CI runs Redis-marked tests. | 31–34, 38–39, 41 | 2, 3 |
| The existing tests still pass. | 42 | 1, 2, 3 |

## Phase 1: Durable render step and recovery
<!-- phase: 1 -->
<!-- targets: src/studio/domain/base.py, src/studio/gateways/catalog.py, src/studio/graph/dispatcher.py, src/studio/store/run_store.py, src/studio/worker/inline.py, src/studio/worker/recovery.py, src/studio/worker/render_service.py, tests/graph/queue.py, tests/domain/test_base.py, tests/gateways/test_catalog.py, tests/worker/test_render_service.py, tests/worker/test_recovery.py -->
<!-- frozen: tests/store/**, tests/api/**, tests/graph/test_workflow.py, tests/graph/test_crashes.py, tests/worker/test_inline.py -->

**Goal:** A scene can be submitted, polled, retried, recovered, and escalated by `RenderService`, with one ledger bill per idempotency key and due work discoverable by `recover_stalled_work`.

**Changes:**
- `src/studio/domain/base.py`: change the signature to `def evolve[Model: DomainModel](model: Model, /, **changes: object) -> Model:` so `model` is positional-only. Keep validation by constructing the model again; do not use `model_copy(update=...)`.
- `src/studio/gateways/catalog.py`: add `def video_profile_of(self, chosen: VideoModelConfig) -> VideoProfile:` to `ModelCatalog`. Find the profile by the catalog profile id already stored on `chosen`; call the existing `video_profile(profile_id)`. If the id is missing, the returned value is not a `VideoProfile`, or the profile config does not match the approved model, raise `UnknownProfile(profile_id)`.
- `src/studio/graph/dispatcher.py`: change `RenderDispatcher.advance_run` to `def advance_run(self, run_id: str, *, follow_up: bool = True) -> None:`. Keep `render_scene(job_id: str, attempt: int = 1, delay_seconds: float = 0) -> None` and `compensate(task_id: str) -> None`.
- `src/studio/store/run_store.py`: add `def list_runs_in(self, statuses: Sequence[RunStatus]) -> tuple[FilmRun, ...]` and `def list_jobs_in(self, statuses: Sequence[JobStatus]) -> tuple[RenderJob, ...]`. Return `()` for an empty sequence. Use the existing `_read` helper and existing row models; do not add migrations or columns.
- `src/studio/worker/inline.py`: change `InlineDispatcher.advance_run` to `def advance_run(self, run_id: str, *, follow_up: bool = True) -> None`. Queue `advance:<run_id>` unless that name is already queued or running. If it is already present and `follow_up` is true, queue `advance:<run_id>:next`; if `follow_up` is false, do nothing. Keep existing render/compensate behaviour otherwise.
- `src/studio/worker/render_service.py`: create the module with:
  - `POLL_SECONDS: float = 5.0`, `TROUBLE_SECONDS: float = 30.0`, `STORAGE_LONGEST_SECONDS: float = 600.0`, and `SAVE_PAUSES: tuple[float, ...] = (0.0, 0.0, 5.0, 10.0, 15.0, 30.0)`.
  - `@dataclass(frozen=True) class RetryPolicy` with `max_attempts: int = 5`, `first_delay_seconds: float = 10`, `longest_delay_seconds: float = 300`, `patience: timedelta = timedelta(minutes=30)`, `storage_patience: timedelta = timedelta(hours=6)`, and `def delay(self, attempt: int, key: str) -> float`.
  - `RetryPolicy.delay` uses `base = min(first_delay_seconds * 2 ** max(0, attempt - 1), longest_delay_seconds)`, derives a deterministic fraction from `hashlib.sha256(key.encode("utf-8")).digest()[:8]`, adds up to half of `base`, and returns `min(longest_delay_seconds, base + fraction * base / 2)`.
  - `class RenderService` with `def __init__(self, store: RunStore, artifacts: ArtifactStore, video: Callable[[VideoModelConfig], VideoGateway], dispatcher: RenderDispatcher, retry_policy: RetryPolicy | None = None, clock: Callable[[], datetime] = utc_now) -> None` and `async def render_scene(self, job_id: str, attempt: int) -> float | None`.
  - `render_scene` reads `job = store.get_job(job_id)` and `run = store.get_run(job.run_id)`. If the job is final (`succeeded`, `cancelled`, `human_takeover`) or the stored attempt is newer than `attempt`, return `None` without writing. If the run is `cancelled`, mark the job `cancelled` with a `cancelled` step and return `None`.
  - Read the approved `VideoModelConfig` from the run’s existing latest approval. If it is absent, call human takeover.
  - Call `video(chosen)` inside named exception handling. Catch `UnknownProfile`, `MissingKey`, permanent `VideoGatewayError` kinds (`content_moderation`, `provider_rejected`), and `AlreadyRecorded` where appropriate; expected failures become stored state.
  - On a pending job, build one `VideoRequest`: prompt is the scene prompt plus `Name: description` for each character; length is `chosen.paid_seconds(...)`; idempotency key is the job id. Call `await gateway.submit(request)`. Save the returned provider job id immediately by evolving the job to `status=JobStatus.submitted` and the existing provider-id field, with step action `render_submitted`. Retry this save with `SAVE_PAUSES` on `SQLAlchemyError`; log the provider job id on each refused save. After the save, return `POLL_SECONDS`.
  - On a submitted job with a provider id, call `await gateway.poll(provider_id)`. If still running, return `POLL_SECONDS`. If succeeded, fetch to a temporary file, put the bytes under `clip_key(run, job scene key)`, add exactly one `clip_stored` result, mark the job `succeeded` with `render_succeeded`, call `settle(store, dispatcher, run_id)`, and return `None`, in that order. If `AlreadyRecorded` is raised by `add_result`, treat the result as already stored and continue.
  - On `ArtifactStoreUnavailable`, consume no provider attempt. Store a retry-wait state on the existing job/retry fields, return a wait that grows to `STORAGE_LONGEST_SECONDS`, and after `storage_patience` call human takeover.
  - On a transient provider failure, if the fifth attempt is already used or the failure is permanent, call human takeover and do not queue another attempt. Otherwise save `RetryState` under the same idempotency key, clear the provider job id only for a provider-side failure, keep it for an ask-only failure or timeout, call `dispatcher.render_scene(job_id, attempt + 1, delay)`, and return the delay. An ask-only failure returns `TROUBLE_SECONDS` and consumes no attempt.
  - On `StaleJob`, return `None` without overwriting job or result.
- `src/studio/worker/recovery.py`: create `def settle(store: RunStore, dispatcher: RenderDispatcher, run_id: str) -> None` and `def recover_stalled_work(store: RunStore, dispatcher: RenderDispatcher, clock: Callable[[], datetime] = utc_now) -> int`.
  - `settle` groups `store.list_jobs(run_id)` by scene key and uses the newest job per scene. If any newest job is `human_takeover`, transition the run to `RunStatus.human_takeover` with the run’s existing reason/failure field beginning `s02: ` and return without calling `advance_run`. If every newest job is `succeeded`, call `dispatcher.advance_run(run_id)`. Otherwise do nothing.
  - `recover_stalled_work` queues each due run with `dispatcher.advance_run(run.id, follow_up=False)` and each due job with `dispatcher.render_scene(job.id, job attempt, 0)`. Due runs are existing rendering runs; due jobs are pending, submitted, or retry-scheduled jobs whose existing retry time is absent or `<= clock()`. Return the total queued; return `0` when none.
- `tests/graph/queue.py`: extend `Queue` with `def advance_run(self, run_id: str, *, follow_up: bool = True) -> None`. Record `advance:<run_id>`; if already present and `follow_up` is true, record `advance:<run_id>:next`; if already present and `follow_up` is false, do nothing. Keep existing render/compensate recording.
- `tests/domain/test_base.py`: add `test_evolve_rejects_model_as_keyword` using `pytest.raises(TypeError): evolve(model=make_run(), status=RunStatus.cancelled)`.
- `tests/gateways/test_catalog.py`: add `test_video_profile_of_returns_approved_model_after_catalog_change` and `test_video_profile_of_raises_unknown_profile_for_missing_or_wrong_kind`. Use `load_catalog` and existing builders; assert returned profile id/config and `UnknownProfile`.
- `tests/worker/test_render_service.py`: add offline tests with `RunStore` on SQLite, `InMemoryArtifactStore`, `Queue`, and the existing `MockVideoAdapter` ledger. Cover submit-save-before-poll, running poll, success order, lost submit answer, transient provider failure vs ask-only failure, storage wait and storage patience, permanent failure and moderation keeping other clips, fifth-attempt takeover, unknown profile/missing key without submit, final/stale attempt no-op, cancelled run, `StaleJob`, death after submit, death after clip storage, database restart, and refused immediate provider-id save. Assert ledger `billed` has one entry per idempotency key and `submitted` has one submit where expected.
- `tests/worker/test_recovery.py`: add `test_settle_human_takeover_uses_s02_reason_without_advance`, `test_settle_advances_only_when_all_scenes_succeeded`, `test_recover_stalled_work_queues_runs_without_follow_up_and_jobs`, and `test_recover_stalled_work_returns_zero_when_nothing_due`. Use `Queue` and assert exact call list.

**Definition of done:**
- [ ] `tests/domain/test_base.py`, `test_evolve_rejects_model_as_keyword`: proves spec 23; no teardown needed.
- [ ] `tests/gateways/test_catalog.py`, `test_video_profile_of_returns_approved_model_after_catalog_change` and `test_video_profile_of_raises_unknown_profile_for_missing_or_wrong_kind`: prove spec 22; no external fixtures.
- [ ] `tests/worker/test_render_service.py`, tests named above: prove spec 1–21; fixture uses SQLite `engine`, `tmp_path`, `InMemoryArtifactStore`, `Queue`, and `MockVideoAdapter`; dispose engine and close artifact store in fixture teardown; no threads or servers.
- [ ] `tests/worker/test_recovery.py`, tests named above: prove spec 24–27; use `Queue` and SQLite store; no teardown beyond engine disposal.
- [ ] `tests/graph/queue.py` records `advance:<run>:next` only when `follow_up=True` and `advance:<run>` is already under way.

**Verify:**
```bash
python -m pytest tests/domain/test_base.py tests/gateways/test_catalog.py tests/worker/test_render_service.py tests/worker/test_recovery.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Studio without Redis
<!-- phase: 2 -->
<!-- targets: pyproject.toml, uv.lock, src/studio/settings.py, src/studio/logs.py, src/studio/container.py, src/studio/graph/runner.py, src/studio/api/__main__.py, src/studio/api/contract.py, src/studio/worker/inline.py, src/studio/worker/local.py, src/studio/worker/rendering.py, tests/api/conftest.py, tests/api/test_runs.py, tests/api/test_uploads.py, tests/api/test_main.py, tests/test_container.py, tests/test_logs.py, tests/worker/test_inline.py, tests/graph/test_crashes.py -->
<!-- frozen: tests/store/**, tests/api/test_access.py, tests/api/test_contract.py, tests/api/test_storage_ready.py, tests/worker/test_render_service.py, tests/worker/test_recovery.py -->

**Goal:** The API and local test studio run due render work in one thread without Redis, and container/settings/logging/run-ending behaviour matches the approved design.

**Changes:**
- `pyproject.toml`: add pinned `arq==0.28.0` and `anyio==4.16.0`; add pytest marker `redis: needs a real Redis at STUDIO_TEST_REDIS_URL`; add a pytest warning filter ignoring `Call to deprecated close`.
- `uv.lock`: update with the new pins.
- `src/studio/settings.py`: add `redis_url: str | None = None`, `worker_grace_seconds: int = 60`, `worker_health_port: int = 8081`, and `ffmpeg: str = "ffmpeg"`. Apply the existing `_absent_when_empty` treatment to `redis_url`.
- `src/studio/logs.py`: add `def start_logging() -> None`. Configure root logging once; set `logging.getLogger("httpx2")` to `WARNING`; install a filter on that logger that replaces any `http://` or `https://` signed-link message with a fixed warning such as `signed link logged by httpx2`, sets level `WARNING`, and clears args. No full address may reach handlers.
- `src/studio/container.py`: change `open_container` to `def open_container(settings: Settings, environ: Mapping[str, str], dispatcher: RenderDispatcher) -> Iterator[Container]`. Before opening resources, raise `ValueError("a queue needs Postgres and an S3 bucket")` when `settings.redis_url` is set and either `settings.database_url` is empty or `settings.s3_bucket` is empty. Extend `Container` with `environ: Mapping[str, str]` (`repr=False`), `artifacts: ArtifactStore`, and `runner: WorkflowRunner`. Use the supplied `dispatcher` in the container; do not create an `InlineDispatcher` inside `open_container`.
- `src/studio/graph/runner.py`: handle `ArtifactNotFound` in `WorkflowRunner.advance`. Catch only `ArtifactNotFound`; transition the run to its existing failed/ended status with a step action such as `artifact_not_found`; do not use the normal retry/failure path and do not enqueue another advance job.
- `src/studio/api/__main__.py`: create one `InlineDispatcher`, call `start_logging()`, open the container with `open_container(settings, os.environ, dispatcher)`, enter `connected(container, dispatcher)`, and run the app. Do not create a second dispatcher inside the container.
- `src/studio/api/contract.py`: keep `render_contract()` compiling after the container signature change; update imports/call sites only if needed. Do not change route shapes.
- `src/studio/worker/inline.py`: replace the connector with `@dataclass(frozen=True) class Hands: advance: Callable[[str], None]; render: Callable[[str, int], float | None]; recover: Callable[[], int]`. Add `def connect(self, hands: Hands) -> None`. Keep `advance_run(run_id: str, *, follow_up: bool = True) -> None`, `render_scene(job_id: str, attempt: int = 1, delay_seconds: float = 0) -> None`, `compensate(task_id: str) -> None`, `drain()`, and `working()`.
  - Work names are `advance:<run>`, `advance:<run>:next`, `render:<job>:<attempt>`, and `compensate:<task>`.
  - `connect` calls `hands.recover()` immediately and records the next recovery at `time.monotonic() + 60`.
  - `drain()` runs only due work; a scene that returns a delay is put back with that delay and never holds up other work; a name already waiting is not doubled; waiting work is left for the next process. At the end of `drain()`, due work is finished.
  - `_try` retries failed work twice more using `PAUSES = (0.0, 0.0)`; after the third failure it records the failure and does not retry again.
- `src/studio/worker/rendering.py`: add `def open_render_service(container: Container) -> RenderService`. Build `RenderService` with `container.store`, `container.artifacts`, `container.dispatcher`, and a `video` callable that resolves `container.catalog.video_profile_of(chosen)` and calls `make_video_gateway(profile, container.environ, httpx2.Client(), FfmpegClipMaker(Ffmpeg(container.settings.ffmpeg)))`. Use the real `FfmpegClipMaker` and `Ffmpeg` imports already present in the repository.
- `src/studio/worker/local.py`: add `@contextmanager def connected(container: Container, dispatcher: InlineDispatcher) -> Iterator[None]`. Open `render_service = open_render_service(container)`. Connect `Hands(advance=container.runner.advance, render=lambda job_id, attempt: asyncio.run(render_service.render_scene(job_id, attempt)), recover=lambda: recover_stalled_work(container.store, dispatcher))`. On exit call `dispatcher.drain()`.
- `tests/worker/test_inline.py`: update to construct `Hands`; prove recovery at start and after one minute by advancing the dispatcher’s recovery deadline, no doubled waiting name, deferred scene does not hold other work, and failed work is tried twice more then recorded.
- `tests/test_container.py`: update every `open_container` call with a dispatcher. Assert `container.dispatcher is dispatcher`, `repr(container)` does not contain the environment mapping, and `container.artifacts` and `container.runner` exist. Assert queue-without-S3/Postgres raises `ValueError`.
- `tests/test_logs.py`: call `start_logging()`, emit an `httpx2` INFO message containing `https://example.test/object?X-Amz-Signature=secret`, assert the full address is absent and a warning was emitted.
- `tests/api/conftest.py`, `tests/api/test_runs.py`, `tests/api/test_uploads.py`, `tests/api/test_main.py`: update studio/container construction to pass an `InlineDispatcher` and enter `connected`; keep existing API assertions and teardown.
- `tests/graph/test_crashes.py`: add `test_artifact_not_found_ends_run_without_retry`; use the existing crash fixtures, raise `ArtifactNotFound` from the artifact read, assert the run ends and the `Queue` has no retry/advance entry after the failure.

**Definition of done:**
- [ ] `tests/test_container.py`: proves spec 31–32; use SQLite/S3-free fixtures and a recording dispatcher; dispose engines and temporary directories.
- [ ] `tests/test_logs.py`: proves spec 33; use `caplog` and no network.
- [ ] `tests/graph/test_crashes.py`, `test_artifact_not_found_ends_run_without_retry`: proves spec 34; assert no `advance_run` retry call.
- [ ] `tests/worker/test_inline.py`: proves spec 28–30; use fake `Hands` callables and SQLite where needed; no background thread left because `drain()` finishes due work.
- [ ] `tests/api/test_runs.py`, `tests/api/test_uploads.py`, `tests/api/test_main.py`: prove API/local startup still works with `open_container(settings, environ, dispatcher)` and `connected`.
- [ ] `tests/worker/test_inline.py` also asserts a waiting `render:<job>:<attempt>` is deferred without doubling its name and other due work runs.

**Verify:**
```bash
python -m pytest tests/test_container.py tests/test_logs.py tests/graph/test_crashes.py tests/worker/test_inline.py tests/api/test_runs.py tests/api/test_uploads.py tests/api/test_main.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Arq queue, worker, health, and CI
<!-- phase: 3 -->
<!-- targets: .github/workflows/ci.yml, src/studio/api/__main__.py, src/studio/api/app.py, src/studio/worker/__main__.py, src/studio/worker/arq_dispatcher.py, src/studio/worker/health.py, src/studio/worker/process.py, tests/worker/test_health.py, tests/worker/test_process.py, tests/test_ci.py, tests/api/test_storage_ready.py -->
<!-- frozen: tests/worker/test_render_service.py, tests/worker/test_recovery.py, tests/worker/test_inline.py, tests/test_container.py, tests/test_logs.py, tests/api/test_runs.py, tests/api/test_uploads.py, tests/api/test_main.py, tests/graph/test_crashes.py -->

**Goal:** Redis-backed work is JSON, named exactly as approved, recovered without loss, served by a 10-at-once Arq worker with health endpoints and graceful SIGTERM, and CI runs Redis-marked tests.

**Changes:**
- `.github/workflows/ci.yml`: the `postgres` job gains a `redis:7-alpine` service on port 6379 with a health check, sets `STUDIO_TEST_REDIS_URL: redis://localhost:6379/0`, and runs the Redis-marked tests with `python -m pytest -q -m redis`.
- `src/studio/worker/arq_dispatcher.py`: create:
  - `def open_queue(url: str, tries: int = 1) -> ArqRenderDispatcher`.
  - `class ArqRenderDispatcher` constructed as `ArqRenderDispatcher(portal, redis)`, implementing `RenderDispatcher` and callable from any thread through an AnyIO blocking portal.
  - `advance_run(run_id: str, *, follow_up: bool = True)`: enqueue function `advance` with JSON args `(run_id, follow_up)`. Job id is `advance:<run_id>` unless that id is already queued/running; then with `follow_up=True` use `advance:<run_id>:next`, and with `follow_up=False` do nothing.
  - `render_scene(job_id: str, attempt: int = 1, delay_seconds: float = 0)`: enqueue function `render`, JSON args `(job_id, attempt)`, job id `render:<job_id>:<attempt>`, with `_defer_by=delay_seconds`.
  - `compensate(task_id: str)`: enqueue function `compensate`, JSON args `(task_id,)`, job id `compensate:<task_id>`.
  - Redis absence (`redis.exceptions.ConnectionError`, `OSError`) logs one warning and returns; it never raises.
  - Use Arq’s JSON serializer/deserializer, not Arq’s default pickle. Enqueue only JSON-serializable tuples/strings/numbers, never Pydantic models.
  - Add `def close(self) -> None` that closes the Redis client and portal; tests and `__main__` call it.
- `src/studio/worker/process.py`: add `def work(container: Container, queue: ArqRenderDispatcher) -> None`. Build an `arq.Worker` with `functions` mapping `"advance"`, `"render"`, `"compensate"` to async handlers, `max_jobs=10`, `job_timeout=600`, `keep_result=0`, `max_tries=0`, `handle_signals=False`, and JSON serializer/deserializer.
  - `advance` handler runs `container.runner.advance(run_id)` in a worker thread via `anyio.to_thread.run_sync`.
  - `render` handler calls `await open_render_service(container).render_scene(job_id, attempt)`. If the result is a float delay, raise `arq.Retry(defer=delay)`; if `None`, return.
  - `compensate` handler calls the existing compensation path.
  - Run `recover_stalled_work(container.store, container.dispatcher)` before starting and every 60 seconds from a daemon thread; stop that thread in a `finally`.
  - If Redis disappears, log and restart the Arq worker in `_run`; preserve Arq’s own place for in-flight jobs.
- `src/studio/worker/__main__.py`: add `main()`. Call `start_logging()`, read `Settings()`, require `settings.redis_url`, create `queue = open_queue(settings.redis_url, tries=4)`, open `open_container(settings, os.environ, queue)`, call `work(container, queue)`, and close the queue in `finally`.
- SIGTERM: install a handler in `src/studio/worker/__main__.py` that stops accepting new work, waits up to `settings.worker_grace_seconds` for in-flight work, cancels remaining work, closes Redis, and calls `os._exit(0)`. Do not join a thread that cannot be cancelled.
- `src/studio/worker/health.py`: add `class Pulse` with `def beat(self) -> None`, `last: float`, and `def alive(self, within: float = 30.0) -> bool`. Add `def health_server(pulse: Pulse, checks: Mapping[str, Callable[[], bool]], is_stopping: Callable[[], bool], port: int) -> Thread`. The thread serves:
  - `/healthz`: 200 `{"ok": true}` only when `pulse.alive(30)`; otherwise 503 `{"ok": false}`.
  - `/readyz`: 200 `{"ready": true}` only when not stopping and every check returns true; otherwise 503 `{"ready": false, "failing": [names]}`. Never include addresses or exception strings.
  - Use `http.server.ThreadingHTTPServer` on `127.0.0.1`; return a daemon thread with `server.shutdown`/`server.server_close` available for tests.
- `src/studio/api/__main__.py`: when `settings.redis_url` is set, create `queue = open_queue(settings.redis_url)`, use it as the container dispatcher, and close it on exit; when absent, keep the Phase 2 `InlineDispatcher` and `connected` path.
- `src/studio/api/app.py`: ensure `/readyz` uses only the container’s existing checks and never adds a Redis check; report names only.
- `tests/worker/test_health.py`: start `health_server` on a free port, request `/healthz` and `/readyz` with `urllib.request`. Assert stale `pulse.last` gives 503, fresh gives 200, failing checks return the failing names and no URL text, and `is_stopping=True` gives 503. Teardown: call `server.shutdown()`, `server.server_close()`, join the thread.
- `tests/worker/test_process.py`: unmarked tests assert `work` has the expected Arq settings and names, and that `Retry(defer=...)` is raised for a non-`None` render result. Marked `@pytest.mark.postgres` / `@pytest.mark.redis` tests use `STUDIO_TEST_POSTGRES_URL`, `STUDIO_TEST_REDIS_URL`, and the existing moto S3 fixture to prove API-to-clips, second worker resume, emptied queue loses nothing, Redis-away dispatcher logs and does not raise, decision during render survives, recovery does not double, slow model does not hold up end, and command starts/stops. Close queues and workers in fixtures.
- `tests/test_ci.py`: parse `.github/workflows/ci.yml` with `yaml.safe_load`; assert the `postgres` job has a `redis:7-alpine` service, `STUDIO_TEST_REDIS_URL`, and a run step containing `-m redis`.
- `tests/api/test_storage_ready.py`: assert API `/readyz` when Redis is absent does not include a Redis check and still reports its existing checks.

**Definition of done:**
- [ ] `tests/worker/test_health.py`: proves spec 38; no server leak because every test shuts down and joins the health thread.
- [ ] `tests/worker/test_process.py`, unmarked Arq settings tests: prove spec 35–37 shape; marked tests prove spec 35–37 and 40 on real Postgres/Redis with moto storage; skip cleanly without marked services.
- [ ] `tests/test_ci.py`, `test_postgres_job_runs_redis_marked_tests`: proves spec 41.
- [ ] `tests/api/test_storage_ready.py`: proves spec 39; no Redis address or Redis dependency added to API readiness.
- [ ] `src/studio/worker/arq_dispatcher.py` uses job ids `advance:<run>`, `advance:<run>:next`, `render:<job>:<attempt>`, and `compensate:<task>`; tests assert the exact names and JSON args.

**Verify:**
```bash
python -m pytest tests/worker/test_health.py tests/worker/test_process.py tests/test_ci.py tests/api/test_storage_ready.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Losing a provider job id on a refused database write can cause a second bill. Phase 1’s refused-save test and ledger assertions catch this.
- Storage waits or `StaleJob` could overwrite a newer job. Phase 1’s storage-patience, stale-attempt, and slower-worker tests catch this.
- `InlineDispatcher` could double a waiting name or block due work behind a deferred scene. Phase 2’s inline tests catch this.
- `ArtifactNotFound` could be treated as retryable and queue forever. Phase 2’s crash test catches this.
- Arq could serialize work as pickle or lose jobs when Redis disappears. Phase 3’s dispatcher/process tests and JSON-name assertions catch this.
- Health endpoints could expose addresses or leak a server thread. Phase 3 health tests and teardown catch this.
- CI could omit Redis-marked tests. Phase 3’s CI workflow test and final CI run catch this.

## Open questions
None. Existing `RetryState`, `RenderJob`, `Step`, and approval fields are used as they stand; this plan does not add new domain fields.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/010-agentos-piece-10-render-worker/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/010-agentos-piece-10-render-worker`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

