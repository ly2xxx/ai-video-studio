<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-2.md#piece-10@200fd80 -->
## Summary

Add a durable render worker that performs one resumable step per scene, keeps one bill per idempotency key, recovers due work, and escalates permanent failures to human takeover. The same behaviour is available inline without Redis and through an Arq/Redis worker with health checks, graceful shutdown, and JSON work.

## Behaviour

1. Given a due render job, when `RenderService.render_scene(job_id, attempt)` is called, then it performs one durable step and returns a non-negative delay in seconds, or `None` when no further step is needed.
2. Given a pending job whose approved video model is in the catalog, when the first step runs, then it gets the profile through `video_profile_of`, submits one `VideoRequest` whose prompt is the scene prompt plus `Name: description` for each character and whose length is `paid_seconds(...)`, and stores `render_submitted` with the provider job id and job status `submitted` before returning the poll delay.
3. Given a job stored as `submitted` with a provider job id, when a step runs, then it polls that provider job id and does not submit again.
4. Given the provider job is still running, when the step runs, then it returns `POLL_SECONDS` and leaves the job `submitted`.
5. Given the provider job has succeeded, when the step runs, then it stores the clip under `clip_key(run, key)`, records one `clip_stored` result, marks the job `succeeded` with `render_succeeded`, settles the run, and returns `None` in that order.
6. Given an immediate save of the provider job id is refused by the database, when the step runs, then it retries that save for up to one minute (`SAVE_PAUSES`) and logs the provider job id.
7. Given a transient provider failure, when the step runs, then it saves `RetryState` under the same idempotency key, queues the next attempt, and returns a delay from `RetryPolicy.delay`.
8. Given a transient provider failure happened at the provider, when the retry is prepared, then the stored provider job id is cleared; given only the ask failed or timed out, then the provider job id is kept and the step returns `TROUBLE_SECONDS` without consuming an attempt.
9. Given `RetryPolicy.delay(attempt, key)` is used, when it computes a delay, then the delay doubles per attempt, is capped at `longest_delay_seconds`, and is increased by up to half based on the key.
10. Given clip storage is unavailable, when the step runs, then it consumes no attempt and returns a storage wait that grows up to 10 minutes.
11. Given clip storage remains unavailable beyond `storage_patience`, when the step runs, then the job and run go to human takeover.
12. Given a permanent provider failure or `content_moderation`, when the step runs, then the job and run go to human takeover, no next attempt is queued, and other scenes' stored clips remain.
13. Given the fifth attempt (`max_attempts=5`) fails transiently, when the step runs, then the job and run go to human takeover and no next attempt is queued.
14. Given the approved video profile is unknown or of another kind, when the step runs, then the job and run go to human takeover without a provider submit.
15. Given the gateway factory reports `MissingKey` for the approved profile, when the step runs, then the job and run go to human takeover without a provider submit.
16. Given the job is already in a final state or the stored attempt is newer than the caller's attempt, when the step runs, then it returns `None` and changes no stored state.
17. Given the job's run is `cancelled`, when the step runs, then the job becomes `cancelled` and no provider submit occurs.
18. Given a submit response is lost after the provider accepted it, when the retry runs under the same idempotency key, then the mock ledger records one bill and the job stores the provider job id returned by the retry.
19. Given the process dies after submit or after clip storage, when recovery and the step run again, then the job resumes from the stored step and the ledger records one bill.
20. Given the database restarts after a retry state is saved, when the job is resumed, then it uses the same idempotency key and the ledger records one bill.
21. Given two workers act on the same job and the slower worker receives `StaleJob`, when the slower step returns, then it has not overwritten the job or result and the ledger records one bill for the idempotency key.
22. Given a run was approved with a video model, when `video_profile_of` is called after the catalog changes, then it returns the profile for that approved model; given the profile is missing or another kind, then it raises `UnknownProfile`.
23. Given `evolve` is called with the model as a keyword argument, when it runs, then it raises `TypeError` because its first parameter is positional-only.
24. Given a step for a run is already under way, when `advance_run(run_id, follow_up=False)` is called, then no follow-up advance job is queued; with `follow_up=True`, then `advance:<run>:next` is queued.
25. Given one scene's newest job is `human_takeover`, when `settle` runs, then the run becomes `human_takeover` with a reason beginning `s02: ` and no `advance_run` is called.
26. Given all scenes of a run have succeeded, when `settle` runs, then it calls `advance_run` for the run.
27. Given due runs and jobs exist, when `recover_stalled_work` runs, then it queues each due run with `follow_up=False`, queues each due job, and returns the number queued; given none are due, then it returns 0.
28. Given `InlineDispatcher` is connected without Redis, when it starts and every minute thereafter, then it calls the supplied `recover` hand.
29. Given `InlineDispatcher` meets a scene that must wait, when it drains, then it puts the scene back with its delay, does not hold up other work, and does not double a name already waiting; it leaves that waiting work for the next process.
30. Given `InlineDispatcher` work fails, when it retries, then it tries that work twice more and then records the failure without retrying again.
31. Given a queue is configured without Postgres and an S3 bucket, when settings or container startup validates it, then startup is refused.
32. Given `open_container` is called with a dispatcher, when the container is opened, then it uses that dispatcher and exposes `environ`, `artifacts`, and `runner`, with `environ` absent from `repr`.
33. Given `start_logging` is active and `httpx2` logs a signed link, when the link is logged, then only a warning is emitted and no full address is logged.
34. Given `WorkflowRunner.advance` meets `ArtifactNotFound`, when the run is advanced, then the run ends and no retry is queued for it.
35. Given the Arq dispatcher has Redis, when work is enqueued, then the names are `advance:<run>`, `advance:<run>:next` for a wanted follow-up that is under way, `render:<job>:<attempt>`, and `compensate:<task>`, and the work is JSON rather than pickle.
36. Given Redis is unreachable, when Arq dispatcher work is enqueued, then it logs a warning, does not raise, and leaves the work discoverable in Postgres by recovery.
37. Given the Arq worker runs a job that needs more time, when the step returns, then it raises `Retry(defer=seconds)`; the worker runs 10 jobs at once with `job_timeout=600`, `keep_result=0`, and no Arq retry limit.
38. Given the worker health server runs, when `/healthz` is requested, then it succeeds only if the main loop has turned within 30 seconds; when `/readyz` is requested, then it reports Postgres, Redis, and artifact store status by name without addresses and is not ready while stopping.
39. Given the API's `/readyz` is requested, when Redis is absent, then the answer does not ask Redis.
40. Given the worker receives SIGTERM, when stopping, then it takes no new work and waits up to `worker_grace_seconds` for in-flight work before cancelling; a thread is not waited for, and the process exits after closing.
41. Given the CI workflow runs, when the `postgres` job runs, then it has a `redis:7-alpine` service, sets `STUDIO_TEST_REDIS_URL`, and runs the Redis-marked tests.
42. Given the full offline suite, when it runs without network, secrets, AWS, Redis, or Postgres, then all existing tests and the new non-marked tests pass.

