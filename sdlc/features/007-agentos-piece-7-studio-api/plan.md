<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-1.md#piece-7@24ec6da -->
## Approach
Add the Studio API as the smallest outer layer over the already approved pieces: first make settings, catalog video choices, source-type checks and the inline dispatcher available; then have one container wire the existing store, service, graph runner and dispatcher; then put plain synchronous FastAPI handlers, refusals, access control and upload/body limits over that container; finally write the OpenAPI contract and a command that serves the app with the inline queue and drains it on `SIGTERM`. Nothing in a request handler advances a run, calls a model, renders, or invents a second queue.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| Settings, catalog, source-type checking, the inline dispatcher and the container are in place: the catalog exposes video profiles and unified model choices, uploads can be refused before being kept, and queued work runs outside the request that asked for it. | 1–15 | 1, 2 |
| `open_container(settings, environ)` builds every part once, provides a named database readiness check, connects the inline dispatcher to `WorkflowRunner.advance`, creates tables on SQLite, and closes everything on exit. | 11–15 | 2 |
| The approved API routes serve health, readiness, models, run creation, run pages, run detail, scripts, review and audit with the specified status codes and typed views; validation and refusal codes match the design, with no cause leaked. | 16–52 | 3 |
| When `STUDIO_API_TOKEN` is set, every `/api` route requires a constant-time bearer token; the trusted `X-Studio-Actor` is recorded in the audit trail; upload count, size, duplicate-name and body limits are enforced; each listed refusal is tested. | 24, 25, 28–34, 52–58 | 3 |
| `python -m studio.api.contract` writes `contracts/openapi.json` and a test fails when it is stale; `python -m studio.api` runs the API with the inline queue and, on `SIGTERM` after a request, finishes queued work and exits with 0. | 59–61 | 4 |
| The existing tests still pass. | 62 | 1–4, final gate |

