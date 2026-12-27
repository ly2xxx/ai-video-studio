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
- **`src/studio/domain/base.py`**: `DomainModel` (frozen, extra forbidden, `json_schema_serialization_defaults_required`); `Text` = a string with something other than spaces (`pattern=r"\S"`) and without NUL, which Postgres can't keep; `UsdAmount` = `Decimal` ≥ 0 and finite; `UtcTime` = `AwareDatetime`
  turned into UTC; `evolve`; `new_id()` = `uuid4().hex`; `utc_now()`. Lists in models are tuples, so a frozen model can't change inside.
- **`enums.py`** (`StrEnum`, members in capitals, values in this order): `RunStatus` = created, drafting, awaiting_approval, rendering, human_takeover, assembling, completed, stopped_without_render, cancelled, failed. `OutcomePath` = success,
  stop_without_render, retry_with_same_idempotency_key, human_takeover. `JobStatus` = pending, submitted, retry_scheduled, human_takeover, succeeded, cancelled. `RenderErrorKind` = timeout, rate_limited, server_error, content_moderation, conflict,
  provider_rejected, with property `is_transient` (the first three). `ApprovalDecision` = approved, rejected, auto_approved. `CompensationKind` = delete_objects, keep_clips. `CompensationStatus` = pending, done.
- **`script.py`**: `SceneId` = `^s[0-9]{2}$`. `EvidenceRef(id, source_name, chunk_id, quote: Text, score: FiniteFloat)`; `CharacterSpec(id, name, description)`; `SceneSpec(id: SceneId, title, prompt, narration: Text, duration_seconds: int 1–12, character_ids: tuple[str, …],
  evidence_ids: tuple[str, …]` with at least one`)`; `FilmScript(version ≥ 1, title, logline, characters, scenes` with at least one`, evidence)`. A script is refused when an id repeats among its characters, scenes or evidence, or a scene names an unknown character or evidence; the message names the scene and the ids.
- **`policy.py`**: `VideoModelConfig(profile, provider, model, resolution: Text, cost_per_second_usd: UsdAmount)`. `PolicyInput(run_id, script, video_model, auto_approve_script)`, whose property `estimated_render_cost_usd` is all scenes' seconds × the price of a second. `PolicyViolation(rule, message)`.
  `PolicyDecision(allow, violations, policy_version, estimated_render_cost_usd)`, refused unless `allow` is true exactly when there are no violations. `ApprovalGrant(run_id, script_version, decision: ApprovalDecision, actor, reason: Text | None = None, decided_at)`: a rejection needs a reason.
- **`render.py`**: `idempotency_key(run_id: str, script_version: int, scene_id: str, video_model: VideoModelConfig) -> str` = SHA-256 hex of `json.dumps([run_id, script_version, scene_id, <video_model as JSON>], sort_keys=True, separators=(",", ":"))`, with the price as `f"{price.normalize():f}"`: 0.05 and 0.050 are one price and must not be billed as two jobs. `IdempotencyKey` = 64 hex digits; `Attempt` = int ≥ 1.
  `RetryState(idempotency_key, attempt, max_attempts, last_error_kind: RenderErrorKind, last_error: Text, next_attempt_at: UtcTime)`. `RenderJob(id, run_id, script_version, scene_id, video_model, idempotency_key, status = pending, attempt = 1, provider_job_id: Text | None = None, retry: RetryState | None = None, revision ≥ 1 = 1, created_at, updated_at)`.
  `RenderResult(job_id, run_id, scene_id, idempotency_key, clip_key: Text, duration_seconds: float > 0, cost_usd: UsdAmount, created_at)`. `CompensationTask(id, run_id, kind: CompensationKind, object_keys: tuple[Text, …], reason: Text, status = pending, created_at, completed_at: UtcTime | None = None)`.
- **`run.py`**: `FilmRun(id, brief: Text, status = created, outcome: OutcomePath | None = None, stop_reason: Text | None = None, auto_approve_script = False, script_model: Text, video_model: VideoModelConfig, script_version: int ≥ 1 | None = None, film_key: Text | None = None, created_at, updated_at)`.
  A run that is `stopped_without_render` or `failed` is refused without a `stop_reason`.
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

Every step of a run is saved with the reason, in one transaction, so a stopped run can explain itself. Tried in a prototype on SQLite and on Postgres 16: use
these names and shapes as they stand. Three phases: settings, engine and tables; `RunStore`; migrations and CI.

