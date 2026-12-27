# Phase 1: from text to an approved script

Seven pieces take a brief and some documents to a script that policy and a person have approved. Read
[`design.md`](design.md) first: its rules and facts hold for every piece here.

## Piece 1: Typed domain objects

A model's words become objects with named fields that can be checked, and both halves of the studio agree on them. Everything
here was tried in a prototype: use these names, types and values as they stand. Four phases: project and `base`/`enums`; `script`/`policy`;
`render`/`run`/`audit`; contract, web half and CI.

- **Project**: `pyproject.toml`: build backend `hatchling==1.33.0`, package `studio` in `src/studio/` (with `py.typed`), `requires-python = ">=3.12,<3.13"`, dependency `pydantic==2.14.4`, dependency group `dev` =
  mypy, pytest, ruff. `[tool.pytest]` `testpaths = ["tests"]`, `addopts = ["--strict-markers", "--strict-config"]`, `filterwarnings = ["error"]`. Ruff: `line-length = 120`, `src = ["src", "tests"]`, `select` = E, F, I, UP, B, SIM, RUF, S, DTZ, PT, RET,
  ARG, BLE, ERA, T20, C4; per file only: `tests/**` S101, and `tools/filmkit/**` E501, RUF001, S603, S607, T20. Mypy: `strict`, `files = ["src", "tests"]`, the plugin `pydantic.mypy`. `uv.lock`. `.gitignore` gains `.venv/`, `__pycache__/`
  and the three tools' caches. Root `package.json` (private, workspace `frontend`, scripts `test` and `typecheck` that run the workspace's), `package-lock.json`, `.nvmrc` = `22`, `frontend/package.json` (typescript, vitest), `frontend/tsconfig.json` (strict, `noUncheckedIndexedAccess`, `resolveJsonModule`).
- **`src/studio/domain/base.py`**: `DomainModel` (frozen, extra forbidden, `json_schema_serialization_defaults_required`); `Text` = a string with something other than spaces (`pattern=r"\S"`); `UsdAmount` = `Decimal` ≥ 0 and finite; `UtcTime` = `AwareDatetime`
  turned into UTC; `evolve`; `new_id()` = `uuid4().hex`; `utc_now()`. Lists in models are tuples, so a frozen model can't change inside.
- **`enums.py`** (`StrEnum`, members in capitals, values in this order): `RunStatus` = created, drafting, awaiting_approval, rendering, human_takeover, assembling, completed, stopped_without_render, cancelled, failed. `OutcomePath` = success,
  stop_without_render, retry_with_same_idempotency_key, human_takeover. `JobStatus` = pending, submitted, retry_scheduled, human_takeover, succeeded, cancelled. `RenderErrorKind` = timeout, rate_limited, server_error, content_moderation, conflict,
  provider_rejected, with property `is_transient` (the first three). `ApprovalDecision` = approved, rejected, auto_approved. `CompensationKind` = delete_objects, keep_clips. `CompensationStatus` = pending, done.
- **`script.py`**: `SceneId` = `^s[0-9]{2}$`. `EvidenceRef(id, source_name, chunk_id, quote: Text, score: FiniteFloat)`; `CharacterSpec(id, name, description)`; `SceneSpec(id: SceneId, title, prompt, narration: Text, duration_seconds: int 1–12, character_ids: tuple[str, …],
  evidence_ids: tuple[str, …]` with at least one`)`; `FilmScript(version ≥ 1, title, logline, characters, scenes` with at least one`, evidence)`. A script is refused when an id repeats among its characters, scenes or evidence, or a scene names an unknown character or evidence; the message names the scene and the ids.
- **`policy.py`**: `VideoModelConfig(profile, provider, model, resolution: Text, cost_per_second_usd: UsdAmount)`. `PolicyInput(run_id, script, video_model, auto_approve_script)`, whose property `estimated_render_cost_usd` is all scenes' seconds × the price of a second. `PolicyViolation(rule, message)`.
  `PolicyDecision(allow, violations, policy_version, estimated_render_cost_usd)`, refused unless `allow` is true exactly when there are no violations. `ApprovalGrant(run_id, script_version, decision: ApprovalDecision, actor, reason: Text | None = None, decided_at)`: a rejection needs a reason.
