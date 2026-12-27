<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-2.md#piece-12@fe1cb0e -->
## Summary
Adds one trace per run, keyed by the run id: spans from the run’s steps and calls are stored in `run_spans`, survive across processes, and are readable through `GET /api/runs/{id}/trace` without ever storing prompts, document text, error messages or secrets. Adds `python -m studio.evals`, an offline suite that drives the real studio workflow through mock gateways and fails on script, evidence, ending, approval and over-budget regressions.

## Behaviour
1. Given a run id, when work for that run runs inside `in_run(run_id)` and its spans are exported, then every span’s OpenTelemetry trace id equals `run_id`, and `RunTrace.run_id` read back for that id equals `run_id`.
2. Given a run’s steps and calls emit spans, when the spans are exported, then each span’s `parent_id` is either `root_id(run_id)` or the id of a step span of the same run.
3. Given spans recorded for a run in any order, when `RunSpans.trace(run_id)` is called, then `RunTrace.spans` is ordered by `started_at`, earliest first.
4. Given a run that exists but has no recorded spans, when `RunSpans.trace(run_id)` is called, then it returns `RunTrace(run_id=run_id, spans=())`.
5. Given a run id that no run was made with, when `GET /api/runs/{id}/trace` is called, then the response status is 404.
6. Given an existing run with spans, when `GET /api/runs/{id}/trace` is called with the studio’s API token, then the response is a `RunTrace` whose `spans` are `SpanView` values ordered earliest first.
7. Given a request for a run’s trace without the studio’s API token, when it is made, then it is refused exactly as an existing protected studio route is refused.
8. Given two workers each record spans for different steps of the same run, when `RunSpans.trace(run_id)` is called, then the spans from both workers appear in the one `RunTrace`.
9. Given an audit event written for a run, when its `trace_id` is used, then it equals `RunTrace.run_id` for that run’s trace.
10. Given a sequence of `video.poll` calls that return waiting jobs and then one terminal job, when their spans are recorded, then exactly one `video.poll` span exists, for the terminal answer.
11. Given a video submission that is refused, when its `video.submit` span is recorded, then the span has `status="error"`, no `studio.cost_usd`, and `error.type` equal to the refusal kind.
12. Given a traced call that ends by raising a named failure, when its span is recorded, then the span has `status="error"` and `error.type` equal to the failure kind, and no error message is stored.
13. Given a prompt, a source document, an error message and an API key that each contain a distinct sentinel, when the run’s spans are recorded and read back, then no sentinel appears in any `SpanView.attributes` or stored `body`.
14. Given the span database is unavailable, when `RunSpans.export` is called, then it writes one log line and returns without raising, and the run’s stored state and audit events are unchanged.
15. Given a collector at `STUDIO_OTLP_ENDPOINT` that never answers, when `open_tracing` closes, then it returns within the 3-second export budget for each exporter and does not wait for the collector.
16. Given `STUDIO_OTLP_ENDPOINT` is unset, when `make_exporters(settings)` is called, then it returns no OTLP exporter.
17. Given `STUDIO_OTLP_ENDPOINT` is set, when `make_exporters(settings)` is called, then it returns an OTLP HTTP exporter for that whole URL.
18. Given any traced wrapper (`TracedEvidence`, `TracedScripting`, `TracedPolicy`, `TracedVideo`) or `traced_nodes(tracer)`, when it is used in place of the wrapped collaborator, then the wrapped collaborator receives the same calls and the caller receives the same result.
19. Given `TracedRenderer(renderer, store)` wraps a renderer, when a scene is rendered, then `TracedRenderer` creates no span of its own and the `video.*` spans for that scene carry the scene identifier.
20. Given `python -m studio.evals` and every check passes, when it runs, then it prints one line per check and exits 0.
21. Given `python -m studio.evals` and a check fails, when it runs, then it prints one line for every check, including the failing one, and exits 1.
22. Given an observed run whose script is not accepted by `FilmScript`, when the script check runs, then that check fails.
23. Given an observed run whose scene cites evidence that was not found, or whose cited words do not occur in the source file, when the evidence check runs, then that check fails.
24. Given an observed run that ends at a `RunStatus` other than the case’s `ends`, when the ending check runs, then that check fails.
25. Given an observed run that asks for a render without an `approved` or `auto_approved` approval decision, when the approval check runs, then that check fails.
26. Given the over-budget case with its budget rule present, when observed, then it stops without rendering; given the same case with that rule removed, when observed, then it continues to the case’s declared end.
27. Given no network, keys or manual steps, when `python -m studio.evals` runs, then each case goes through the real container in a folder of its own and only the renders that were asked for are counted.
28. Given the existing test suite, when it runs after this change, then it passes.

