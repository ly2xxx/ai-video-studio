<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-1.md#piece-7@898fea9 -->
## Summary
Adds a Studio API under `src/studio/api/` for health, readiness, model choices, run creation/pages/detail, scripts, review and audit, backed by a container and an inline dispatcher. It also adds optional bearer-token access, trusted actor recording, upload and body limits, structured API errors, an OpenAPI contract writer and a signal-safe API start command.

## Behaviour
1. Given no `STUDIO_API_TOKEN` in the environment, when `Settings()` is created, then `api_token` is `None`.
2. Given `STUDIO_API_TOKEN` and the new `STUDIO_` API settings are set, when `Settings()` is created, then those values are read into `Settings` and the token is a `SecretStr`.
3. Given the default catalog, when `load_catalog()` returns, then `choices()` returns a `ModelChoices` whose `scripting` and `video` entries each expose only `id` and `label`.
4. Given the default catalog, when `video_profile("mock")` is called, then it returns a `MockVideo` whose `config()` is a `VideoModelConfig` with the mock resolution and cost of $0.05 per second.
5. Given an unknown video profile id, when `video_profile(id)` is called, then it raises `UnknownProfile`.
6. Given a file name that `check_type` rejects, when `check_type(name)` is called, then it raises `UnsupportedSource`.
7. Given queued run ids, when `InlineDispatcher.drain()` is called, then `advance` is called once for each id and the queue is empty.
8. Given queued work whose `advance` raises, when `InlineDispatcher.drain()` is called, then that exception is raised to the caller.
9. Given queued work, when `InlineDispatcher.working()` is used as a context manager, then the work runs in a thread and the queue is empty when the context exits.
10. Given an `advance` failure inside `InlineDispatcher.working()`, when the context exits, then the failure is logged and the remaining queued work is drained.
11. Given SQLite settings, when `open_container(settings, environ)` is entered, then it returns a `Container` with settings, catalog, store, service, dispatcher and checks, and the SQLite tables exist.
12. Given a container over a working SQLite database, when the named `database` check is called, then it returns without raising.
13. Given a container whose database cannot answer, when the named `database` check is called, then it raises.
14. Given an open container, when a run id is put on its `InlineDispatcher` and `drain()` is called, then `WorkflowRunner.advance` has advanced that run.
15. Given an open container, when its context exits, then its resources are closed and no further queued work runs.
16. Given a working app, when `GET /healthz` is requested, then it responds 200.
17. Given a working database, when `GET /readyz` is requested, then it responds 200.
18. Given the database check raises, when `GET /readyz` is requested, then it responds 503 with `code="not_ready"` and the message “the database doesn't answer”.
19. Given a container, when `GET /api/models` is requested, then it responds 200 with the catalog's `choices()` as `ModelChoices`.
20. Given the created app, when each route endpoint is inspected, then it is a plain `def`, not `async def`.
21. Given a valid multipart run creation with brief, script profile, video profile, files and auto-approve flag, when `POST /api/runs` is requested, then it responds 202 with the created `FilmRun`.
22. Given a valid run creation, when the response is returned, then no `advance` has run yet and the run id is queued on the dispatcher.
23. Given a valid run creation carrying files, when it is accepted, then each file is saved under `source_key(run_id, name)`.
24. Given a valid run creation with `X-Studio-Actor` absent, when it is accepted, then the audit trail records actor `operator`.
25. Given a valid run creation with a percent-encoded `X-Studio-Actor`, when it is accepted, then the audit trail records the decoded actor.
26. Given two app instances over the same database, when the first creates a run and the second fetches it, then the second returns the same `FilmRun`.
27. Given a run creation with an unknown script or video profile, when posted, then it responds 422 with `code="unknown_model"`.
28. Given a run creation with an unsupported uploaded file, when posted, then it responds 415 with `code="unsupported_file"` and the file is not kept.
29. Given a run creation with 21 files, when posted, then it responds 413 with `code="too_many_files"`.
30. Given a run creation with one file over 10 MB, when posted, then it responds 413 with `code="file_too_large"`.
31. Given a run creation with two files whose full upload names are identical, when posted, then it responds 422 with `code="invalid_request"` and neither is kept.
32. Given a run creation with files named `a/report.txt` and `b/report.txt`, when posted, then both are accepted and kept under their full names.
33. Given a multipart request body over 50 MB, when sent, then it responds 413 with `code="request_entity_too_large"`.
34. Given a non-multipart request body over 1 MB, when sent, then it responds 413 with `code="request_entity_too_large"`.
35. Given no runs, when `GET /api/runs` is requested, then it responds 200 with `RunPage(runs=())`.
36. Given stored runs and query values `limit` and `before`, when `GET /api/runs?limit=N&before=B` is requested, then it responds 200 with a `RunPage` containing the runs from `RunStore.list_runs(N, B)`.
37. Given an existing run, when `GET /api/runs/{run_id}` is requested, then it responds 200 with a `RunView` containing the run, script, policy, approval and jobs.
38. Given a run id that does not exist, when run detail is requested, then it responds 404 with `code="run_not_found"`.
39. Given a run id containing a NUL, when any run route is requested, then it responds 422 with `code="invalid_request"` without querying the database.
40. Given an existing run and script version, when `GET /api/runs/{run_id}/scripts/{version}` is requested, then it responds 200 with that `FilmScript`.
41. Given a script version outside 1 to 2,147,483,647, when the script route is requested, then it responds 422 with `code="invalid_request"`.
42. Given a missing script version for an existing run, when the script route is requested, then it responds 404 with `code="not_found"`.
43. Given a missing run for the script route, when the script route is requested, then it responds 404 with `code="run_not_found"`.
44. Given an existing run and a valid `ReviewCommand`, when `POST /api/runs/{run_id}/review` is requested, then it responds 202 and the command is recorded through `RunService.review` with the trusted actor.
45. Given a valid review request, when the response is returned, then the run id is queued and no `advance` has run yet.
46. Given a review command already recorded, when posted, then it responds 409 with `code="review_conflict"`.
47. Given a review command for a stale script, when posted, then it responds 409 with `code="stale_script"`.
48. Given an edit command that `edited` refuses, when posted, then it responds 422 with `code="edit_refused"`.
49. Given a missing run for review, when posted, then it responds 404 with `code="run_not_found"`.
50. Given a run with audit events, when `GET /api/runs/{run_id}/audit` is requested, then it responds 200 with `AuditTrail(events)`.
51. Given a missing run for audit, when the audit route is requested, then it responds 404 with `code="run_not_found"`.
52. Given a refusal response, when parsed, then it has `code`, `message` and `field` keys, and no exception cause or stack text.
53. Given no token configured, when `GET /api/models` is requested without `Authorization`, then it is allowed.
54. Given `STUDIO_API_TOKEN` configured, when any `/api` route from the OpenAPI document is requested without a bearer token, then each responds 401 with `code="unauthorized"`.
55. Given `STUDIO_API_TOKEN` configured, when a request presents a bearer token other than the configured token, then it responds 401 with `code="unauthorized"`.
56. Given `STUDIO_API_TOKEN` configured, when a request presents the configured bearer token, then the `/api` route is allowed.
57. Given `STUDIO_API_TOKEN` configured, when `GET /healthz` or `GET /readyz` is requested without authorization, then it responds normally.
58. Given an unexpected exception in a handler, when the route is requested, then it responds 500 with `code="internal_error"`, does not include the exception or cause in the body, and logs the cause.
59. Given the app, when `python -m studio.api.contract` runs, then it writes `contracts/openapi.json` with the app's OpenAPI document.
60. Given the checked-in `contracts/openapi.json`, when the contract test compares it with the generated document, then the test fails if the file is stale.
61. Given `python -m studio.api` started over SQLite with queued work, when it receives `SIGTERM` after a request, then it finishes queued work and exits with status 0.
62. Given the existing test suite, when the change is applied, then all existing tests still pass.