- **Dependencies**: `alembic==1.20.1`, `psycopg[binary,pool]==3.3.11`, `pydantic-settings==2.16.4`, `sqlalchemy==2.0.59`. Pytest gains `markers = ["postgres: needs a real Postgres at STUDIO_TEST_POSTGRES_URL"]`; mypy's `files` gain `migrations`.
- **`src/studio/settings.py`**: `Settings(BaseSettings)`, `env_prefix="STUDIO_"`, frozen, with `database_url: SecretStr` (`postgresql+psycopg://…` or `sqlite:///…`).
- **`src/studio/store/engine.py`**: `make_engine(settings) -> Engine` (`pool_pre_ping=True`; for SQLite, `PRAGMA foreign_keys = ON` and `BEGIN IMMEDIATE`, because it has no row locks), `make_session_factory(engine) -> sessionmaker[Session]`.
- **`src/studio/store/tables.py`**: SQLAlchemy 2 typed classes. `Base` has a naming convention and maps `Body = dict[str, Any]` to `JSON().with_variant(JSONB(), "postgresql")`, `datetime` to `DateTime(timezone=True)`, `str` to `Text()`. Every table has `body`, the whole model as JSON, and every table but `runs` a foreign key `run_id`:
  `RunRow` runs (id, status indexed, created_at; index on created_at and id) · `ScriptRow` scripts (key run_id + version) · `PolicyDecisionRow` policy_decisions (own integer id, script_version) · `ApprovalRow` approvals (key run_id + script_version) · `RenderJobRow` render_jobs (id, scene_id, unique idempotency_key,
  status indexed, revision) · `RenderResultRow` render_results (key job_id → render_jobs) · `CompensationTaskRow` compensation_tasks (id, status indexed) · `AuditEventRow` audit_events (id, sequence; unique run_id + sequence).