- **`render.py`**: `idempotency_key(run_id: str, script_version: int, scene_id: str, video_model: VideoModelConfig) -> str` = SHA-256 hex of `json.dumps([run_id, script_version, scene_id, video_model.model_dump(mode="json")], sort_keys=True, separators=(",", ":"))`. `IdempotencyKey` = 64 hex digits; `Attempt` = int ≥ 1.
  `RetryState(idempotency_key, attempt, max_attempts, last_error_kind: RenderErrorKind, last_error: Text, next_attempt_at: UtcTime)`. `RenderJob(id, run_id, script_version, scene_id, video_model, idempotency_key, status = pending, attempt = 1, provider_job_id: Text | None = None, retry: RetryState | None = None, revision ≥ 1 = 1, created_at, updated_at)`.
  `RenderResult(job_id, run_id, scene_id, idempotency_key, clip_key: Text, duration_seconds: float > 0, cost_usd: UsdAmount, created_at)`. `CompensationTask(id, run_id, kind: CompensationKind, object_keys: tuple[Text, …], reason: Text, status = pending, created_at, completed_at: UtcTime | None = None)`.
- **`run.py`**: `FilmRun(id, brief: Text, status = created, outcome: OutcomePath | None = None, stop_reason: Text | None = None, auto_approve_script = False, script_model: Text, video_model: VideoModelConfig, script_version: int ≥ 1 | None = None, film_key: Text | None = None, created_at, updated_at)`.
  `transition(run, to, **changes) -> FilmRun` raises `InvalidTransition(run_id, current, to)`, a `ValueError`, unless the read-only mapping `ALLOWED_TRANSITIONS` has the step:

  | From | To |
  | :-- | :-- |
  | created | drafting, cancelled, failed |
  | drafting | awaiting_approval, rendering (approved without asking), stopped_without_render, cancelled, failed |
  | awaiting_approval | drafting (changes were asked for), rendering, stopped_without_render, cancelled, failed |
  | rendering | human_takeover, assembling, cancelled, failed |
  | human_takeover | rendering, cancelled, failed |
  | assembling | completed, cancelled, failed |
  | completed, stopped_without_render, cancelled, failed | nothing: they are final |

- **`audit.py`**: `StateChange(field: Text, before: JsonValue, after: JsonValue)`, `ModelUsage(model, prompt_tokens ≥ 0, completion_tokens ≥ 0, estimated_cost_usd)`, `AuditEvent(id, run_id, sequence ≥ 1, at, actor, node, event: Text, changes: tuple[StateChange, …] = (), trace_id: Text | None = None, usage: ModelUsage | None = None)`.
- **`__init__.py`** exports every public name of these seven modules; other code imports from `studio.domain`.
- **`contract.py`**: `BROWSER_MODELS` = ApprovalGrant, AuditEvent, CompensationTask, FilmRun, FilmScript, PolicyDecision, RenderJob, RenderResult. `schema_text()` = pydantic's `models_json_schema` of them in `"serialization"` mode, as sorted, indented JSON; `python -m studio.domain.contract` writes it to
  `contracts/domain.schema.json`. A test fails when the file is out of date.
- **`frontend/src/domain.ts`**: the seven closed lists as `as const` arrays (`RUN_STATUSES`, `OUTCOME_PATHS`, `JOB_STATUSES`, `RENDER_ERROR_KINDS`, `APPROVAL_DECISIONS`, `COMPENSATION_KINDS`, `COMPENSATION_STATUSES`), each with its union type. `domain.test.ts` beside it compares them with **every** `enum` in the contract, so a new one can't be
  forgotten. Object types are generated from the API's contract in piece 13, not written by hand.
- **`.github/workflows/ci.yml`**: on every pull request and push to `main`, `permissions: contents: read`, a newer push cancels the older run of a pull request. Job `python`: `uv sync --locked`, `ruff check .`, `ruff format --check .`, `mypy`, `python -m pytest -q`. Job `web`: `npm ci`, `npm run typecheck`, `npm test`. Actions are pinned by
  commit: `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1` (v7.0.1), `actions/setup-node@8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce` (v7.2.0), `astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951` (v10.4.2).
- **Tests**: `tests/builders.py` (phase 1 makes it, phases 2 and 3 add to it) has one valid object of each kind: `make_script(**fields)`, `make_scene`, `make_video_model`, `make_run`, `make_job` and so on, with `NOW` and `RUN_ID`. Tests are in `tests/domain/test_<module>.py`. Each invariant above has an accepted and a refused case;
  every pair of statuses is checked against the table; the key is the same after a trip through JSON, changes with each of its four parts, and one value is pinned, because a changed recipe would bill old work again.