## Interfaces

### `pyproject.toml`, `uv.lock`
Add pinned dependencies:
```
opentelemetry-sdk==1.46.2
opentelemetry-exporter-otlp-proto-http==1.46.2
```

### `src/studio/settings.py`
```python
class Settings(BaseSettings):
    otlp_endpoint: HttpUrl | None = None
```
Environment variable: `STUDIO_OTLP_ENDPOINT`. The value is the whole trace endpoint, including `/v1/traces`.

### `src/studio/store/tables.py`
Add table `run_spans` with:
- `run_id` — part of the primary key;
- `id` — part of the primary key;
- `started_at` — timezone-aware timestamp;
- `body` — the stored span, JSON.

No foreign key from `run_spans` to any other table.

### `migrations/versions/0003_run_spans.py`
Creates `run_spans`; downgrade drops it.

### `src/studio/telemetry/__init__.py`
Exports the public tracing names: `in_run`, `root_id`, `RunAttributes`, `RunSpans`, `RunTrace`, `SpanView`, `open_tracing`, `make_exporters`, `traced_nodes`, `TracedEvidence`, `TracedScripting`, `TracedPolicy`, `TracedVideo`, `TracedRenderer`.

### `src/studio/telemetry/run_context.py`
```python
def root_id(run_id: str) -> str: ...

@contextmanager
def in_run(
    run_id: str,
    attributes: Mapping[str, object] | None = None,
) -> Iterator[None]: ...

class RunAttributes(SpanProcessor): ...
```
`RunAttributes` applies the attributes set by `in_run` to newly started spans.

### `src/studio/telemetry/run_spans.py`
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
`SessionFactory` is the session factory already produced by `studio.store`; its exact annotation is listed under Open questions.

### `src/studio/telemetry/setup.py`
```python
@contextmanager
def open_tracing(
    exporters: Sequence[SpanExporter],
) -> Iterator[TracerProvider]: ...

def make_exporters(settings: Settings) -> tuple[SpanExporter, ...]: ...
```
`open_tracing` gives each exporter its own `BatchSpanProcessor` with a 1-second schedule delay and a 3-second export budget covering all its tries.

### `src/studio/telemetry/traced.py`
```python
def traced_nodes(tracer: Tracer) -> Callable[[StudioNodes], StudioNodes]: ...

class TracedEvidence(Evidence): ...
class TracedScripting: ...
class TracedPolicy: ...

class TracedVideo(VideoGateway):
    def __init__(
        self,
        gateway: VideoGateway,
        video_model: VideoModelConfig,
        tracer: Tracer,
    ) -> None: ...
    async def submit(self, request: VideoRequest) -> ProviderJob: ...
    async def poll(self, provider_job_id: str) -> ProviderJob: ...
    async def fetch(self, provider_job_id: str, destination: Path) -> None: ...

class TracedRenderer(SceneRenderer):
    def __init__(self, renderer: SceneRenderer, store: RunStore) -> None: ...
```
`TracedEvidence`, `TracedScripting` and `TracedPolicy` implement the protocols they wrap. Their constructors are not given in the approved design; see Open questions.

### `src/studio/rag/index.py`
```python
class Evidence(Protocol):
    def ingest(self, run_id: str, documents: Iterable[SourceDocument]) -> int: ...
    def retrieve(
        self,
        run_id: str,
        query: str,
        top_k: int = 6,
    ) -> tuple[EvidenceRef, ...]: ...
```
`EvidenceIndex` implements `Evidence`.

### `src/studio/graph/runner.py`
```python
class Node(Protocol): ...

def build_graph(
    nodes: StudioNodes,
    checkpointer: BaseCheckpointSaver[str],
    wrap: Callable[[StudioNodes], StudioNodes] | None = None,
) -> StudioGraph: ...
```

### `src/studio/worker/render_service.py`
```python
class SceneRenderer(Protocol): ...
```
`TracedRenderer` and the render service’s renderer implement `SceneRenderer`.

### `src/studio/api/app.py`
Add inside `_studio_routes`:
```python
def show_trace(run_id: Text) -> RunTrace: ...
```
Route: `GET /api/runs/{id}/trace`. It returns `RunTrace` and uses the existing API-token protection and refusal shape.

### `src/studio/container.py`
`Container` exposes the `RunSpans` reader and the `Tracer` used by the trace route, `open_render_service` and the traced wrappers. Exact field names are listed under Open questions.

### `src/studio/worker/rendering.py`
`open_render_service(container)` keeps its signature; it wraps the selected `VideoGateway` in `TracedVideo` and the renderer in `TracedRenderer`.

