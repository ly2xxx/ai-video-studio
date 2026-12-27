<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-2.md#piece-12@e5a9a12 -->
## Approach
Build the smallest tracing and eval layer in four reviewable steps: persist sanitized OpenTelemetry spans under the run id; wrap the existing collaborators and graph nodes without changing their protocols; wire the reader, tracer, API route and worker wrappers through the container; then add the offline eval suite and CI check. Every step keeps the current workflow intact and proves itself with in-process tests against SQLite and mock gateways.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| A run’s work is one trace whose id is the run id, with spans from its steps and calls (`evidence.ingest`, `evidence.retrieve`, `script.write`, `policy.evaluate`, `video.submit`, `video.poll`, `video.fetch`) hanging from the run’s root or its step, also when two workers take part. | 1, 2, 8, 9, 10, 11, 12, 18, 19 | 1–3 |
| `GET /api/runs/{id}/trace` returns the run’s spans earliest first, and 404 for a run nobody made. | 3, 4, 5, 6, 7 | 1, 3 |
| Spans hold only the approved ids, counts, scores, model, token counts, cost, attempt, idempotency key, outcome and failure kind; no prompt, document text, error message or key appears. | 11, 12, 13 | 1, 2 |
| Tracing wraps the studio without changing how its collaborators behave, and a collector or database that is away costs only spans and a log line: nobody is held up and no run fails. | 14, 15, 16, 17, 18, 19 | 1–3 |
| `python -m studio.evals` prints one line per check and exits 1 on failure; CI runs it, each check fails on a deliberately broken case, and the over-budget case continues when its rule is removed. | 20, 21, 22, 23, 24, 25, 26, 27 | 4 |
| The existing tests still pass. | 28 | 1–4 |