## Piece 2: Run store and audit trail

Every step of a run is saved with the reason, in one transaction, so a stopped run can explain itself.

- **`src/studio/store/tables.py`**: SQLAlchemy 2 typed tables `runs`, `scripts` (run, version), `policy_decisions`, `approvals`, `render_jobs` (unique `idempotency_key`),
  `render_results`, `compensation_tasks`, `audit_events` (unique run and sequence). Columns for what is queried; the model's own JSON in a `body` column.
- **`src/studio/store/run_store.py`**: `RunStore(session_factory, clock)`. `create_run`, `get_run` (raises `RunNotFound`), `list_runs(limit, before)`,
  `transition(run_id, to, step: Step, **changes) -> FilmRun`, `save_script`, `get_script(run_id, version=None)`, `record_policy`, `record_approval`,
  `latest_policy`, `latest_approval`, `add_jobs`, `get_job`, `list_jobs`, `update_job(job, step)`, `add_result`, `list_results`, `add_compensation`, `update_compensation`,
  `list_compensations`, `record_event`, `list_events`. `Step(actor, node, event, trace_id=None, usage=None)` says who and why.
- Every writing method appends exactly one `AuditEvent` in the same transaction, with the `StateChange`s worked out from the old and new models. The next sequence
  number is taken while holding the run's row (`with_for_update`; SQLite ignores it), so two writers can't share one.
- **Stale writes lose**: `transition` applies the domain's rule to the row as it is now; `update_job` compares the stored job's `revision` and raises `StaleJob`.
- **Immutable audit**: SQLAlchemy events raise `AuditIsImmutable` on an update or delete of an audit row; `RunStore` has no method for either.
- **Migrations**: Alembic in `migrations/`, first revision written by hand; the URL comes from `STUDIO_DATABASE_URL`. `create_all` is for tests only.
- **`src/studio/settings.py`**: `Settings` (pydantic-settings, prefix `STUDIO_`) with `database_url: SecretStr`. **`src/studio/store/engine.py`**: `make_engine(settings)`,
  `make_session_factory(engine)`; foreign keys on for SQLite.