## Interfaces

| File | Symbol | Signature / shape |
|---|---|---|
| `src/studio/settings.py` | `Settings.api_token` | `SecretStr \| None = None` |
| `src/studio/settings.py` | `Settings.api_host` | `str = "127.0.0.1"` |
| `src/studio/settings.py` | `Settings.api_port` | `int = 8000` |
| `src/studio/settings.py` | `Settings.model_catalog` | `Path = DEFAULT_CATALOG` |
| `src/studio/settings.py` | `Settings.policy_file` | `Path = DEFAULT_RULES` |
| `src/studio/gateways/catalog.py` | `class MockVideo(DomainModel)` | fields: `kind: Literal["mock"] = "mock"`, `id: str`, `label: str`, `model: str`, `resolution: str`, `cost_per_second_usd: Decimal`; method `config(self) -> VideoModelConfig` |
| `src/studio/gateways/catalog.py` | `class ModelChoices(DomainModel)` | fields: `scripting: tuple[ModelChoice, ...]`, `video: tuple[ModelChoice, ...]` |
| `src/studio/gateways/catalog.py` | `ModelCatalog.video` | `tuple[VideoProfile, ...]` |
| `src/studio/gateways/catalog.py` | `ModelCatalog.video_profile` | `def video_profile(self, profile_id: str) -> VideoProfile` |
| `src/studio/gateways/catalog.py` | `ModelCatalog.choices` | `def choices(self) -> ModelChoices`; replaces `scripting_choices` |
| `src/studio/gateways/catalog.py` | `load_catalog` | unchanged: `def load_catalog(path: Path = DEFAULT_CATALOG) -> ModelCatalog` |
| `src/studio/gateways/catalog.yaml` | `video` | add a `video` list with `mock` at `$0.05` per second |
| `src/studio/rag/loader.py` | `check_type` | `def check_type(name: str) -> None`; raises `UnsupportedSource` |
| `src/studio/worker/inline.py` | `class InlineDispatcher` | `def connect(self, advance: Callable[[str], None]) -> None`; `def drain(self) -> None`; `def working(self) -> ContextManager[None]` |
| `src/studio/container.py` | `open_container` | `def open_container(settings: Settings, environ: Mapping[str, str]) -> Iterator[Container]` as a context manager |
| `src/studio/container.py` | `Container` | `Container(settings: Settings, catalog: ModelCatalog, store: RunStore, service: RunService, dispatcher: InlineDispatcher, checks: Mapping[str, Callable[[], None]])`; `checks["database"]` is the named readiness check |
| `src/studio/api/views.py` | `RunPage` | `class RunPage(DomainModel): runs: tuple[FilmRun, ...]` |
| `src/studio/api/views.py` | `RunView` | `class RunView(DomainModel): run: FilmRun; script: FilmScript \| None; policy: PolicyDecision \| None; approval: ApprovalGrant \| None; jobs: tuple[RenderJob, ...]` |
| `src/studio/api/views.py` | `AuditTrail` | `class AuditTrail(DomainModel): events: tuple[AuditEvent, ...]` |
| `src/studio/api/errors.py` | `ApiError` | `ApiError(code: str, message: str, field: str \| None)`; response fields are `code`, `message`, `field` |
| `src/studio/api/errors.py` | `Refusal` | `Refusal(status: int, code: str, message: str, field: str \| None)` |
| `src/studio/api/errors.py` | refusal mapping | `401 unauthorized`; `404 run_not_found`, `not_found`; `409 review_conflict` for `AlreadyRecorded`, `stale_script` for `StaleReview`; `413 too_many_files`, `file_too_large`, `request_entity_too_large`; `415 unsupported_file`; `422 invalid_request`, `edit_refused`, `unknown_model`; `500 internal_error`; `503 not_ready` for readiness |
| `src/studio/api/access.py` | access rules | when `STUDIO_API_TOKEN` is set, every `/api` route requires `Authorization: Bearer` compared in constant time; `X-Studio-Actor` is percent-encoded, 1 to 100 characters, defaults to `operator`, and is trusted |
| `src/studio/api/uploads.py` | `class BodyLimit` | ASGI middleware; stops reading after 50 MB for multipart and 1 MB for non-multipart |
| `src/studio/api/app.py` | `create_app` | `def create_app(container: Container) -> FastAPI` |
| `src/studio/api/__init__.py` | package | API package for the routes and views |
| `src/studio/api/contract.py` | command | `python -m studio.api.contract` writes `contracts/openapi.json` |
| `src/studio/api/__main__.py` | command | `python -m studio.api` runs uvicorn with the inline queue and turns `SIGTERM` into `sys.exit()` after finishing queued work |
| `pyproject.toml` | dependencies | add `fastapi==0.168.5`, `python-multipart==0.0.37`, `uvicorn==0.58.0`; update `uv.lock` |