## Phase 1: Settings, catalog, source check and inline queue
<!-- phase: 1 -->
<!-- targets: src/studio/settings.py, src/studio/gateways/catalog.py, src/studio/gateways/catalog.yaml, src/studio/rag/loader.py, src/studio/worker/__init__.py, src/studio/worker/inline.py, tests/gateways/test_catalog.py, tests/worker/__init__.py, tests/worker/test_inline.py -->
<!-- frozen: tests/graph/**, tests/store/**, tests/rag/**, tests/domain/**, tests/policy/**, tests/artifacts/**, tests/gateways/provider.py, tests/test_ci.py, tests/test_skeleton.py -->

**Goal:** A reviewer can load settings, ask the default catalog for unified choices and a mock video profile, refuse an unsupported source name, and drain queued run ids in-process without any request being involved.

**Changes:**
- `src/studio/settings.py`: add `api_token: SecretStr | None = None`, `api_host: str = "127.0.0.1"`, `api_port: int = 8000`, `model_catalog: Path = DEFAULT_CATALOG`, `policy_file: Path = DEFAULT_RULES`; import `SecretStr` from `pydantic`, `Path` from `pathlib`, `DEFAULT_CATALOG` from `studio.gateways.catalog`, and `DEFAULT_RULES` from `studio.policy.rules`. Keep existing fields and environment prefix unchanged.
- `src/studio/gateways/catalog.py`: add `from decimal import Decimal`, `from typing import Literal, TypeAlias`; add `class MockVideo(DomainModel)` with fields `kind: Literal["mock"] = "mock"`, `id: str`, `label: str`, `model: str`, `resolution: str`, `cost_per_second_usd: Decimal` and `def config(self) -> VideoModelConfig` returning `VideoModelConfig(model=self.model, resolution=self.resolution, cost_per_second_usd=self.cost_per_second_usd)`; add `VideoProfile: TypeAlias = MockVideo`; add `class ModelChoices(DomainModel)` with `scripting: tuple[ModelChoice, ...]` and `video: tuple[ModelChoice, ...]`; add `video: tuple[VideoProfile, ...] = ()` to `ModelCatalog`; add `def video_profile(self, profile_id: str) -> VideoProfile` using the existing `_find`; replace `scripting_choices` with `def choices(self) -> ModelChoices` returning scripting choices plus `tuple(ModelChoice(id=profile.id, label=profile.label) for profile in self.video)`. Update the one existing test that calls `scripting_choices`.
- `src/studio/gateways/catalog.yaml`: add a top-level `video:` list with one mapping: `kind: mock`, `id: mock`, `label: Mock video`, `model: mock`, `resolution: 1280x720`, `cost_per_second_usd: 0.05`.
- `src/studio/rag/loader.py`: add `def check_type(name: str) -> None`; extract the existing accepted-suffix logic from `load_source` into a private helper used by both, so `check_type` raises the existing `UnsupportedSource` for a name `load_source` would reject, and returns `None` for an accepted name.
- `src/studio/worker/__init__.py`: export `InlineDispatcher` from `studio.worker.inline`.
- `src/studio/worker/inline.py`: add `class InlineDispatcher` with `def __init__(self) -> None`, `def connect(self, advance: Callable[[str], None]) -> None`, `def advance_run(self, run_id: str) -> None`, `def drain(self) -> None`, `def close(self) -> None`, and `@contextmanager def working(self) -> Iterator[None]`. It holds `deque[str]`, a lock, an optional advance callable, and a closed flag. `advance_run` appends unless closed. `drain` pops each id under the lock and calls `advance`; an advance exception propagates and later ids remain queued. `working` starts a `threading.Thread` that calls a private drain loop, joins at context exit, then drains the remaining queue; the drain loop catches failures at this worker outermost edge, logs with `LOGGER.exception("inline advance failed")`, and continues. `close` marks closed and clears the queue.

**Definition of done:**
- [ ] `tests/gateways/test_catalog.py`, `test_settings_api_fields`: proves spec 1–2. With `monkeypatch.delenv("STUDIO_API_TOKEN", raising=False)`, `Settings().api_token is None`; with `monkeypatch.setenv("STUDIO_API_TOKEN", "secret")`, `Settings().api_token` is a `SecretStr` whose `.get_secret_value() == "secret"`. Assert `api_host == "127.0.0.1"`, `api_port == 8000`, and the two path fields are present. No teardown beyond `monkeypatch`.
- [ ] `tests/gateways/test_catalog.py`, `test_choices_expose_only_id_and_label`: proves spec 3. `choices = load_catalog().choices()`; assert `choices.scripting` and `choices.video` are tuples of `ModelChoice`, and each dumped entry has exactly keys `{"id", "label"}`.
- [ ] `tests/gateways/test_catalog.py`, `test_mock_video_profile_and_config`: proves spec 4. Assert `isinstance(load_catalog().video_profile("mock"), MockVideo)`, `config.resolution == "1280x720"`, and `config.cost_per_second_usd == Decimal("0.05")`.
- [ ] `tests/gateways/test_catalog.py`, `test_unknown_video_profile_raises_lookup_error`: proves spec 5. `pytest.raises(UnknownProfile)` around `video_profile("missing")`.
- [ ] `tests/gateways/test_catalog.py`, `test_check_type_refuses_unsupported_source`: proves spec 6. `pytest.raises(UnsupportedSource)` around `check_type("notes.exe")`; `check_type("notes.txt")` returns `None`. No file or artifact is created.
- [ ] `tests/worker/test_inline.py`, `test_drain_advances_each_id_once`: proves spec 7. Queue `["a", "b"]`; `drain()`; assert calls `["a", "b"]` and `drain()` again adds nothing.
- [ ] `tests/worker/test_inline.py`, `test_drain_raises_advance_failure`: proves spec 8. Advance appends then raises `RuntimeError("boom")`; `pytest.raises(RuntimeError)` around `drain()`; assert the first id was removed and the next id remains queued.
- [ ] `tests/worker/test_inline.py`, `test_working_runs_in_thread_and_empties_queue`: proves spec 9. Record `threading.get_ident()` inside advance; queue one id; `with dispatcher.working(): pass`; assert the recorded ident differs from the test thread and the queue is empty. The context manager joins the thread in its `finally`.
- [ ] `tests/worker/test_inline.py`, `test_working_logs_failure_and_drains_rest`: proves spec 10. Advance raises for `"bad"` and appends `"good"`; `with caplog.at_level(logging.ERROR): with dispatcher.working(): pass`; assert `"good"` was advanced, the queue is empty, and `"inline advance failed"` is in `caplog.text`. The context manager joins in teardown.
- [ ] Observable: `python -m pytest tests/gateways/test_catalog.py tests/worker/test_inline.py -v` exits 0.

**Verify:**
```bash
python -m pytest tests/gateways/test_catalog.py tests/worker/test_inline.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: The container
<!-- phase: 2 -->
<!-- targets: src/studio/container.py, tests/test_container.py -->
<!-- frozen: src/studio/settings.py, src/studio/gateways/**, src/studio/worker/**, src/studio/rag/**, src/studio/graph/**, src/studio/store/**, src/studio/policy/**, src/studio/artifacts/**, tests/gateways/**, tests/graph/**, tests/store/**, tests/rag/**, tests/worker/** -->

**Goal:** A reviewer can open one SQLite container, see the named database check pass, use the dispatcher to advance a run through the existing `WorkflowRunner`, and exit with the queue stopped and resources closed.

**Changes:**
- `src/studio/container.py`: add `@dataclass(frozen=True) class Container` with fields `settings: Settings`, `catalog: ModelCatalog`, `store: RunStore`, `service: RunService`, `dispatcher: InlineDispatcher`, `checks: Mapping[str, Callable[[], None]]`. Add `class DatabaseUnavailable(RuntimeError)`. Add `def database_check(engine: Engine) -> Callable[[], None]` returning a zero-argument closure that runs `connection.execute(text("SELECT 1"))` on `engine.connect()`; catch `SQLAlchemyError` and raise `DatabaseUnavailable("the database doesn't answer") from error`. Add `@contextmanager def open_container(settings: Settings, environ: Mapping[str, str]) -> Iterator[Container]`: build `engine = make_engine(settings.database_url)`, call `Base.metadata.create_all(engine)` when `settings.database_url.startswith("sqlite")`, build `session_factory = make_session_factory(engine)`, `store = RunStore(session_factory)`, `artifacts = InMemoryArtifactStore()`, `catalog = load_catalog(settings.model_catalog)`, `embedding_profile = catalog.embedding_profile(settings.embedding_profile)`, `vector_store = make_vector_store(engine, embedding_profile)`, `embedding = make_embedding(embedding_profile, environ)`, `index = EvidenceIndex(vector_store, embedding)`, `scripting = make_scripting_gateway(catalog.scripting_profile("mock"), environ)`, `policy = YamlPolicyEngine(load_rules(settings.policy_file))`, `dispatcher = InlineDispatcher()`, `nodes = StudioNodes(store, artifacts, index, scripting, policy, dispatcher)`, `with open_checkpointer(settings) as checkpointer:`, `graph = build_graph(nodes, checkpointer)`, `lock = make_run_lock(engine)`, `runner = WorkflowRunner(store, lock, graph)`, `dispatcher.connect(runner.advance)`, `service = RunService(store, artifacts, dispatcher)`, `checks = {"database": database_check(engine)}`, yield `Container(...)`. In `finally`, call `dispatcher.close()`, dispose the engine, and let the checkpointer context close. Use the existing approved constructors only; do not add a second queue or connection pool.

**Definition of done:**
- [ ] `tests/test_container.py`, `test_open_container_builds_parts_and_sqlite_tables`: proves spec 11. Use `tmp_path` and `Settings(database_url=f"sqlite:///{tmp_path / 'studio.db'}")`; `with open_container(settings, {}) as container:` assert fields are the expected types, `container.checks["database"]` is callable, and `container.store.list_runs(20, None) == ()` (proves SQLite tables exist).
- [ ] `tests/test_container.py`, `test_database_check_passes`: proves spec 12. `container.checks["database"]()` returns without raising.
- [ ] `tests/test_container.py`, `test_database_check_raises_when_engine_cannot_connect`: proves spec 13. Define a tiny `BrokenEngine` whose `connect()` raises `sqlalchemy.exc.OperationalError("down", {}, None)`; `pytest.raises(DatabaseUnavailable)` around `database_check(cast(Engine, BrokenEngine()))()`.
- [ ] `tests/test_container.py`, `test_dispatcher_advances_run_through_workflow_runner`: proves spec 14. `run = container.service.start(NewRun("brief", "mock", "mock", False), (), "operator")`; `container.dispatcher.advance_run(run.id)`; `container.dispatcher.drain()`; assert `container.store.get_script(run.id, 1) is not None`.
- [ ] `tests/test_container.py`, `test_container_exit_closes_and_drops_queued_work`: proves spec 15. Open a container, start a run, queue its id, exit without draining; call `container.dispatcher.drain()` after exit; reopen a container over the same SQLite file and assert `reopened.store.get_script(run.id, 1) is None`.
- [ ] Observable: `python -m pytest tests/test_container.py -v` exits 0.

**Verify:**
```bash
python -m pytest tests/test_container.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Routes, refusals, access and uploads
<!-- phase: 3 -->
<!-- targets: pyproject.toml, uv.lock, src/studio/api/__init__.py, src/studio/api/access.py, src/studio/api/app.py, src/studio/api/errors.py, src/studio/api/uploads.py, src/studio/api/views.py, tests/api/__init__.py, tests/api/conftest.py, tests/api/test_access.py, tests/api/test_runs.py, tests/api/test_uploads.py -->
<!-- frozen: src/studio/container.py, src/studio/settings.py, src/studio/gateways/**, src/studio/worker/**, src/studio/rag/**, src/studio/graph/**, src/studio/store/**, src/studio/policy/**, src/studio/artifacts/**, src/studio/domain/**, tests/gateways/**, tests/graph/**, tests/store/**, tests/rag/**, tests/worker/**, tests/test_container.py, tests/test_ci.py, tests/test_skeleton.py -->

**Goal:** A reviewer can call every approved route through FastAPI’s `TestClient`, see typed success views and structured refusals, and prove token access, trusted actor recording and upload/body limits without any handler advancing a run.

**Changes:**
- `pyproject.toml`: add exactly `fastapi==0.168.5`, `python-multipart==0.0.37`, `uvicorn==0.58.0`; run the repository’s lock update and commit `uv.lock`.
- `src/studio/api/__init__.py`: package marker; export `create_app` from `studio.api.app` and the three views from `studio.api.views`.
- `src/studio/api/views.py`: add `class RunPage(DomainModel): runs: tuple[FilmRun, ...]`; `class RunView(DomainModel): run: FilmRun; script: FilmScript | None; policy: PolicyDecision | None; approval: ApprovalGrant | None; jobs: tuple[RenderJob, ...]`; `class AuditTrail(DomainModel): events: tuple[AuditEvent, ...]`. Import only from `studio.domain`.
- `src/studio/api/errors.py`: add `class ApiError(BaseModel): code: str; message: str; field: str | None = None`; add `class Refusal(Exception)` with `__init__(self, status: int, code: str, message: str, field: str | None = None)`, storing `self.status` and `self.error = ApiError(code=code, message=message, field=field)`. Add a helper `def refusal_for(error: Exception) -> Refusal | None` mapping `RunNotFound -> 404 run_not_found`, `RecordNotFound -> 404 not_found`, `AlreadyRecorded -> 409 review_conflict`, `StaleReview -> 409 stale_script`, `EditRefused -> 422 edit_refused`, `UnsupportedSource -> 415 unsupported_file`, `UnknownProfile -> 422 unknown_model`, otherwise `None`. Messages are short, neutral strings; no `str(error)` is returned.
- `src/studio/api/access.py`: add `class AccessMiddleware` ASGI middleware with `__init__(self, app: ASGIApp, token: str | None)`. If `token is None` or `scope["type"] != "http"` or `not scope["path"].startswith("/api")`, pass through. Otherwise read `Authorization`, require exactly `Bearer ` plus a value, and compare with `secrets.compare_digest(presented.encode(), token.encode())`; on failure send `401` with `ApiError(code="unauthorized", message="unauthorized", field=None).model_dump()` as JSON. Add `def actor_name(request: Request) -> str`: read `X-Studio-Actor`, default `"operator"` when absent, percent-decode with `urllib.parse.unquote`, require 1–100 decoded characters, else raise `Refusal(422, "invalid_request", "invalid actor", "X-Studio-Actor")`.
- `src/studio/api/uploads.py`: add constants `MAX_FILES = 20`, `MAX_FILE_BYTES = 10 * 1024 * 1024`, `MAX_MULTIPART_BYTES = 50 * 1024 * 1024`, `MAX_BODY_BYTES = 1 * 1024 * 1024`. Add `def read_uploads(files: Sequence[UploadFile], max_files: int = MAX_FILES, max_file_bytes: int = MAX_FILE_BYTES) -> tuple[SourceFile, ...]`: count check -> `Refusal(413, "too_many_files", "too many files", "files")`; duplicate full `filename` check -> `Refusal(422, "invalid_request", "duplicate file names", "files")`; for each name call `check_type(name)` and map `UnsupportedSource` to `Refusal(415, "unsupported_file", f"{name} is not supported", name)`; read `file.file.read()` and map `len(data) > max_file_bytes` to `Refusal(413, "file_too_large", f"{name} is too large", name)`; return `SourceFile(name, data)` for each. Add `class BodyLimit` ASGI middleware with `__init__(self, app: ASGIApp, multipart_limit: int = MAX_MULTIPART_BYTES, other_limit: int = MAX_BODY_BYTES)`: choose the limit by `content-type.startswith("multipart/form-data")`; if `content-length` exceeds it, send `413 request_entity_too_large` immediately; otherwise wrap `receive` and count bytes, raising a private `BodyTooLarge`, catch it before a response starts, and send the same JSON. Use `ApiError`.
- `src/studio/api/app.py`: add `def create_app(container: Container) -> FastAPI`. Create `app = FastAPI(title="Studio API")`, store `app.state.container = container`, add `BodyLimit` then `AccessMiddleware` (access outermost) with the token from `container.settings.api_token`. Define `GET /healthz` returning `Response(status_code=200)`. Define `GET /readyz`: call `container.checks["database"]()`; catch `DatabaseUnavailable` and raise `Refusal(503, "not_ready", "the database doesn't answer", None)`; return `Response(status_code=200)`. Create `router = APIRouter(prefix="/api")` and add these plain `def` endpoints:
  - `GET /models` -> `container.catalog.choices()` with `response_model=ModelChoices`.
  - `POST /runs` with `brief: Annotated[str, Form()]`, `script_profile: Annotated[str, Form()]`, `video_profile: Annotated[str, Form()]`, `auto_approve_script: Annotated[bool, Form()] = False`, `files: Annotated[list[UploadFile] | None, File()] = None`, `actor: Annotated[str, Depends(actor_name)]`; validate `scripting_profile(script_profile)` and `video_profile(video_profile)` first, mapping `UnknownProfile` to `422 unknown_model` with field `script_profile` or `video_profile`; call `read_uploads(files or [])`; return `container.service.start(NewRun(brief, script_profile, video_profile, auto_approve_script), sources, actor)` with `status_code=202` and `response_model=FilmRun`.
  - `GET /runs` with `limit: int = 20`, `before: str | None = None` -> `RunPage(runs=tuple(container.store.list_runs(limit, before)))`.
  - `GET /runs/{run_id}` -> validate no `"\x00"` (else `Refusal(422, "invalid_request", "invalid run id", "run_id")`); get the run; use `getattr(run, "script_version", None)` and `store.get_script` only when non-`None`, treating `RecordNotFound` as `script=None`; return `RunView(run=run, script=script, policy=store.latest_policy(run_id), approval=store.latest_approval(run_id), jobs=tuple(store.list_jobs(run_id)))`.
  - `GET /runs/{run_id}/scripts/{version}` -> validate run id and version in `1..2_147_483_647` (else `422 invalid_request`); call `store.get_run(run_id)` first so missing run is `404 run_not_found`; call `store.get_script` and map `RecordNotFound` to `404 not_found`.
  - `POST /runs/{run_id}/review` with `command: ReviewCommand`, `actor: Annotated[str, Depends(actor_name)]`; validate run id; call `container.service.review(run_id, command, actor)`; return `Response(status_code=202)`.
  - `GET /runs/{run_id}/audit` -> validate run id; call `store.get_run(run_id)` first; return `AuditTrail(events=tuple(store.list_events(run_id)))`.
  Add exception handlers: `Refusal` -> JSONResponse with `exc.error.model_dump()`; `RequestValidationError` -> `422 ApiError(code="invalid_request", message="invalid request", field=None)`; `Exception` -> log with `LOGGER.error("unhandled API error", exc_info=error)` and return `500 ApiError(code="internal_error", message="internal error", field=None)`. Include `router`.
- `tests/api/conftest.py`: fixtures `settings(tmp_path) -> Settings` with `database_url=f"sqlite:///{tmp_path / 'studio.db'}"`, `api_token=None`; `container(settings)` using `open_container(settings, {})`; `client(container)` using `TestClient(create_app(container), raise_server_exceptions=False)`. Add a helper `token_container(tmp_path)` with `api_token="secret"` for access tests. All fixtures close containers and clients in teardown.
- `tests/api/test_access.py`: prove spec 53–58 with `TestClient`. Use `app.openapi()` to enumerate every `/api` path and method; with no token, each request must return `401` and body code `unauthorized`. Test wrong token -> `401`; configured token on `/api/models` -> `200`; `/healthz` and `/readyz` without token -> `200` with token configured; actor absent -> `operator`, `X-Studio-Actor: Alice%20Smith` -> `Alice Smith`, and a 101-character decoded actor -> `422 invalid_request`.
- `tests/api/test_runs.py`: prove spec 16–27, 35–52. Use `TestClient`; `approve(1)` from `tests.graph.studio` as the valid review command. Tests must cover: health 200; ready 200; ready with a fake container whose `checks["database"]` raises `DatabaseUnavailable` -> 503 `not_ready` message; models 200 `ModelChoices`; every `APIRoute.endpoint` is not `inspect.iscoroutinefunction`; run creation 202 `FilmRun`, no script before `container.dispatcher.drain()`, script exists after drain; default and percent-decoded actor in `store.list_events`; two containers over one SQLite file see the same run; unknown profile 422 `unknown_model`; empty `RunPage(runs=[])`; runs page uses `limit`/`before`; run detail `RunView` keys; missing run 404 `run_not_found`; NUL run id 422 `invalid_request` with a `store` spy that fails if called; script route returns `FilmScript`, bad version 422, missing script 404 `not_found`, missing run 404 `run_not_found`; review 202 and queued without advance; duplicate review 409 `review_conflict`; stale review 409 `stale_script`; edit refused 422 `edit_refused` using a fake service that raises `EditRefused`; missing run review 404; audit `AuditTrail(events)`; missing run audit 404; every refusal body has exactly keys `code`, `message`, `field` and never contains `RuntimeError` or stack text; unexpected `catalog.choices()` failure gives 500 `internal_error`, body omits `"boom"`, and caplog contains it.
- `tests/api/test_uploads.py`: prove spec 28–34 and spec 6 via API and `read_uploads`. Use multipart posts. Unsupported `.exe` -> 415 `unsupported_file` and `GET /api/runs` stays empty. 21 files -> 413 `too_many_files`. One 10 MB + 1 byte file -> 413 `file_too_large`. Duplicate full name `a/report.txt` twice -> 422 `invalid_request` and no run. `a/report.txt` and `b/report.txt` -> 202 and `read_uploads` returns both full names. Call `read_uploads(..., max_files=1, max_file_bytes=2)` to prove small limits. Build a tiny FastAPI app with `BodyLimit` using small limits and TestClient to prove multipart and non-multipart over-limit requests return 413 `request_entity_too_large`. Also call `check_type("notes.exe")` directly and assert `UnsupportedSource`.
- `tests/api/__init__.py`: empty package marker.

**Definition of done:**
- [ ] `tests/api/test_access.py`, `test_every_openapi_api_route_requires_bearer_token`: proves spec 53–57. Enumerate `app.openapi()["paths"]`, replace `{...}` with `"x"` or `"1"`, call each method with no `Authorization`; assert 401 `unauthorized`. Wrong token -> 401; correct token on `/api/models` -> 200; `/healthz` and `/readyz` with token configured and no auth -> 200.
- [ ] `tests/api/test_access.py`, `test_actor_is_trusted_and_percent_decoded`: proves spec 24–25. POST a valid run with no header and assert the audit event actor is `operator`; POST with `Alice%20Smith` and assert `Alice Smith`; 101 decoded characters -> 422 `invalid_request`.
- [ ] `tests/api/test_runs.py`, `test_health_ready_and_models`: proves spec 16–19. `/healthz` 200; `/readyz` 200; fake database check raising `DatabaseUnavailable` -> 503 `not_ready` with message “the database doesn't answer”; `/api/models` 200 and JSON has `scripting` and `video` arrays of id/label.
- [ ] `tests/api/test_runs.py`, `test_each_route_endpoint_is_plain_def`: proves spec 20. Iterate `app.routes`; for each `APIRoute`, assert `not inspect.iscoroutinefunction(route.endpoint)`.
- [ ] `tests/api/test_runs.py`, `test_create_run_is_202_and_queued_not_advanced`: proves spec 21–23, 26. POST multipart with `brief`, `script_profile="mock"`, `video_profile="mock"`, `auto_approve_script=False`, and a text file; assert 202 and a `FilmRun`; before drain, `store.get_script(run.id, 1) is None`; after `container.dispatcher.drain()`, script exists. Open a second container over the same SQLite file and GET the detail; assert same run id.
- [ ] `tests/api/test_runs.py`, `test_unknown_profiles_are_422_unknown_model`: proves spec 27. POST with `script_profile="missing"` and with `video_profile="missing"`; assert 422 `unknown_model`.
- [ ] `tests/api/test_uploads.py`, `test_unsupported_file_is_refused_before_kept`: proves spec 28. POST one `.exe`; assert 415 `unsupported_file`; `GET /api/runs` returns `runs=[]`.
- [ ] `tests/api/test_uploads.py`, `test_upload_count_and_size_limits`: proves spec 29–30. 21 tiny files -> 413 `too_many_files`; one `10 * 1024 * 1024 + 1` byte file -> 413 `file_too_large`.
- [ ] `tests/api/test_uploads.py`, `test_duplicate_full_names_and_folders`: proves spec 31–32. Two `a/report.txt` -> 422 `invalid_request` and no run; `a/report.txt` plus `b/report.txt` -> 202 and `read_uploads` returns both full names.
- [ ] `tests/api/test_uploads.py`, `test_body_limit_is_413_for_both_content_types`: proves spec 33–34. Use a small FastAPI app with `BodyLimit(multipart_limit=32, other_limit=8)`; multipart body over 32 -> 413 `request_entity_too_large`; non-multipart body over 8 -> 413 `request_entity_too_large`.
- [ ] `tests/api/test_runs.py`, `test_run_pages_and_detail`: proves spec 35–37. With no runs, `GET /api/runs` -> `RunPage(runs=())`; create runs and query `limit`/`before`; existing run detail returns `run`, `script`, `policy`, `approval`, `jobs` keys.
- [ ] `tests/api/test_runs.py`, `test_run_detail_and_script_refusals`: proves spec 38–43. Missing run detail -> 404 `run_not_found`; NUL run id -> 422 `invalid_request` without calling the store spy; script route returns `FilmScript`; version `0` and `2_147_483_648` -> 422 `invalid_request`; missing script -> 404 `not_found`; missing run -> 404 `run_not_found`.
- [ ] `tests/api/test_runs.py`, `test_review_queues_and_refuses`: proves spec 44–49. Valid `approve(1)` -> 202, command recorded, no advance before drain; same command again -> 409 `review_conflict`; stale version -> 409 `stale_script`; fake service raising `EditRefused` -> 422 `edit_refused`; missing run -> 404 `run_not_found`.
- [ ] `tests/api/test_runs.py`, `test_audit_and_refusal_shape`: proves spec 50–52. Existing run audit -> 200 `AuditTrail(events)`; missing run -> 404 `run_not_found`; every refusal JSON has exactly `code`, `message`, `field`, no exception cause or stack text.
- [ ] `tests/api/test_runs.py`, `test_unexpected_exception_is_500_and_logged`: proves spec 58. Fake container whose `catalog.choices()` raises `RuntimeError("boom")`; `GET /api/models` -> 500 `internal_error`, body does not contain `"boom"`, caplog contains `"boom"`.
- [ ] Observable: `python -m pytest tests/api/test_access.py tests/api/test_runs.py tests/api/test_uploads.py -v` exits 0.

**Verify:**
```bash
python -m pytest tests/api/test_access.py tests/api/test_runs.py tests/api/test_uploads.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: Contract and start command
<!-- phase: 4 -->
<!-- targets: src/studio/api/__main__.py, src/studio/api/contract.py, contracts/openapi.json, tests/api/test_contract.py, tests/api/test_main.py -->
<!-- frozen: src/studio/api/app.py, src/studio/api/access.py, src/studio/api/errors.py, src/studio/api/uploads.py, src/studio/api/views.py, src/studio/api/__init__.py, src/studio/container.py, src/studio/settings.py, src/studio/gateways/**, src/studio/worker/**, src/studio/rag/**, src/studio/graph/**, src/studio/store/**, src/studio/policy/**, src/studio/artifacts/**, src/studio/domain/**, tests/api/__init__.py, tests/api/conftest.py, tests/api/test_access.py, tests/api/test_runs.py, tests/api/test_uploads.py, tests/gateways/**, tests/graph/**, tests/store/**, tests/rag/**, tests/worker/**, tests/test_container.py, tests/test_ci.py, tests/test_skeleton.py -->

**Goal:** A reviewer can regenerate the checked-in OpenAPI document from the app, fail on a stale contract, and start a real process that serves the app with the inline queue, drains work after `SIGTERM`, and exits 0.

**Changes:**
- `src/studio/api/contract.py`: add `CONTRACT_PATH = Path(__file__).resolve().parents[3] / "contracts" / "openapi.json"`. Add `def openapi() -> dict[str, Any]`: build `settings = Settings(api_token=None)`, build a placeholder container with `cast(Container, SimpleNamespace(settings=settings))`, call `create_app(container).openapi()`, and return the dict. Add `def main() -> None`: create `CONTRACT_PATH.parent`, write `json.dumps(openapi(), indent=2, sort_keys=True) + "\n"` with UTF-8. Add `if __name__ == "__main__": main()`.
- `src/studio/api/__main__.py`: add `def main() -> None`: `settings = Settings()`; `with open_container(settings, os.environ) as container:`; `app = create_app(container)`; `server = uvicorn.Server(uvicorn.Config(app, host=settings.api_host, port=settings.api_port, log_level="info"))`; define `def stop(signum: int, frame: FrameType | None) -> None: server.should_exit = True`; install it with `signal.signal(signal.SIGTERM, stop)` and restore the previous handler in `finally`; run `with container.dispatcher.working(): asyncio.run(server.serve())`; after the context exits and the container closes, call `sys.exit(0)`. Do not use `server.run()` because uvicorn re-raises captured signals; `serve()` avoids that and lets `working()` drain before exit.
- `contracts/openapi.json`: checked-in output of `python -m studio.api.contract`, sorted keys, two-space indent, trailing newline.
- `tests/api/test_contract.py`: add `test_checked_in_contract_matches_generated_document`: read `contracts/openapi.json`, parse JSON, and assert it equals `studio.api.contract.openapi()`.
- `tests/api/test_main.py`: add `test_sigterm_after_request_finishes_queued_work_and_exits_zero`. Pick a free localhost port with `socket`; create `tmp_path / "studio.db"`; environment copies `os.environ` with `STUDIO_DATABASE_URL=f"sqlite:///{db_path}"`, `STUDIO_API_HOST="127.0.0.1"`, `STUDIO_API_PORT=str(port)`, and no `STUDIO_API_TOKEN`. Start `subprocess.Popen([sys.executable, "-m", "studio.api"], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)`. Poll `httpx.get(f"http://127.0.0.1:{port}/healthz")` until 200 with a short timeout. POST a valid multipart run with `script_profile="mock"`, `video_profile="mock"`, `auto_approve_script="false"`, and a text file; capture the returned `FilmRun.id`. Send `process.send_signal(signal.SIGTERM)` immediately after the response; `process.wait(timeout=10)`; assert `returncode == 0`. Open a fresh `open_container(Settings(database_url=f"sqlite:///{db_path}"), {})` and assert `store.get_script(run_id, 1) is not None`. In `finally`, terminate and kill the process if still running.

**Definition of done:**
- [ ] `tests/api/test_contract.py`, `test_checked_in_contract_matches_generated_document`: proves spec 59–60. If `contracts/openapi.json` is missing, stale or formatted differently after JSON parsing, the test fails.
- [ ] Observable CLI: `python -m studio.api.contract` exits 0, creates `contracts/openapi.json`, and a second run leaves the same JSON content.
- [ ] `tests/api/test_main.py`, `test_sigterm_after_request_finishes_queued_work_and_exits_zero`: proves spec 61. The real process serves `/healthz`, accepts `POST /api/runs`, receives `SIGTERM`, exits with status 0, and the same SQLite database contains script version 1 for the run id.
- [ ] Final gate: the whole suite command `python -m pytest -q && npm test` passes on the finished branch; this proves spec 62.
- [ ] Observable: `python -m pytest tests/api/test_contract.py -v`, then `python -m studio.api.contract`, then `python -m pytest tests/api/test_contract.py tests/api/test_main.py -v` exits 0.

**Verify:**
```bash
python -m pytest tests/api/test_contract.py -v
python -m studio.api.contract
python -m pytest tests/api/test_contract.py tests/api/test_main.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Removing `ModelCatalog.scripting_choices` in phase 1 can break an unseen caller; the phase 1 catalog tests and the whole-suite final gate catch it.
- `InlineDispatcher.working()` can hide a failed advance by design; phase 1 tests assert the failure is logged and remaining work is drained, while `drain()` still raises directly.
- `open_container` wires several approved constructors whose exact call shapes matter; phase 2 tests and the final gate catch a wrong constructor, and open questions name the assumptions.
- SQLite locking or a lingering engine can make two-container tests flaky; phase 2 and phase 3 use file-backed SQLite and close every container.
- `BodyLimit` implemented as ASGI middleware can miss chunked bodies or send a second response; phase 3 tests exercise both content types through a small middleware app and the normal default app.
- Middleware ordering can let a request body be read before auth; phase 3 adds access outermost and tests every OpenAPI `/api` route without a token.
- Review command parsing is a Pydantic union from the existing domain; phase 3 tests use the real `approve(1)` helper and assert refusal mapping.
- `SIGTERM` during uvicorn can exit before the queue drains; phase 4 avoids `Server.run()` and tests a real process, exit code, and persisted script.
- OpenAPI output can be stale or non-deterministic; phase 4 sorts keys, writes a trailing newline, and compares parsed JSON in both the phase block and final verification.

## Open questions
- The design does not name the exact success body for `/healthz` and `/readyz`; the plan returns an empty 200 `Response`, and tests assert status only.
- Duplicate full upload names have no dedicated code; the plan uses `422 invalid_request`, as assumed in the spec.
- An actor outside 1–100 percent-decoded characters has no dedicated code; the plan uses `422 invalid_request`.
- Zero uploaded files are accepted because only an upper limit is specified; the plan passes an empty tuple to `RunService.start`.
- The exact success body for review is unspecified; the plan returns a bodyless 202.
- `Container.checks` is assumed to be `Mapping[str, Callable[[], None]]` keyed by `"database"`, as stated in the spec.
- `VideoProfile` is assumed to be exactly `MockVideo` for this piece.
- `RunStore` is assumed to take the session factory as `RunStore(make_session_factory(engine))`; `make_vector_store` is assumed to take the `EmbeddingProfile`; these follow the approved pieces, and a mismatch should stop the build and revise this plan.
- The container has no settings field for the scripting profile in the approved interfaces, so the plan uses `catalog.scripting_profile("mock")` for the container’s single scripting gateway. Requests still validate their requested profile and the worker remains offline in tests.
- `FilmRun` is assumed to expose the current script version as `script_version`; run detail uses `getattr(run, "script_version", None)` so a missing field yields `script=None` rather than an attribute crash.
- Artifacts are not exposed on `Container`; phase 3 asserts the API passes full `SourceFile` names and that accepted runs return 202, while actual source saving remains covered by the existing `RunService` tests.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/007-agentos-piece-7-studio-api/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/007-agentos-piece-7-studio-api`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