## Phase 1: Spans and where they are kept
<!-- phase: 1 -->
<!-- targets: pyproject.toml, uv.lock, src/studio/settings.py, src/studio/store/tables.py, migrations/versions/0003_run_spans.py, src/studio/telemetry/__init__.py, src/studio/telemetry/run_context.py, src/studio/telemetry/run_spans.py, src/studio/telemetry/setup.py, tests/telemetry/__init__.py, tests/telemetry/spans.py, tests/telemetry/test_run_context.py, tests/telemetry/test_run_spans.py, tests/telemetry/test_setup.py -->
<!-- frozen: tests/api/**, tests/graph/**, tests/worker/**, tests/rag/**, tests/store/**, tests/domain/**, tests/gateways/**, tests/film/**, tests/policy/**, tests/conftest.py, tests/builders.py -->

**Goal:** A run id becomes an OpenTelemetry trace id, and sanitized spans are stored and read back in `started_at` order.

**Changes:**
- `pyproject.toml`: add exact pins `opentelemetry-sdk==1.46.2` and `opentelemetry-exporter-otlp-proto-http==1.46.2` to the runtime dependencies. Regenerate `uv.lock` with the project’s locked-update command.
- `src/studio/settings.py`: import `HttpUrl` from `pydantic`; add `otlp_endpoint: HttpUrl | None = None` to `Settings`. It reads `STUDIO_OTLP_ENDPOINT`; apply the existing `_absent_when_empty` before-validator so unset or empty becomes `None`.
- `src/studio/store/tables.py`: add `RunSpanRow(Base)` with `__tablename__ = "run_spans"`, columns `run_id: Mapped[str] = mapped_column(Text, primary_key=True)`, `id: Mapped[str] = mapped_column(Text, primary_key=True)`, `started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)`, `body: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)`. No foreign key.
- `migrations/versions/0003_run_spans.py`: create and drop `run_spans`; set `down_revision` to the `revision` value in `0002_evidence_and_reviews.py`.
- `src/studio/telemetry/__init__.py`: export `in_run`, `root_id`, `RunAttributes`, `RunSpans`, `RunTrace`, `SpanView`, `open_tracing`, `make_exporters`. Phase 2 adds the traced wrapper exports.
- `src/studio/telemetry/run_context.py`: add
  ```python
  def root_id(run_id: str) -> str:
      return run_id[:16]

  @contextmanager
  def in_run(
      run_id: str,
      attributes: Mapping[str, object] | None = None,
  ) -> Iterator[None]: ...

  class RunAttributes(SpanProcessor):
      def on_start(self, span: Span, parent_context: Context | None = None) -> None: ...
  ```
  `in_run` builds `SpanContext(trace_id=int(run_id, 16), span_id=int(root_id(run_id), 16), is_remote=False, trace_flags=TraceFlags(TraceFlags.SAMPLED))`, attaches a `NonRecordingSpan` with `set_span_in_context`, sets a module-private `ContextVar` holding `dict(attributes or {})`, and resets both on exit. `RunAttributes` reads that `ContextVar` on each new span and calls `span.set_attribute(key, value)` for scalar values.
- `src/studio/telemetry/run_spans.py`: add
  ```python
  class SpanView(DomainModel):
      id: str
      parent_id: str | None
      name: str
      started_at: datetime
      duration_ms: float
      status: Literal["ok", "error"]
      attributes: Mapping[str, object]

  class RunTrace(DomainModel):
      run_id: str
      spans: tuple[SpanView, ...]

  class RunSpans(SpanExporter):
      def __init__(self, sessions: SessionFactory) -> None: ...
      def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult: ...
      def shutdown(self) -> None: ...
      def trace(self, run_id: str) -> RunTrace: ...
  ```
  Define `_SAFE_ATTRIBUTES` to include exactly: `run.id`, `scene.id`, `studio.scene_id`, `render.job_id`, `video.provider_job_id`, `evidence.id`, `evidence.ids`, `evidence.count`, `studio.count`, `studio.score`, `studio.attempt`, `studio.idempotency_key`, `studio.outcome`, `studio.cost_usd`, `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.total_tokens`, `error.type`. `export` converts each `ReadableSpan` to `SpanView`, filters attributes through that set, stores `body = span_view.model_dump(mode="json")`, and never stores `to_json`, events, prompts or raw attributes. Catch `SQLAlchemyError`, log exactly one warning with only the exception class name, and return `SpanExportResult.SUCCESS` without raising. `trace` selects rows for `run_id`, orders by `started_at` then `id`, and validates each `body` back into `SpanView`.
- `src/studio/telemetry/setup.py`: add
  ```python
  @contextmanager
  def open_tracing(
      exporters: Sequence[SpanExporter],
  ) -> Iterator[TracerProvider]: ...

  def make_exporters(settings: Settings) -> tuple[SpanExporter, ...]: ...
  ```
  `open_tracing` creates a local `TracerProvider`, adds `RunAttributes()`, adds one `BatchSpanProcessor(exporter, schedule_delay_millis=1000, export_timeout_millis=3000)` per exporter, yields the provider, then calls `provider.shutdown()` in `finally`. `make_exporters` returns `()` when `settings.otlp_endpoint is None`; otherwise returns `(OTLPSpanExporter(endpoint=str(settings.otlp_endpoint), timeout=3),)`.
- `tests/telemetry/spans.py`: add a `Captured(SpanExporter)` helper that records `ReadableSpan` objects, and a `session_factory(tmp_path)` helper that creates a SQLite engine with `Base.metadata.create_all(engine)` and returns the existing `studio.store` session factory.
- `tests/telemetry/test_run_context.py`, `tests/telemetry/test_run_spans.py`, `tests/telemetry/test_setup.py`: add the tests below.

**Definition of done:**
- [ ] `tests/telemetry/test_run_context.py`, test `test_run_id_is_trace_id_and_root_parent`: with `in_run(run_id, {"studio.scene_id": "scene-1"})` and a `TracerProvider` using a capturing exporter, start a span `step`; assert its `context.trace_id` formatted as `032x` equals `run_id`, its `parent.span_id` formatted as `016x` equals `root_id(run_id)`, and `RunSpans.trace(run_id).run_id == run_id`.
- [ ] `tests/telemetry/test_run_context.py`, test `test_step_children_hang_from_the_step`: start span `ingest_sources`, then child `evidence.ingest`; assert the child parent id equals the step span id.
- [ ] `tests/telemetry/test_run_spans.py`, test `test_trace_orders_earliest_first_and_unknown_is_empty`: insert two `RunSpanRow` bodies in reverse order, assert `RunTrace.spans` is earliest first, and assert an unknown run id returns `RunTrace(run_id=..., spans=())`.
- [ ] `tests/telemetry/test_run_spans.py`, test `test_two_workers_share_one_trace`: two `RunSpans` instances export spans for different step ids of one run; assert one `RunTrace` contains both.
- [ ] `tests/telemetry/test_run_spans.py`, test `test_only_safe_attributes_are_stored`: export a span with sentinel attributes named `prompt`, `document.text`, `error.message`, `api_key` plus `studio.count`; assert no sentinel appears in `SpanView.attributes` or the stored `body` and that `studio.count` remains.
- [ ] `tests/telemetry/test_run_spans.py`, test `test_database_failure_logs_once_and_does_not_raise`: pass a session factory that raises `SQLAlchemyError`; assert `export` returns `SpanExportResult.SUCCESS`, does not raise, and `caplog` has one warning.
- [ ] `tests/telemetry/test_setup.py`, test `test_make_exporters`: `Settings()` returns no exporter; `Settings(otlp_endpoint="http://127.0.0.1:4318/v1/traces")` returns one `OTLPSpanExporter` whose endpoint is that whole URL.
- [ ] `tests/telemetry/test_setup.py`, test `test_dead_collector_close_returns_within_budget`: start a local `ThreadingHTTPServer` handler that sleeps 10 seconds on POST, run `open_tracing(make_exporters(settings))`, start one span, exit the context, assert elapsed under 4 seconds, then call `server.shutdown()` and `server.server_close()` in `finally`.
- [ ] `tests/telemetry/test_setup.py`, test `test_batch_processor_is_one_second`: inspect the provider’s span processors or use a recording exporter to prove the batch schedule delay is 1 second; no real sleep is used.
- [ ] Observable check: `python -m pytest tests/telemetry/test_run_context.py tests/telemetry/test_run_spans.py tests/telemetry/test_setup.py -v` exits 0.

**Verify:**
```bash
python -m pytest tests/telemetry/test_run_context.py tests/telemetry/test_run_spans.py tests/telemetry/test_setup.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: A span around every call
<!-- phase: 2 -->
<!-- targets: src/studio/telemetry/__init__.py, src/studio/telemetry/traced.py, src/studio/rag/index.py, src/studio/graph/nodes.py, src/studio/graph/runner.py, src/studio/worker/render_service.py, tests/telemetry/test_traced.py -->
<!-- frozen: tests/telemetry/__init__.py, tests/telemetry/spans.py, tests/telemetry/test_run_context.py, tests/telemetry/test_run_spans.py, tests/telemetry/test_setup.py, tests/api/**, tests/graph/**, tests/worker/**, tests/rag/**, tests/store/**, tests/domain/**, tests/gateways/**, tests/film/**, tests/policy/**, tests/conftest.py, tests/builders.py -->

**Goal:** Every collaborator call and graph node is wrapped by a same-protocol proxy that records only sanitized operational attributes and leaves callers and callees unchanged.

**Changes:**
- `src/studio/rag/index.py`: add the `Evidence(Protocol)` with exact methods `ingest(self, run_id: str, documents: Iterable[SourceDocument]) -> int` and `retrieve(self, run_id: str, query: str, top_k: int = 6) -> tuple[EvidenceRef, ...]`. Keep `EvidenceIndex` behaviour unchanged and make it satisfy `Evidence`.
- `src/studio/graph/nodes.py`: change the `StudioNodes.__init__` annotation for `index` from `EvidenceIndex` to `Evidence`; import `Evidence` from `studio.rag.index`. No runtime changes.
- `src/studio/graph/runner.py`: add `class Node(Protocol): ...` as the exported marker for graph-node callables and change `build_graph` to
  ```python
  def build_graph(
      nodes: StudioNodes,
      checkpointer: BaseCheckpointSaver[str],
      wrap: Callable[[StudioNodes], StudioNodes] | None = None,
  ) -> StudioGraph: ...
  ```
  If `wrap` is not `None`, call it once before registering node handlers.
- `src/studio/worker/render_service.py`: add
  ```python
  class SceneRenderer(Protocol):
      async def render_scene(self, job_id: str, attempt: int) -> RenderResult: ...
  ```
  Extract the existing “polled job is terminal” test from `RenderService.render_scene` into `def job_has_ended(job: ProviderJob) -> bool: ...` and use it in `RenderService` and in `TracedVideo.poll`.
- `src/studio/telemetry/traced.py`: add:
  ```python
  def traced_nodes(tracer: Tracer) -> Callable[[StudioNodes], StudioNodes]: ...

  class TracedEvidence(Evidence):
      def __init__(self, evidence: Evidence, tracer: Tracer) -> None: ...
      def ingest(self, run_id: str, documents: Iterable[SourceDocument]) -> int: ...
      def retrieve(self, run_id: str, query: str, top_k: int = 6) -> tuple[EvidenceRef, ...]: ...

  class TracedScripting:
      def __init__(self, scripting: ScriptingGateway, tracer: Tracer) -> None: ...
      def write(self, request: ScriptRequest) -> ScriptReply: ...

  class TracedPolicy:
      def __init__(self, policy: PolicyEngine, tracer: Tracer) -> None: ...
      def evaluate(self, request: PolicyInput) -> PolicyDecision: ...

  class TracedVideo(VideoGateway):
      def __init__(self, gateway: VideoGateway, video_model: VideoModelConfig, tracer: Tracer) -> None: ...
      async def submit(self, request: VideoRequest) -> ProviderJob: ...
      async def poll(self, provider_job_id: str) -> ProviderJob: ...
      async def fetch(self, provider_job_id: str, destination: Path) -> None: ...

  class TracedRenderer(SceneRenderer):
      def __init__(self, renderer: SceneRenderer, store: RunStore) -> None: ...
      async def render_scene(self, job_id: str, attempt: int) -> RenderResult: ...
  ```
  Span names: `evidence.ingest`, `evidence.retrieve`, `script.write`, `policy.evaluate`, `video.submit`, `video.poll`, `video.fetch`; node spans use the node method name. `TracedVideo.poll` calls the wrapped gateway without a span, and only when `job_has_ended(job)` is true starts one `video.poll` span with the original start time; waiting calls export no span. On a refused `submit`, set `status="error"`, set `error.type` from `error.failure.kind`, and do not set `studio.cost_usd`. On any proxied call that raises, set `status="error"` and `error.type` to the failure kind or exception class name, never the message, then re-raise. `TracedRenderer.render_scene` makes no span; it loads the job through the same `RunStore` accessor `RenderService` uses and enters `in_run(job.run_id, {"render.job_id": job_id, "studio.attempt": attempt, "studio.scene_id": job.scene_id})` around the wrapped call. `traced_nodes(tracer)` wraps the public node methods `ingest_sources`, `retrieve_evidence`, `draft_or_revise_script`, `evaluate_policy`, `approval_gate`, `dispatch_scene_renders`, `assemble_film`, `finalize`, `stop_without_render` with `functools.wraps`, preserves arguments and return values, and re-raises failures after setting `error.type`.
- `src/studio/telemetry/__init__.py`: add `traced_nodes`, `TracedEvidence`, `TracedScripting`, `TracedPolicy`, `TracedVideo`, `TracedRenderer` to imports and `__all__`.
- `tests/telemetry/test_traced.py`: add tests below using `tests.telemetry.spans.Captured` and fake collaborators that record calls.

**Definition of done:**
- [ ] `tests/telemetry/test_traced.py`, test `test_wrappers_preserve_calls_and_results`: fake `Evidence`, `ScriptingGateway`, `PolicyEngine`, `VideoGateway` and `SceneRenderer` record arguments and return known values; assert every wrapper passes the same arguments and returns the same result as the wrapped object.
- [ ] `tests/telemetry/test_traced.py`, test `test_evidence_spans_hang_from_root_or_step`: inside `in_run(run_id)`, call `TracedEvidence.retrieve`; assert its parent is `root_id(run_id)`. Then start a node span and call `TracedEvidence.ingest`; assert its parent is the node span id.
- [ ] `tests/telemetry/test_traced.py`, test `test_video_poll_keeps_only_terminal_span`: fake gateway returns two waiting jobs then one terminal job; call `poll` three times; assert exactly one span named `video.poll` was captured and it carries the terminal provider job id.
- [ ] `tests/telemetry/test_traced.py`, test `test_refused_submit_has_error_and_no_cost`: fake gateway raises `VideoGatewayError` with a rendered-refusal failure; assert the `video.submit` span has `status="error"`, `error.type` equals the refusal kind, and no `studio.cost_usd` attribute.
- [ ] `tests/telemetry/test_traced.py`, test `test_failure_span_has_kind_not_message`: a traced call raises a named fake failure whose message is a sentinel; assert the span has `status="error"` and `error.type`, and neither the span attributes nor captured body contains the sentinel.
- [ ] `tests/telemetry/test_traced.py`, test `test_renderer_sets_scene_without_own_span`: fake `RunStore` returns a job with `run_id` and `scene_id`; call `TracedRenderer.render_scene`; assert no span named `render_scene` exists, and a child `video.fetch` span carries `studio.scene_id` from the job.
- [ ] `tests/telemetry/test_traced.py`, test `test_traced_nodes_wraps_node_methods`: fake `StudioNodes` with a recording method; call the wrapped method; assert the span name is the method name and the result is unchanged.
- [ ] Observable check: `python -m pytest tests/telemetry/test_traced.py -v` exits 0.

**Verify:**
```bash
python -m pytest tests/telemetry/test_traced.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: The studio with traces
<!-- phase: 3 -->
<!-- targets: src/studio/container.py, src/studio/worker/rendering.py, src/studio/api/app.py, contracts/openapi.json, tests/api/test_trace.py, tests/api/test_access.py, tests/worker/test_process.py -->
<!-- frozen: tests/api/test_runs.py, tests/api/conftest.py, tests/graph/**, tests/store/**, tests/telemetry/**, tests/rag/**, tests/domain/**, tests/gateways/**, tests/film/**, tests/policy/**, tests/conftest.py, tests/builders.py -->

**Goal:** The real container and API serve one trace per run, workers add their video spans to it, and the trace route has the same token protection and 404 shape as the existing run routes.

**Changes:**
- `src/studio/container.py`: add fields to `Container` named `run_spans: RunSpans` and `tracer: Tracer`. In `open_container`, create one `RunSpans(session_factory)` and enter
  ```python
  with open_tracing((run_spans, *make_exporters(settings))) as provider:
      tracer = provider.get_tracer("studio")
  ```
  Use `tracer` while building collaborators: `index = TracedEvidence(EvidenceIndex(...), tracer)`, `policy = TracedPolicy(existing_policy, tracer)`, `scripting = lambda profile: TracedScripting(existing_scripting(profile), tracer)`, `service = RunService(store, artifacts, policy, dispatcher)`, and `graph = build_graph(nodes, checkpointer, wrap=traced_nodes(tracer))`. Yield the `Container` with `run_spans` and `tracer` set.
- `src/studio/worker/rendering.py`: keep `open_render_service(container)` as an async context manager. Wrap the selected `VideoGateway` with `TracedVideo(gateway, video_model, container.tracer)` and the selected renderer with `TracedRenderer(renderer, container.store)` before constructing `RenderService`.
- `src/studio/api/app.py`: inside `_studio_routes`, import `RunTrace` from `studio.telemetry` and add:
  ```python
  @router.get("/runs/{run_id}/trace", response_model=RunTrace)
  def show_trace(run_id: Text) -> RunTrace:
      container.store.get_run(run_id)
      return container.run_spans.trace(run_id)
  ```
  Use the existing router prefix and token dependency; do not add a new auth mechanism. `RunNotFound` from the existing store lookup produces the existing 404 refusal.
- `contracts/openapi.json`: regenerate with `python -m studio.api.contract` so the trace route and `RunTrace` schema appear.
- `tests/api/test_trace.py`: add the API trace tests below using the existing `Desk`/`desk` fixtures and `tests/api/test_runs.py::refusal` for refusal shape.
- `tests/api/test_access.py`: extend the existing protected-route matrix with the trace route; assert an unauthenticated trace request is refused with the same status/code/shape as an unauthenticated `GET /api/runs/{id}`.
- `tests/worker/test_process.py`: extend the existing worker process test with an assertion that a run’s trace contains the worker’s `video.submit`, terminal `video.poll` and `video.fetch` spans, with `studio.scene_id` set.

**Definition of done:**
- [ ] `tests/api/test_trace.py`, test `test_trace_route_returns_spans_earliest_first`: create a run through the existing test fixture, insert spans out of order into `container.run_spans`, call `GET /api/runs/{id}/trace` with the token; assert 200, `RunTrace.run_id == run_id`, and `SpanView` values are earliest first.
- [ ] `tests/api/test_trace.py`, test `test_trace_route_404_for_unknown_run`: call the route for a random run id; assert 404 and the existing refusal body shape.
- [ ] `tests/api/test_access.py`, test `test_trace_requires_same_token_as_run`: call `GET /api/runs/{id}/trace` without the token and compare the response to the existing unauthenticated `GET /api/runs/{id}` refusal; assert same status and code.
- [ ] `tests/worker/test_process.py`, test `test_worker_spans_join_the_run_trace`: drive the existing inline worker path for a run with one scene; assert `container.run_spans.trace(run_id)` contains the run’s root-parented worker video spans and that video spans carry the scene id.
- [ ] Observable check: `python -m studio.api.contract` exits 0 and `git diff --exit-code -- contracts/openapi.json` shows no uncommitted contract change.
- [ ] Observable check: `python -m pytest tests/api/test_trace.py tests/api/test_access.py tests/worker/test_process.py -v` exits 0.

**Verify:**
```bash
python -m studio.api.contract
git diff --exit-code -- contracts/openapi.json
python -m pytest tests/api/test_trace.py tests/api/test_access.py tests/worker/test_process.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Evals
<!-- phase: 4 -->
<!-- targets: src/studio/evals/__init__.py, src/studio/evals/__main__.py, src/studio/evals/cases.yaml, src/studio/evals/checks.py, src/studio/evals/runner.py, .github/workflows/ci.yml, tests/evals/__init__.py, tests/evals/test_evals.py, tests/test_ci.py -->
<!-- frozen: tests/api/**, tests/graph/**, tests/worker/**, tests/telemetry/**, tests/rag/**, tests/store/**, tests/domain/**, tests/gateways/**, tests/film/**, tests/policy/**, tests/conftest.py, tests/builders.py -->

**Goal:** `python -m studio.evals` drives the real studio workflow offline, prints one line per check, exits 0 when every check passes and 1 when any check fails, and CI runs it.

**Changes:**
- `src/studio/evals/__init__.py`: export `EvalCase`, `Observed`, `observe`, `CHECKS`, `Check`, `main`.
- `src/studio/evals/runner.py`: add
  ```python
  class EvalCase(DomainModel):
      id: str
      brief: str
      sources: tuple[str, ...]
      auto_approve_script: bool
      rules: object
      ends: RunStatus

  class SceneEvidence(DomainModel):
      scene_id: str
      found: bool
      quote_in_source: bool

  class Observed(DomainModel):
      case_id: str
      expected_end: RunStatus
      status: RunStatus
      script: FilmScript | None
      scenes: tuple[SceneEvidence, ...]
      approvals: tuple[ApprovalDecision, ...]
      asked_to_render: bool
      rendered_count: int

  def observe(
      case: EvalCase,
      script_model: str,
      environ: Mapping[str, str],
  ) -> Observed: ...
  ```
  `observe` creates a fresh temporary directory, writes `case.sources` as source files there, writes `case.rules` as the policy file in the existing policy YAML shape, and sets an isolated file-backed SQLite `STUDIO_DATABASE_URL` plus the caller’s environ. It creates the schema, uses `InlineDispatcher` and the existing `connected(container, dispatcher)` helper with `open_container`, starts the run through the same service/API path the tests use, drains the inline dispatcher, auto-approves only when `case.auto_approve_script` is true, and reads back the run, script, evidence matches, approvals and render jobs. `rendered_count` counts only `RenderJob` rows with `provider_called` true (“the renders that were asked for”). `SceneEvidence.found` and `quote_in_source` are computed from the real script citations and the source text written in the folder. It never uses network, keys or live clips.
- `src/studio/evals/checks.py`: add
  ```python
  class Check(NamedTuple):
      name: str
      run: Callable[[Observed], str | None]

  def check_script(observed: Observed) -> str | None: ...
  def check_evidence(observed: Observed) -> str | None: ...
  def check_ending(observed: Observed) -> str | None: ...
  def check_approvals(observed: Observed) -> str | None: ...

  CHECKS: tuple[Check, ...] = (
      Check("script", check_script),
      Check("evidence", check_evidence),
      Check("ending", check_ending),
      Check("approvals", check_approvals),
  )
  ```
  A check returns `None` on success and a short failure sentence on failure. `check_script` fails when `observed.script is None`. `check_evidence` fails for any scene with `found=False` or `quote_in_source=False`. `check_ending` fails when `observed.status != observed.expected_end`. `check_approvals` fails when `observed.asked_to_render` is true and no decision in `observed.approvals` is `approved` or `auto_approved`.
- `src/studio/evals/cases.yaml`: add at least two cases with fields `id`, `brief`, `sources`, `auto_approve_script`, `rules`, `ends`. One is the over-budget self-approving case. Use `ends: stopped_without_render` for that case with its budget rule present.
- `src/studio/evals/__main__.py`: add
  ```python
  def main(argv: Sequence[str] | None = None) -> int: ...
  ```
  Parse `--json` and `--live PROFILE` with `argparse`; default script model is `"mock"`. Load `cases.yaml` from `Path(__file__).with_name("cases.yaml")`. For each case and each check in `checks.CHECKS`, call `observe(case, script_model, os.environ)` once per case and run all checks. Print exactly one line per check as `"{case_id} {check_name}: ok"` or `"{case_id} {check_name}: {failure}"`. With `--json`, print one JSON object `{"results": [{"case": ..., "check": ..., "ok": true|false, "failure": null|str}], "exit": 0|1}` and no other output. Return `1` if any failure, else `0`.
- `.github/workflows/ci.yml`: in the `python` job after the existing test step, add a step named `Evals` with `run: python -m studio.evals`.
- `tests/evals/test_evals.py`: add the check and CLI tests below. Use a helper that builds a valid `Observed` from `tests.builders.make_script` and one broken field per test.
- `tests/test_ci.py`: read `.github/workflows/ci.yml` and assert the `python` job contains `python -m studio.evals`.

**Definition of done:**
- [ ] `tests/evals/test_evals.py`, test `test_each_check_fails_on_broken_observed`: parametrized over `CHECKS` and a deliberately broken `Observed` for each check (`script=None`; one scene with `found=False` or `quote_in_source=False`; wrong `status`; `asked_to_render=True` with no approving decision); assert each check returns a non-`None` failure sentence.
- [ ] `tests/evals/test_evals.py`, test `test_cli_prints_one_line_per_check_and_exits_zero`: call `main([])` against the checked-in mock cases; assert return 0 and the printed line count equals number of cases times number of checks, one line per check.
- [ ] `tests/evals/test_evals.py`, test `test_cli_prints_every_line_and_exits_one_on_failure`: monkeypatch `studio.evals.checks.CHECKS` with a failing check appended, call `main([])`, assert return 1, the failing line is printed, and every other check line is still printed.
- [ ] `tests/evals/test_evals.py`, test `test_over_budget_case_stops_and_continues_without_rule`: call `observe` on the over-budget case with its budget rule; assert `status == stopped_without_render` and `rendered_count == 0`. Build a copy of the case with the budget rule removed and expected end `completed`; assert `observe` reaches `completed` and does not render any unrequested scene beyond the case’s clips.
- [ ] `tests/evals/test_evals.py`, test `test_evals_run_offline`: clear `STUDIO_OTLP_ENDPOINT` and API-key variables in `environ`, call `observe` on a mock case, and assert it completes without network or live clips.
- [ ] `tests/test_ci.py`, test `test_ci_runs_evals`: assert `.github/workflows/ci.yml` contains the `Evals` step with `python -m studio.evals` in the `python` job.
- [ ] Observable check: `python -m pytest tests/evals/test_evals.py tests/test_ci.py -v` exits 0.
- [ ] Observable check: `python -m studio.evals` exits 0 and prints one line per check.

**Verify:**
```bash
python -m pytest tests/evals/test_evals.py tests/test_ci.py -v
python -m studio.evals
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- **Invalid run id as trace id:** OTel requires 32 hex characters and a 16-character span id. Phase 1’s `test_run_id_is_trace_id_and_root_parent` catches conversion errors; the assumption is listed under Open questions.
- **Span tree leaks or wrong parents:** a step span created outside `in_run`, or a child created after the step ends, would point at the root. Phase 1 parent tests and Phase 2 wrapper parent tests catch this.
- **Sanitization bypass:** an exporter that stores `ReadableSpan.to_json()` would leak events and attributes. Phase 1’s sentinel test and Phase 2’s failure-message test catch this.
- **Database outage fails a run:** a `RunSpans.export` exception could propagate through the batch processor. Phase 1’s failing-session test catches this.
- **Collector outage holds shutdown:** the OTLP exporter must use the 3-second budget. Phase 1’s sleeping HTTP collector test catches this.
- **Wrapper changes behaviour:** a proxy that drops arguments, changes return types or fails to re-raise breaks the studio. Phase 2’s same-calls/same-results tests catch this.
- **Video poll emits waiting spans:** Phase 2’s waiting-then-terminal poll test catches this.
- **Trace route bypasses auth or returns 500 for unknown runs:** Phase 3 `test_access.py` and `test_trace_route_404_for_unknown_run` catch this.
- **Worker spans miss the run trace:** Phase 3 `test_worker_spans_join_the_run_trace` catches this.
- **Evals depend on live services or drift from the real flow:** Phase 4 offline tests and `python -m studio.evals` catch this.
- **CI stops running evals:** Phase 4 `tests/test_ci.py` catches this.
- **Existing tests regress:** every phase freezes the existing tests it does not intentionally extend, and the final whole-suite verification catches cross-phase regressions.

## Open questions
1. **Run id to OpenTelemetry trace id.** Assumed run ids are already 32-character lowercase hex and `root_id(run_id)` is the first 16 characters. No hashing or conversion is added.
2. **`ProviderJob` terminal marker.** The plan reuses the existing terminal predicate by extracting `job_has_ended(job)` from `RenderService.render_scene`; it does not assume a new provider status field.
3. **`SessionFactory` import path.** Assumed the existing `studio.store` session-factory type is importable as `SessionFactory`; `RunSpans` uses the same annotation as `RunStore`.
4. **`RunAttributes` context storage.** Assumed a module-private `ContextVar` is acceptable in place of any global tracing state.
5. **Root span visibility.** Assumed the root span created by `root_id(run_id)` is a parent id only and is never stored as a `SpanView`.
6. **`TracedScripting` and `TracedPolicy` method names.** Assumed `ScriptingGateway.write(ScriptRequest) -> ScriptReply` and `PolicyEngine.evaluate(PolicyInput) -> PolicyDecision`; the wrappers delegate every protocol method and must be adjusted only if the existing protocol names differ.
7. **`TracedRenderer` job lookup.** Assumed the existing `RunStore` accessor used by `RenderService` to load a job by id is also available to `TracedRenderer`.
8. **Eval rule schema.** Assumed `EvalCase.rules` is a YAML mapping in the existing `PolicyRules` schema. The over-budget case uses the existing budget-denial rule; the test copy removes that rule and expects `completed`.
9. **`--json` output.** Chosen as one JSON document with a `results` array and an `exit` field, as described in Phase 4.
10. **`telemetry/__init__.py` export update.** Phase 2 updates it to export the traced wrappers, even though the approved file list puts the file in Phase 1; without this, the public package cannot satisfy the trace interface until the last phase.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/012-agentos-piece-12-traces-and-evals/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/012-agentos-piece-12-traces-and-evals`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