| Method | Path | Request | Success response |
|---|---|---|---|
| `GET` | `/healthz` | none | 200; body not specified by the design |
| `GET` | `/readyz` | none | 200; body not specified by the design; failure is 503 `not_ready` |
| `GET` | `/api/models` | none | 200 `ModelChoices` |
| `POST` | `/api/runs` | multipart: `brief: str`, `script_profile: str`, `video_profile: str`, `files: list[UploadFile]`, `auto_approve_script: bool` | 202 `FilmRun` |
| `GET` | `/api/runs` | query: `limit: int = 20`, `before: str \| None = None` | 200 `RunPage` |
| `GET` | `/api/runs/{run_id}` | path: `run_id: str` | 200 `RunView` |
| `GET` | `/api/runs/{run_id}/scripts/{version}` | path: `run_id: str`, `version: int` | 200 `FilmScript` |
| `POST` | `/api/runs/{run_id}/review` | path: `run_id: str`; body: `ReviewCommand` | 202; no response body specified by the design |
| `GET` | `/api/runs/{run_id}/audit` | path: `run_id: str` | 200 `AuditTrail` |

## Out of scope
- A real Redis/Arq worker queue, Temporal, an OPA sidecar, an MCP server, Terraform-managed RDS or ElastiCache, and user accounts.
- Model calls, rendering or FFmpeg work inside HTTP handlers.
- Frontend screens beyond consuming the API contract.
- New domain, graph, store or worker behaviour beyond what the approved Studio API piece requires.
- A login flow or user-account model; authentication remains the optional bearer token.
- New upload source formats beyond the existing source-type checking.

## Open questions
- The design does not specify the exact success bodies for `/healthz` and `/readyz`; assumed status-only success responses, with the documented `503 not_ready` failure.
- Duplicate full upload names have no dedicated error code in the listed refusals; assumed `422 invalid_request`.
- The response for an `X-Studio-Actor` outside 1 to 100 percent-decoded characters is not specified; assumed `422 invalid_request`.
- Whether `POST /api/runs` may accept zero files is not stated; assumed yes because only an upper file-count limit is given.
- The success body for `POST /api/runs/{run_id}/review` is not stated; assumed 202 with no required body.
- The exact type of `Container.checks` is not shown; assumed a mapping keyed by `"database"` to a no-argument callable that raises when the database cannot answer.
- The exact `VideoProfile` alias or union is not shown; assumed `MockVideo` is its only member for this piece.
- The exact error JSON shape is not shown beyond `ApiError(code, message, field)`; assumed those three fields are present and causes are omitted.