### `src/studio/evals/runner.py`
```python
class EvalCase(DomainModel):
    id: str
    brief: str
    sources: tuple[str, ...]
    auto_approve_script: bool
    rules: object
    ends: RunStatus

class Observed(DomainModel): ...

def observe(
    case: EvalCase,
    script_model: str,
    environ: Mapping[str, str],
) -> Observed: ...
```
`rules` and `Observed` shapes are not given; see Open questions.

### `src/studio/evals/checks.py`
```python
CHECKS: ...
```
The named checks cover: script is accepted by `FilmScript`; every scene cites evidence that was found and whose words are in the source file; the run ends where the case says; nothing is rendered without an `approved` or `auto_approved` decision.

### `src/studio/evals/__main__.py`
```python
def main(argv: Sequence[str] | None = None) -> int: ...
```
CLI: `python -m studio.evals [--json] [--live PROFILE]`. Exit 0 when every check passes; exit 1 on any failure.

### `src/studio/evals/cases.yaml`
Cases have the fields `id`, `brief`, `sources`, `auto_approve_script`, `rules`, `ends`. At least one case is over its budget and approves itself.

### `contracts/openapi.json`
Regenerated by `python -m studio.api.contract` to include the trace route and `RunTrace`.

## Out of scope
- Changing how scripts are written, policy is evaluated, evidence is retrieved, or clips are rendered.
- A browser trace viewer, dashboards, alerting, or access control beyond the studio’s existing API token.
- Live model calls for clips, or any live eval, in CI.
- Storing prompts, document text, error messages or secrets in traces.
- Deploying or operating an OTLP collector.
- Changing existing collaborator behaviour; tracing only wraps collaborators with the same protocols.
- Adding API routes other than `GET /api/runs/{id}/trace`.

## Open questions
1. **Run id to OpenTelemetry trace id.** The design says the run id is the trace id, but does not say run ids are 32-character lowercase hex. Assumed: run ids already are valid OpenTelemetry trace ids; no hashing or conversion is added.
2. **`RunSpans` session factory type.** `sessions` is the session factory from `studio.store`, but its exact annotation is not shown. Assumed: it has the same type already passed to `RunStore`.
3. **`RunAttributes` constructor.** The design names it as a `SpanProcessor` but gives no constructor arguments. Assumed: it is constructed with no arguments and reads the attributes set by `in_run`.
4. **Root span storage.** `root_id(run_id)` is “a span that nobody ends”. The design does not say whether that root appears in `RunTrace.spans`. Assumed: the root is a parent id only and is not stored as a `SpanView`; call spans point at it as `parent_id`.
5. **Exact attribute keys.** The design fixes `gen_ai.request.model`, `gen_ai.usage.*`, `studio.cost_usd`, `studio.outcome` and `error.type`, but not the keys for ids, counts, scores, attempt, idempotency key, failure kind or scene id. Assumed: those remaining keys are named in the plan stage and stay within the approved categories.
6. **Constructors and methods for wrapped collaborators.** The design gives `TracedVideo(gateway, video_model, tracer)` and `TracedRenderer(renderer, store)` but not the constructors of `TracedEvidence`, `TracedScripting` or `TracedPolicy`, nor the methods of `SceneRenderer`, `Node` or `build_graph`’s `wrap`. Assumed: each wrapper takes the wrapped collaborator plus a `Tracer` and implements the same protocol; `wrap` is optional.
7. **Container access to tracing.** The design does not name the `Container` fields or the nesting of `open_tracing` inside `open_container`. Assumed: `Container` exposes the `RunSpans` reader and the `Tracer`, and `open_container` enters `open_tracing`.
8. **Unknown run in `RunSpans.trace`.** The design says the API returns 404 for a run nobody made, but not whether `RunSpans.trace` raises or returns empty. Assumed: the route checks run existence through the existing `RunStore` and raises the existing not-found refusal; `RunSpans.trace` returns an empty `RunTrace` for a known run with no spans.
9. **`--json` and `--live` details.** The shape of the `--json` output and the exact profile semantics of `--live PROFILE` are not given. Assumed: `--json` emits one JSON document with one entry per check; `--live PROFILE` selects a scripting profile from the existing model catalog and never asks for clips, and is never run in CI.
10. **Eval model fields and check shape.** `EvalCase.rules`, `Observed`, `CHECKS`, and the `cases.yaml` contents beyond the over-budget self-approving case are not shown. Assumed: `Observed` exposes the run, script, evidence/source text and requested renders; `CHECKS` is an ordered sequence of named callables over `Observed`.