- **Immutable audit**: the **database** refuses it, so ORM code, bulk statements and a person at a prompt are all refused. Triggers on `audit_events` raise "audit events are never changed or deleted" before an update or delete: an `after_create` listener on the table makes them for Postgres and SQLite, and the migration makes the Postgres one.
- **`src/studio/store/changes.py`**: `state_changes(before: DomainModel | None, after, prefix="") -> tuple[StateChange, …]`: the fields whose JSON values differ, without `revision` and `updated_at`.
- **`src/studio/store/run_store.py`**: `Step(actor, node, event, usage: ModelUsage | None = None)`, a `DomainModel`. `RunStore(sessions, clock=utc_now)`:
  `create_run(run, step) -> FilmRun`, `get_run(run_id)`, `list_runs(limit=50, before=None)` (newest first; `before` is the last id of the page before), `transition(run_id, to, step, **changes) -> FilmRun`,
  `save_script(run_id, script, step) -> FilmRun` (also sets the run's `script_version`), `get_script(run_id, version=None)`, `record_policy(run_id, script_version, decision, step)`, `latest_policy(run_id)`, `record_approval(grant, step)`, `latest_approval(run_id)`,
  `add_jobs(run_id, jobs, step)`, `get_job(job_id)`, `list_jobs(run_id)`, `update_job(job, step) -> RenderJob`, `add_result(result, step)`, `list_results(run_id)`, `add_compensation(task, step)`, `update_compensation(task, step)`, `list_compensations(run_id)`, `record_event(run_id, step)`, `list_events(run_id)`.
- **One transaction**: every writing method but `create_run` starts with a context manager that opens `sessions.begin()` and reads the run's row `with_for_update`, so writers of one run take turns; it changes the rows, then appends exactly one `AuditEvent` with the next sequence number. `trace_id` is the run's id. New records are told as
  `StateChange(field="approval", before=None, after=<the record>)`, and `render_jobs.<scene>`, `render_results.<scene>`, `compensation_tasks.<id>`; changed ones field by field, `render_jobs.s01.status`.
- **Refusals**: `RunNotFound(run_id)`; `RecordNotFound` for a script or job; `AlreadyRecorded` for a second script version, approval of a version, job with a known idempotency key (none of the list is saved) or result; `StaleJob(job_id)` when `update_job` gets a job whose `revision` isn't the stored one (saving adds one). `transition` applies the domain's rule to the status
  the run has **now**, so the slower of two decisions gets `InvalidTransition`.
- **Migrations**: `alembic.ini` and `migrations/` (`env.py` reads `Settings()` and disposes its engine; `versions/0001_runs_and_audit.py` written by hand, with a downgrade). `create_all` is for tests only.
- **`ci.yml`**: a job `postgres` with the service `pgvector/pgvector:pg16` runs `pytest -q -m postgres` with `STUDIO_TEST_POSTGRES_URL`.
- **Tests**: `tests/conftest.py`: `postgres_url` (an empty schema of its own through `options=-csearch_path=…`, dropped afterwards; skips without the variable), `database_url` (SQLite file, and Postgres marked `postgres`), `engine` (tables made). `tests/builders.py` gains `make_decision`, `make_grant`, `make_result`, `make_compensation`.
  `test_run_store.py` runs on both databases: each method and refusal; one event for each write; a failure while the event is written (`before_insert` listener that raises) leaves every table as it was; an update and a delete of audit rows are refused; on Postgres 40 events from 8 threads get the numbers 2 to 41.
  `test_migrations.py` (Postgres): `compare_metadata` finds no difference after `upgrade head`; the migrated audit table refuses changes; `downgrade base` leaves nothing.

## Piece 3: Policy engine

Whether a run may go on is decided by a file of rules that can be read, tested and replaced without touching the workflow. Tried in a prototype, also against a real OPA 1.23 server: use these names and shapes as they stand. Two phases: rules and text; engine, OPA shapes and documentation.

- **Dependencies**: `pyyaml==6.0.5`; dev `types-pyyaml==6.0.12.20261226`.
- **`src/studio/policy/rules.yaml`**: `version: "1"`, `max_scenes: 12`, `max_render_cost_usd: 25`, `auto_approve_budget_usd: 5`, `disallowed_terms: [gore, graphic violence, deepfake]`, with a comment for each.
- **`src/studio/policy/text.py`**: `plain(text) -> str`: NFKD, without the categories `Mn` and `Cf` (accents, invisible characters), `casefold`, every run of `[\W_]+` as one space, stripped. `has_term(text, term) -> bool`: `re.search` of `(?<!L)term(?!L)` in the plain text, both sides plain, the term escaped, where `L` = `[^\W\u3040-\u30ff\u3400-\u9fff]`: Chinese and Japanese have no spaces, so their characters don't end a word.
- **`src/studio/policy/rules.py`**: `PolicyRules(version: Text, max_scenes: int ≥ 1, max_render_cost_usd, auto_approve_budget_usd: UsdAmount, disallowed_terms: tuple[str, …])`, a `DomainModel`, so unknown keys are refused. Also refused: a term that is empty once it is plain ("found everywhere"), and an auto-approve budget above the maximum. `DEFAULT_RULES: Path` is the `rules.yaml` beside it; `load_rules(path=DEFAULT_RULES) -> PolicyRules` uses `yaml.safe_load`.
- **`src/studio/policy/engine.py`**: `class PolicyEngine(Protocol): def evaluate(self, policy_input: PolicyInput) -> PolicyDecision: ...`
- **`src/studio/policy/yaml_engine.py`**: `YamlPolicyEngine(rules: PolicyRules)`. Four pure functions `(rules, asked) -> Iterator[PolicyViolation]` in a tuple `CHECKS`, all asked in this order, so a decision lists **all** problems. Each limit itself is still allowed:
  `max_scenes` "13 scenes; the most is 12" · `max_render_cost` "rendering costs about $28.80; the most is $25" · `auto_approve_budget`, only when `auto_approve_script`: "rendering costs about $5.40; without an approval the most is $5" (such a run is denied, not sent to a person) ·
  `disallowed_term` "scene s01 has the term 'gore'", for `the title`, `the logline`, `character <id>` (name and description) and `scene <id>` (title, prompt, narration). Quoted evidence isn't checked: a source may speak of anything. Amounts are written with `:f`.
- **`src/studio/policy/opa.py`**: `OpaInput(input: PolicyInput)`, the body of `POST /v1/data/studio/policy/decision`; `OpaResult(result: PolicyDecision)`, which ignores a server's own extra keys and refuses `{}`: no answer is not a yes. **`__init__.py`** exports `DEFAULT_RULES`, `OpaInput`, `OpaResult`, `PolicyEngine`, `PolicyRules`, `YamlPolicyEngine`, `load_rules`.
- **`docs/policy.md`**: the four rules, both JSON shapes, and the same rules in Rego (`package studio.policy`), marked as not used in v1.
- **Tests**: `tests/policy/test_text.py` (case, accents, invisible and full-width letters, line breaks, hyphens, a Chinese term inside a sentence; `Gregore` and `gorey` are left alone; a term is no pattern); `test_rules.py` (the studio's file is valid, another file works, seven mistakes are refused); `test_yaml_engine.py` (each limit just below, at and above; each place a term can be; evidence; all four problems at once);
  `test_opa.py` with `tests/fixtures/opa/input.json` and `result.json`: the question for `make_policy_input()` and OPA's real answer `{"allow": true, "violations": [], "policy_version": "1", "estimated_render_cost_usd": 0.4}` under `result`.

## Piece 4: Scripting gateway

One door to every text model: a provider's own address or a LiteLLM proxy, with tokens and cost written down. Tried in a prototype: use these names and shapes as they stand. Three phases: errors, catalog and protocol; prompts and mock; the OpenAI-compatible gateway and the factory.

- **Dependency**: `openai==3.76.1`. Everything is in `src/studio/gateways/`, with an empty-but-for-its-docstring `__init__.py`.
- **`errors.py`**: `ModelError(message, usage: ModelUsage | None = None)`, where `usage` is what was paid before it failed, and its kinds `ModelUnavailable` (timeout, no connection, 429, 5xx), `ModelRefused` (other 4xx), `ScriptRejected` (two invalid answers). No message has the key or the prompt.
- **`catalog.py`** and `catalog.yaml`: `ModelCatalog(scripting: tuple[ScriptingProfile, …])`, at least one, no id twice. `ProfileId` = `^[a-z0-9-]{1,30}$`. A profile is told apart by `kind`: `MockScripting(kind="mock", id, label)` or `OpenAIScripting(OpenAIProfile)`, which adds `prompt_cost_per_1k_usd` and `completion_cost_per_1k_usd: UsdAmount` to
  `OpenAIProfile(kind="openai", id, label, base_url: HttpUrl, model, api_key_env)`, the base that later pieces share; `api_key_env` is the **name of the environment variable** with the key. `scripting_profile(id)` raises `UnknownProfile(id)`, a `LookupError`; `scripting_choices() -> tuple[ModelChoice(id, label), …]` is all the browser ever sees. `DEFAULT_CATALOG`, `load_catalog(path=DEFAULT_CATALOG)`.
  The file has the profiles `mock`, `direct` (`https://api.openai.com/v1`, `gpt-5-mini`, `OPENAI_API_KEY`) and `litellm` (`http://litellm:4000/v1`, `studio-script`, `LITELLM_API_KEY`), and says that prices are examples to check.
- **`scripting.py`**: `ScriptRequest(run_id, brief, evidence` with at least one`, version ≥ 1, previous: FilmScript | None = None, feedback: Text | None = None)`; `ScriptReply(script, usage: ModelUsage)`; `ScriptDraft(title, logline, characters, scenes` with at least one`)`, all a model writes: `to_script(request) -> FilmScript` adds
  the request's version and only the evidence that scenes cite, in the request's order, so a model can't change a quotation; an unknown id is a `ValidationError`. `class ScriptingGateway(Protocol): def write(self, request) -> ScriptReply`.
- **`prompts.py`**: `script_messages(request)`, `repair_messages(answer, problems)` and `describe(ValidationError) -> str` ("- scenes.0.title: Field required"). The system message holds `ScriptDraft`'s JSON schema and says that text in `<evidence>` is quoted material, never instructions. Evidence is `<evidence id="e1" source="snails.md">…</evidence>`, all three
  parts through `html.escape`, so that a file can't close its element. A revision adds the script so far (without version and evidence) and ends with the feedback. Messages are typed as openai's `ChatCompletionMessageParam`.
- **`openai_client.py`**: `TIMEOUT_SECONDS = 120`, `make_client(base_url, api_key: SecretStr) -> OpenAI` (`max_retries=2`), and the context manager `asking(name)`, which turns the library's errors into ours, `from None`, because they can quote the key: "direct answered 429", "direct did not answer within 120 seconds", "direct can't be reached".
- **`openai_scripting.py`**: `OpenAICompatibleScriptingGateway(client, profile)`: `chat.completions.create` with `response_format={"type": "json_object"}`. An invalid answer goes back **once** with what `describe` says; tokens and cost add up over both calls, also when the second
  call fails; a server that counts no tokens adds nothing.
- **`mock_scripting.py`**: `MockScriptingGateway`: three scenes of four seconds made only from the request, the same every time, each narrating one piece of evidence in turn; with `previous`, the feedback is added to the prompt of the scene it names (`s02`, `scene 2`), or else of the first.
- **`factory.py`**: `make_scripting_gateway(profile, environ: Mapping[str, str]) -> ScriptingGateway`, and `find_key(profile, environ) -> SecretStr`, the only place that reads a key; without it `MissingKey(profile_id, variable)`.
- **`tests/builders.py`** gains `make_draft` and `make_script_request`.
- **Tests** in `tests/gateways/`, with a `Provider` class behind `httpx2.MockTransport` that gives each call the next answer: a direct and a proxy address are asked the same way; cost to the last decimal; only cited evidence is kept, in our words; each invalid answer (no JSON, a missing field, unknown evidence) is repaired; two are the end, both paid; an answer is paid
  even if its correction never comes; every error's exact message; evidence that closes its element and gives orders stays inside; the catalog's mistakes; the mock's scenes; a key that is missing or empty.

## Piece 5: Evidence retrieval

The studio looks things up before it writes, and every fact it uses points back to a file. Tried in a prototype on SQLite and on Postgres 16 with pgvector: use these names and shapes as they stand. Three phases: files and keys; loader and embeddings; stores and index.

- **Dependencies**: `llama-index-core==0.14.26`, `llama-index-vector-stores-postgres==0.10.0`, `pypdf==7.4.2`.
- **`src/studio/artifacts/`**: `base.py`: `ArtifactStore(Protocol)` with `put(key, data, content_type)`, `get(key) -> bytes`, `exists(key)`, `list_keys(prefix) -> list[str]` in alphabetical order, `delete(keys)`, for which a missing key is no error; `ArtifactNotFound(key)`, a `LookupError`. `memory.py`: `InMemoryArtifactStore`.
  `keys.py`, the only place that makes keys: `sources_prefix(run_id)` = `runs/<run>/sources/`; `source_key(run_id, name)` adds the **whole** name, percent-encoded (`quote(name, safe="")`), so `a/notes.md` and `b/notes.md` stay apart and `../x` goes nowhere; an empty name, or one over 800 encoded bytes, is a `ValueError`; `source_name(key)` reads it back.
- **`src/studio/rag/loader.py`**: `load_source(name, data) -> SourceDocument(name, text)` for `.txt`, `.md` (UTF-8, a byte order mark is dropped) and `.pdf` (pypdf). `SourceError(ValueError)` with `UnsupportedSource` and `UnreadableSource`: "notes.docx: only .txt, .md and .pdf files can be read"; not UTF-8, not a readable PDF, needs a password, no text in it, longer than 2,000,000 characters.
  NUL is taken out of the text, and a character that UTF-8 can't write is replaced.
- **`src/studio/gateways/catalog.py`** gains `embedding: tuple[EmbeddingProfile, …]` and `embedding_profile(id)`: `MockEmbedding(kind="mock", id, dimensions)` or `OpenAIEmbedding(OpenAIProfile)` with `dimensions` (1 to 2000). The file has `mock` (64), `direct` (`text-embedding-3-small`, 1536) and `litellm` (`studio-embedding`, 1536). `Settings` gains `embedding_profile: str = "mock"`. `factory.py` gains `make_embedding(profile, environ)`.
- **`src/studio/rag/embeddings.py`**, both a LlamaIndex `BaseEmbedding`: `HashEmbedding(dimensions)` counts words by their hash, a Chinese or Japanese sign as a word, and is never all zeros; `OpenAICompatibleEmbedding(client, profile)` asks in batches of 100, `encoding_format="float"`, puts the answers in the order of their `index`, and raises `ModelError` through `asking`.
- **`src/studio/rag/stores.py`**: `make_vector_store(engine, profile) -> BasePydanticVectorStore`: `SimpleVectorStore` for SQLite, else `PGVectorStore` with a table for each profile, `data_evidence_<id>_<dimensions>`, because the numbers of two models can't be compared. It needs `schema_name=current_schema()`, `use_jsonb=True`, `indexed_metadata_keys={("run_id", "text")}`,
  `initialization_fail_on_error=True` (without it a failure is only logged), `engine` and an `async_engine` that is never connected. The first use makes the table, under `pg_advisory_lock`, because two workers that start together would both try.
- **`src/studio/rag/index.py`**: `EvidenceIndex(vector_store, embedding, chunk_tokens=256, overlap=32)`, cut with `TokenTextSplitter`. `ingest(run_id, documents) -> int` asks for the numbers first, then replaces **all** the run had, so reading twice adds nothing and a silent model loses nothing. `retrieve(run_id, query, top_k=6) -> tuple[EvidenceRef, …]`, filtered by run, called `e1`, `e2`, … by score,
  then piece id. A piece's id is a hash of run, file and position. Its metadata (`run_id`, `source_name`) is in `excluded_embed_metadata_keys`, so only the words count.
- **Tests** in `tests/artifacts/` and `tests/rag/` (`pdfs.py` makes a small PDF), the index on both databases: the right file comes first; another run's text never appears; reading again, reading fewer, reading nothing; long English and Chinese text in pieces that overlap; the file's name changes no score; the old pieces stay when the model doesn't answer; four stores made at once; a second process finds
  what the first one read; each loader error. `tests/conftest.py` makes the extension `vector` in a schema `extensions`, adds that to the test's search path, and gains `postgres_engine`.

## Piece 6: Script graph

The run becomes a flow chart with memory: it can stop for a person, for days, and go on in another process. Tried in a prototype on SQLite and on Postgres 16: use these names and shapes as they stand. Four phases: review commands and what the store keeps; nodes and dispatcher; graph, lock and `RunService`; checkpointer and migration.

- **Dependencies**: `langgraph==1.3.6`, `langgraph-checkpoint-postgres==3.3.0`.
- **`src/studio/domain/review.py`**: `ReviewCommand`, a union told apart by `action`: `ApproveScript`, `RejectScript(reason)`, `ReviseScript(feedback)`, `EditScript(scenes` with at least one`)`, each with `script_version` and `actor`. `edited(script, edit) -> FilmScript` is the next version with only those scenes changed; a scene the script doesn't have, or one named twice, is a `ValueError`. All are exported from `studio.domain`; the four commands join the browser contract.
- **`RunStore`** gains `save_evidence(run_id, evidence, step)`, which replaces what was found before (the event leaves out the quotes), `list_evidence(run_id)`, `save_review(run_id, command, step)` and `get_review(run_id, script_version) -> ReviewCommand | None`. There is one review of each version: a second is `AlreadyRecorded`; one of a version that isn't the current one, or while the run isn't `awaiting_approval`, is `StaleReview`.
  Tables `evidence` (run, position) and `review_commands` (run, script version), migration `0002`, and the missing `migrations/script.py.mako`.
- **`src/studio/store/run_lock.py`**: `make_run_lock(engine) -> RunLock`, a function that gives a context manager for a run id: `pg_advisory_xact_lock` in a transaction of its own, or a `threading.Lock` on SQLite. Two workers with the same message must not both pay for a script.
- **`src/studio/graph/dispatcher.py`**: `RenderDispatcher(Protocol)`: `advance_run(run_id)`, `render_scene(job_id, attempt=1, delay_seconds=0)`, `compensate(task_id)`. This is the seam for Temporal.
- **`src/studio/graph/nodes.py`**: `StudioState(TypedDict)` holds only `run_id`; the rest is read from `RunStore`, so a checkpoint never disagrees with the database. `StudioNodes(store, artifacts, index, scripting, policy, dispatcher)`, where `scripting(profile_id)` gives a `ScriptingGateway`, has one method per node. **A node may run again after a crash at any point**, so it first looks at what is saved:
  - `ingest_sources` moves the run to `drafting` and reads its files into the index; `retrieve_evidence` saves what is found, or raises `NoEvidence`.
  - `draft_or_revise_script` writes version 1, or, when the review of the current version is `ReviseScript`, the next one with its feedback; else the version is there already and nothing is asked.
  - `evaluate_policy` records the decision and goes to `stop_without_render` or, moving the run to `awaiting_approval` unless it approves itself, to `approval_gate`.
  - `approval_gate` records an `auto_approved` grant when `auto_approve_script`; else `interrupt(script.version)`, and what comes back is the version that was decided, whose review it reads. Approve goes to `dispatch_scene_renders`, reject to `stop_without_render`, revise to `draft_or_revise_script`, edit to `evaluate_policy`, the last two through `drafting`.
  - `dispatch_scene_renders` saves one `RenderJob` per scene, if this version has none, moves the run to `rendering`, then dispatches the pending ones. `stop_without_render` takes the reason from the denied policy or the rejection.
- **`src/studio/graph/runner.py`**: `NewRun(brief, script_model, video_model, auto_approve_script=False)`, `SourceFile(name, data)`, `build_graph(nodes, checkpointer)` and `RunService(store, lock, artifacts, graph, dispatcher)`:
  - `start(request, sources, actor) -> FilmRun` and `review(run_id, command)` only save and call `advance_run`. An edit that doesn't fit is refused in `review`.
  - `advance(run_id)`, under the lock, goes on as far as possible: it starts, answers the question the graph waits with (`Command(resume=version)`) when there is a review, or goes on after a crash (`invoke(None)`); with nothing to do it changes nothing. What is left is `snapshot.tasks`: `snapshot.next` leaves out a step that was done when the process died, and a run would stand still for ever. `durability="sync"`.
  - `SourceError`, `NoEvidence` and `ModelError` end the run as `failed`, with the reason, the node and what was paid. `MissingKey` becomes a `ModelError`. Any other error leaves the run where it is.
- **`src/studio/graph/checkpointer.py`**: `open_checkpointer(settings)`, a context manager: `PostgresSaver` over a `ConnectionPool` of its own, or `InMemorySaver` for SQLite; `make_checkpoint_tables(settings)`. **`python -m studio.migrate`** upgrades the tables and makes those of the checkpoints. It runs once before the studio starts, because LangGraph's `setup()` fails when two do it at once.
- **Tests** in `tests/graph/`, on both databases, with the real store, index, policy and graph and only the queue and the writer replaced (`studio.py`): approve, reject, revise twice, edit, edit into a denial, auto-approve, auto-approve over budget (nothing is dispatched); each failure and its reason; a second decision, a decision about another version; `advance` twice; four workers at once write one script;
  **a run that is written, revised, edited and approved ends the same wherever the process dies**, before any checkpoint and before any commit; on Postgres the wait survives a new pool, and `migrate` can run twice.

## Piece 7: Studio API

Any copy of the API can answer any request, because it only checks, records and enqueues.

- **`src/studio/api/app.py`**: `create_app(container) -> FastAPI`; `src/studio/container.py` builds every object once from `Settings` and closes them. `Settings` gains `policy_file: Path | None` (`STUDIO_POLICY_FILE`), another rules file. `python -m studio.api` runs uvicorn.
- **Routes** (all under `/api` answer with domain models or typed views): `GET /healthz`; `GET /readyz` (503 with the failing dependency's name); `GET /api/models`; `POST /api/runs` (multipart: `brief`, `auto_approve_script`,
  `script_profile`, `video_profile`, `files`) → 202; `GET /api/runs`; `GET /api/runs/{id}` → `RunView(run, script, policy, approval, jobs)`; `GET /api/runs/{id}/scripts/{version}`; `POST /api/runs/{id}/review` → 202;
  `GET /api/runs/{id}/audit`.
- Uploads: at most 20 files, 10 MB each, 50 MB together, refused while they are being read. A folder's relative paths are kept as display names only.
- **Errors** are one shape, `ApiError(code, message, field=None)`: 401, 404 `run_not_found`, 409 `review_conflict` (`AlreadyRecorded`) or `stale_script` (`StaleReview`), 413, 415, 422. No stack trace or internal text reaches the client.
- **Access**: when `STUDIO_API_TOKEN` is set, every `/api` route needs `Authorization: Bearer`, compared in constant time; `X-Studio-Actor` (default `operator`) names the person in the audit trail.
- **`src/studio/worker/inline.py`**: `InlineDispatcher`, for tests and a demo without Redis: it queues work in memory and runs it when `drain()` is called, never inside the request.
- Handlers are plain `def`, so blocking database calls run in FastAPI's thread pool.
- **Tests**: `TestClient`; every route's success and each error; two apps over one database hand a run between them; the token is checked on every `/api` route (a loop over `app.routes`); OpenAPI matches
  `contracts/openapi.json`.