## Interfaces

- **`src/studio/domain/base.py`**: `def evolve[Model: DomainModel](model: Model, /, **changes: object) -> Model`.
- **`src/studio/gateways/catalog.py`**: `ModelCatalog.video_profile_of(self, chosen: VideoModelConfig) -> VideoProfile`; raises `UnknownProfile`.
- **`src/studio/graph/dispatcher.py`**: `RenderDispatcher.advance_run(self, run_id: str, *, follow_up: bool = True) -> None`.
- **`src/studio/worker/render_service.py`**:
  - `class RetryPolicy` with `max_attempts: int = 5`, `first_delay_seconds: float = 10`, `longest_delay_seconds: float = 300`, `patience: timedelta = timedelta(minutes=30)`, `storage_patience: timedelta = timedelta(hours=6)`, and `def delay(self, attempt: int, key: str) -> float`.
  - Constants `POLL_SECONDS = 5`, `TROUBLE_SECONDS = 30`, and `SAVE_PAUSES` for the one-minute submitted-id save retry schedule.
  - `class RenderService` with `def __init__(self, store: RunStore, artifacts: ArtifactStore, video: Callable[[VideoModelConfig], VideoGateway], dispatcher: RenderDispatcher, retry_policy: RetryPolicy | None = None, clock: Callable[[], datetime] = utc_now) -> None` and `async def render_scene(self, job_id: str, attempt: int) -> float | None`.