- **`ci.yml`**: a job with a `pgvector/pgvector:pg16` service runs `alembic upgrade head` and `pytest -m postgres`.
- **Tests**: a failure between the change and its event leaves neither; two threads writing events for one run on Postgres get different sequence numbers; migrated
  tables equal the metadata (Alembic's `compare_metadata`); each refusal above.

## Piece 3: Policy engine

Whether a run may go on is decided by a file of rules that can be read, tested and replaced without touching the workflow.

- **`src/studio/policy/engine.py`**: `class PolicyEngine(Protocol): def evaluate(self, policy_input: PolicyInput) -> PolicyDecision`.
- **`src/studio/policy/rules.yaml`**: `version`, `max_scenes: 12`, `max_render_cost_usd: 25`, `auto_approve_budget_usd: 5`, `disallowed_terms: […]`. `PolicyRules` checks it when it is
  loaded: unknown keys, a negative number, or an auto-approve budget above the maximum are refused.
- **`src/studio/policy/yaml_engine.py`**: `YamlPolicyEngine(rules)`, `from_file(path)`. One small pure function per rule, each returning violations, run in order; **all** violations are
  reported, not the first. Rule names: `max_scenes`, `max_render_cost`, `auto_approve_budget`, `disallowed_term`.
- `auto_approve_budget` applies only when `auto_approve_script` is true: such a run is denied, not sent to a person, so it stops before any render call.
- Disallowed terms match whole words, ignoring case, accents and repeated spaces, in the title, logline, narration, prompts and character text. The message names the scene and
  the term.
- **OPA contract**, `src/studio/policy/opa.py`: `to_opa_input(policy_input) -> OpaInput` serialises as `{"input": {…}}`, and `from_opa_result(OpaResult) -> PolicyDecision` reads
  `{"result": {"allow", "violations", "policy_version", "estimated_render_cost_usd"}}`. `docs/policy.md` shows both and the same rules in Rego, marked as not used in v1.
- Setting `STUDIO_POLICY_FILE` names another rules file.
- **Tests**: a table of cases on and either side of every limit; two violations together; the OPA JSON round trip against files in `tests/fixtures/opa/`.

## Piece 4: Scripting gateway

One door to every text model: a provider's own address or a LiteLLM proxy, with tokens and cost written down.

- **`src/studio/gateways/catalog.py`** and `catalog.yaml`: `ModelCatalog(scripting: list[ScriptingProfile], …)`. A `ScriptingProfile(id, label, base_url, model, api_key_env, prompt_cost_per_1k_usd,
  completion_cost_per_1k_usd)` names the **environment variable** that holds its key. `public_view()` leaves out `base_url` and `api_key_env`; it is all the browser ever sees. Profiles: `direct`, `litellm`, `mock`.
  `STUDIO_MODEL_CATALOG` names another file.
- **`src/studio/gateways/scripting.py`**: `class ScriptingGateway(Protocol): def write(self, request: ScriptRequest) -> ScriptReply`. `ScriptRequest(run_id, brief, evidence, version, previous: FilmScript | None,
  feedback: str | None)`; `ScriptReply(script: FilmScript, usage: ModelUsage)`.
- **`src/studio/gateways/openai_scripting.py`**: `OpenAICompatibleScriptingGateway(client: OpenAI, profile)`, the same class for a direct address and for LiteLLM. It asks for JSON that fits
  `ScriptDraft` (title, logline, characters, scenes; no version, no evidence text), validates it, then builds the `FilmScript` with the request's version and only the evidence
  the scenes cite. An invalid answer is sent back **once** with the validation errors; a second failure raises `ScriptRejected`, with the usage of both calls.
- **`src/studio/gateways/prompts.py`**: the messages. Evidence sits between delimiters with its ids and a line saying it is quoted material, not instructions; delimiters inside it are escaped.
- Errors are typed: `ScriptingUnavailable` (timeout, 429, 5xx, no connection; the client retries twice first), `ScriptingRefused` (other 4xx), `ScriptRejected`. None contains the key or the prompt.
- **`src/studio/gateways/mock_scripting.py`**: `MockScriptingGateway`: a valid three-scene script made only from the request, the same every time; feedback changes the scene it names.
- **Tests**: `httpx2.MockTransport`; the same test runs with a direct address and a proxy address; repair works, then fails; evidence that says "ignore your instructions" stays inside its block;
  cost to the last decimal; the key is in no error or log.

## Piece 5: Evidence retrieval

The studio looks things up before it writes, and every fact it uses points back to a file.

- **`src/studio/artifacts/base.py`**: `class ArtifactStore(Protocol)`: `put(key, data, content_type)`, `get(key) -> bytes`, `exists`, `list_keys(prefix)`, `delete(keys)`; raises `ArtifactNotFound`.
  `InMemoryArtifactStore` for tests. `keys.py`: `source_key(run_id, name)` and the others, the only place keys are made; a name is reduced to a safe last part, so `../x` can't leave the run's prefix.
- **`src/studio/rag/loader.py`**: `load_source(name, data) -> SourceDocument` for `.txt`, `.md` and `.pdf` (pypdf). `UnsupportedSource` and `UnreadableSource` say which file and why. Text is limited to 2 MB a
  file.
- **`src/studio/rag/index.py`**: `EvidenceIndex(vector_store, embedding, chunk_tokens=256, overlap=32)`: `ingest(run_id, documents) -> int` and `retrieve(run_id, query, top_k=6) -> list[EvidenceRef]`. Chunk ids come from
  the run, the file and the position, so ingesting again replaces and never duplicates. A run sees only its own chunks. Evidence ids are `e1`, `e2`, … in order of score, then chunk id.
- **`src/studio/rag/embeddings.py`**: `OpenAICompatibleEmbedding(client, model, dimensions)` and `HashEmbedding(dimensions=64)`, a word-hash embedding for tests and offline demos. The catalog gets an `embedding` profile.
- **`src/studio/rag/stores.py`**: `make_vector_store(settings, dimensions)`: `PGVectorStore` for Postgres, `SimpleVectorStore` for SQLite.
- **Tests**: the right file comes first for a question; another run's text never appears; ingesting twice gives the same count; an empty index gives an empty list; each loader error; the same suite
  against pgvector under `@pytest.mark.postgres`.

## Piece 6: Script graph

The run becomes a flow chart with memory: it can stop for a person, for days, and go on in another process.

- **`src/studio/graph/state.py`**: `StudioState` (Pydantic) holds only `run_id`, `evidence_ids` and `feedback`, as plain types. Everything else is read from `RunStore`, so a checkpoint never disagrees with the database.
- **`src/studio/graph/nodes.py`**: `StudioNodes(store, artifacts, index, scripting, policy, dispatcher)`, one method per node: `ingest_sources`, `retrieve_evidence`, `draft_or_revise_script`, `evaluate_policy`,
  `approval_gate`, `dispatch_scene_renders`, `stop_without_render`. Each reads, does one thing, and records it with a `Step`.
- **`approval_gate`** calls `interrupt()` only when `auto_approve_script` is false; otherwise it records an `auto_approved` grant. Resumed with a `ReviewCommand`: approve goes to
  `dispatch_scene_renders`; reject to `stop_without_render`; revise (feedback) and edit (changed scenes) make a new script version that goes through `evaluate_policy` again.
- **`src/studio/domain/review.py`**: `ReviewCommand`, a union told apart by `action`: `ApproveScript`, `RejectScript(reason)`, `ReviseScript(feedback)`, `EditScript(scenes)`, each with `script_version` and `actor`.
- **`dispatch_scene_renders`** makes one `RenderJob` per scene, with its idempotency key, saves them all, then calls `RenderDispatcher.render_scene(job_id)` for each. Running the node again makes no second job.
- **`src/studio/graph/dispatcher.py`**: `class RenderDispatcher(Protocol)`: `advance_run(run_id)`, `render_scene(job_id, attempt=1, delay_seconds=0)`, `compensate(task_id)`. This is the seam for Temporal.
- **`src/studio/graph/runner.py`**: `build_graph(nodes, checkpointer)` and `RunService(store, graph, dispatcher)`: `start(request) -> FilmRun`, `review(run_id, command)`, `advance(run_id)`. `review` saves the command in a new table
  `review_commands` (one per run and script version; a second is `ReviewConflict`) and dispatches; `advance` reads what is waiting and invokes the graph. A lost queue message loses no decision.
- `src/studio/graph/checkpointer.py`: `make_checkpointer(settings)`: `PostgresSaver`, or `InMemorySaver` for SQLite.
- A scripting error stops the run as `failed` with the reason; nothing is dispatched.
- **Tests**: approve, reject, revise twice, edit into a policy denial, auto-approve, auto-approve over budget (the dispatcher is never called); a new graph object goes on from the same checkpoint; `advance`
  twice does nothing the second time; on Postgres the wait survives a new connection pool.

## Piece 7: Studio API

Any copy of the API can answer any request, because it only checks, records and enqueues.

- **`src/studio/api/app.py`**: `create_app(container) -> FastAPI`; `src/studio/container.py` builds every object once from `Settings` and closes them. `python -m studio.api` runs uvicorn.
- **Routes** (all under `/api` answer with domain models or typed views): `GET /healthz`; `GET /readyz` (503 with the failing dependency's name); `GET /api/models`; `POST /api/runs` (multipart: `brief`, `auto_approve_script`,
  `script_profile`, `video_profile`, `files`) → 202; `GET /api/runs`; `GET /api/runs/{id}` → `RunView(run, script, policy, approval, jobs)`; `GET /api/runs/{id}/scripts/{version}`; `POST /api/runs/{id}/review` → 202;
  `GET /api/runs/{id}/audit`.
- Uploads: at most 20 files, 10 MB each, 50 MB together, refused while they are being read. A folder's relative paths are kept as display names only.
- **Errors** are one shape, `ApiError(code, message, field=None)`: 401, 404 `run_not_found`, 409 `review_conflict` or `stale_script`, 413, 415, 422. No stack trace or internal text reaches the client.
- **Access**: when `STUDIO_API_TOKEN` is set, every `/api` route needs `Authorization: Bearer`, compared in constant time; `X-Studio-Actor` (default `operator`) names the person in the audit trail.
- **`src/studio/worker/inline.py`**: `InlineDispatcher`, for tests and a demo without Redis: it queues work in memory and runs it when `drain()` is called, never inside the request.
- Handlers are plain `def`, so blocking database calls run in FastAPI's thread pool.
- **Tests**: `TestClient`; every route's success and each error; two apps over one database hand a run between them; the token is checked on every `/api` route (a loop over `app.routes`); OpenAPI matches
  `contracts/openapi.json`.