- **`src/studio/worker/recovery.py`**: `def settle(store: RunStore, dispatcher: RenderDispatcher, run_id: str) -> None`; `def recover_stalled_work(store: RunStore, dispatcher: RenderDispatcher, clock: Callable[[], datetime] = utc_now) -> int`.
- **`src/studio/store/run_store.py`**: `RunStore.list_runs_in(self, statuses: Sequence[RunStatus]) -> tuple[FilmRun, ...]`; `RunStore.list_jobs_in(self, statuses: Sequence[JobStatus]) -> tuple[RenderJob, ...]`.
- **`src/studio/worker/inline.py`**: `Hands`, the approved design's value carrying `advance`, `render`, and `recover`; `InlineDispatcher.connect(self, hands: Hands) -> None`; `InlineDispatcher.advance_run(self, run_id: str, *, follow_up: bool = True) -> None`.
- **`src/studio/settings.py`**: `Settings` gains `redis_url: str | None`, `worker_grace_seconds: int = 60`, `worker_health_port: int = 8081`, and `ffmpeg: str`.
- **`src/studio/container.py`**: `open_container(settings: Settings, environ: Mapping[str, str], dispatcher: RenderDispatcher) -> Iterator[Container]`; `Container` gains `environ` (absent from `repr`), `artifacts`, and `runner`.
- **`src/studio/logs.py`**: `def start_logging() -> None`.
- **`src/studio/worker/local.py`**: `def connected(container: Container, dispatcher: InlineDispatcher) -> Iterator[None]`.
- **`src/studio/worker/rendering.py`**: `def open_render_service(container: Container) -> RenderService`.
- **`src/studio/worker/arq_dispatcher.py`**: `def open_queue(url: str) -> ArqRenderDispatcher`; `class ArqRenderDispatcher` implements `RenderDispatcher`, constructed as `ArqRenderDispatcher(portal, redis)`, and uses the approved queue names and JSON work.
- **`src/studio/worker/process.py`**: `def work(container: Container, queue: ArqRenderDispatcher) -> None`; `python -m studio.worker` entry point.
- **`src/studio/worker/health.py`**: `class Pulse`; `def health_server(pulse: Pulse, checks, is_stopping, port: int) -> Thread`.
- **`tests/graph/queue.py`**: `Queue.advance_run(self, run_id: str, *, follow_up: bool = True) -> None`.
- **`pyproject.toml`**: add pinned `arq==0.28.0` and `anyio==4.16.0`; add marker `redis: needs a real Redis at STUDIO_TEST_REDIS_URL`; ignore the `Call to deprecated close` warning.
- **`.github/workflows/ci.yml`**: the `postgres` job gains a `redis:7-alpine` service and `STUDIO_TEST_REDIS_URL`.

## Out of scope

- New video provider adapters or catalog kinds beyond the approved video profiles and `video_profile_of`.
- Film assembly, review UX, frontend changes, or user accounts.
- Compensation behaviour beyond the existing worker queue name in the approved design.
- OPA sidecar, Temporal cluster, MCP server, Terraform-managed RDS or ElastiCache.
- Live network, AWS, Redis, or Postgres in default tests; real-service tests remain marked and CI-only.

## Open questions

None.
