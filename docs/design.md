# AI Video Studio: an AgentOS you can read

A small film studio run by an agent. You give it documents and a brief; it finds evidence, writes a
script, asks for approval, renders each scene and joins the film. The film is the excuse. The subject is
the **AgentOS** around the model: typed state, a workflow that can wait for days, policy outside the code,
retries that don't pay twice, and a record of why every run stopped.

It is a teaching project. It is built in 16 pieces, one idea each, in order. Each piece is one pull request that
leaves the repository working, and each has a short film in `films/`. Extend what earlier pieces merged; never redesign it.

## The lifecycle

```text
ingest_sources → retrieve_evidence → draft_or_revise_script → evaluate_policy → approval_gate
      → dispatch_scene_renders → [scenes render in the worker] → assemble_film → finalize
```

| What happens | Path | What is kept |
| :-- | :-- | :-- |
| Policy or a person says no | `stop_without_render` | `PolicyDecision` or `ApprovalGrant` with the reason; no call to the video provider |
| The script or embedding model is out | none yet; after half an hour the run is `failed` | one `AuditEvent`, `model_unavailable`, per try, with what it cost |
| The provider is busy or can't be reached | `retry_with_same_idempotency_key` | `RetryState`: attempt, last error and the unchanged key |
| The answer to an order is lost | the same when the provider keeps the key, else `human_takeover` | what is known: the clip may be ordered and paid already |
| Moderation block | `human_takeover` | finished clips stay; the scene waits for a new prompt or model |
| Conflict or refusal, or the provider is still out after all tries | `human_takeover` | finished clips stay; the scene can go on as it is, or changed |
| Everything worked | `success` | the film, and one `AuditEvent` per step |

A cancelled or partly failed run also leaves a `CompensationTask`: what to clean up, or which clips can be used again.

```text
browser → frontend (Nginx) → api (stateless) → Postgres + pgvector   runs, audit, checkpoints, vectors
                                  │ enqueue   → Redis (Arq)
                                  ▼
                               worker → LangGraph → ScriptingGateway → LiteLLM or a provider
                                      → RenderService → VideoGateway → LiteLLM or a provider
                                      → FFmpeg in scratch space → ArtifactStore (Garage or S3)
```

## The pieces

| Phase | Piece | The idea |
| :-- | :-- | :-- |
| [1](phase-1.md) | 1 Typed domain objects | Pydantic: text becomes objects that can be checked |
| | 2 Run store and audit trail | State and its history change in one transaction |
| | 3 Policy engine | "May we?" is data, not an `if` in the workflow |
| | 4 Scripting gateway | One door to every model, with the cost written down |
| | 5 Evidence retrieval | LlamaIndex and pgvector: find first, then write |
| | 6 Script graph | LangGraph: a flow chart with memory that can wait |
| | 7 Studio API | Stateless HTTP that records intent and returns |
| [2](phase-2.md) | 8 Artifact store | One S3 interface for a laptop and AWS |
| | 9 Video gateway | Submit, poll, fetch, and one key per paid job |
| | 10 Render worker | Arq: work that outlives the request |
| | 11 Film assembly and takeover | Failure is a state with a next step |
| | 12 Traces and evals | OpenTelemetry: evidence of what the agent did |
| [3](phase-3.md) | 13 Web app | Three screens over the same typed state |
| | 14 Compose and end-to-end tests | The whole system from one command |
| [4](phase-4.md) | 15 Terraform | The smallest EKS that can be destroyed cleanly |
| | 16 Helm, CI and the runbook | Shipping the app apart from its infrastructure |

## Rules for every piece

- **Layout**: Python 3.12 package `studio` in `src/studio/`, tests in `tests/`, web app in `frontend/` (npm workspace of the root
  `package.json`). `domain/` imports nothing from the rest. `store/`, `policy/`, `rag/`, `gateways/` and `artifacts/` import
  only `domain/`. `graph/` and `worker/` use those through protocols. `api/` is outermost.
- **Typed objects at every boundary**: functions pass Pydantic models, never dicts or JSON text. Domain models extend
  `DomainModel` (frozen, extra fields forbidden). Change one with `evolve(model, **changes)`, which validates again;
  never `model_copy(update=...)`, which doesn't. Money is `Decimal`. Times are timezone-aware UTC.
- **State changes go through `RunStore`**, which writes the change and its `AuditEvent` in one transaction. Nothing else
  writes those tables. Audit events are never updated or deleted.
- **Failures are values first**: an expected failure becomes a stored state, then the function returns. Exceptions are for
  bugs and broken infrastructure. Catch only named exceptions; never `except Exception` without re-raising, except once at a
  worker job's outermost edge, where it records the failure.
- **Dependencies come in through constructors**, typed as protocols. No module-level clients, sessions or settings, and no
  work at import time. `studio/settings.py` (pydantic-settings, read once) is the only reader of environment variables.
- **Secrets** are `SecretStr`, come only from the environment, and never reach logs, audit events, spans, the database,
  the browser or an error message.
- **Untrusted text**: uploaded documents and model output are data. Evidence goes into prompts inside a delimited block that
  says so; file names are never used as paths; model output is used only after Pydantic accepts it.
- **HTTP handlers** validate, record and enqueue. They never call a model, render or run FFmpeg.
- **Tests**: pytest and Vitest, deterministic and offline: no network, keys, AWS, Docker, or real sleeping (inject a clock).
  Use the mock gateways and SQLite; never patch `studio` internals. Tests that need real Postgres are marked
  `@pytest.mark.postgres`, use `STUDIO_TEST_POSTGRES_URL`, skip without it and run in `ci.yml`. Test behaviour and
  failure paths, not getters. Files are `tests/<package>/test_<module>.py`; every test folder has an `__init__.py`, and
  valid objects come from `tests/builders.py`. No test repeats what a file holds today (a version, a workflow's text, a list
  of names): it fails on every good change and finds no mistake. A test of a file checks a rule that must always hold.
- **Quality gates**: `ruff check .`, `ruff format --check .` and `mypy` (strict for `src/studio`) pass with no blanket ignores.
  Functions stay short, names say what they mean, comments say why. No dead code, no unused options, no `# type: ignore`
  without its code and a reason.
- **Dependencies** are pinned exactly in `pyproject.toml` and `package.json`; `uv.lock` and `package-lock.json` change with
  them. Add a dependency in the piece that first uses it.
- **Never in scope (v1)**: an OPA sidecar, a Temporal cluster, an MCP server, Terraform-managed RDS or ElastiCache, user
  accounts. Their seams are in "Extension points".

## Facts the plan must not guess

Tried on 2026-12-27 with Python 3.12 and these exact versions, unless a file is named.

- **Pins**: pydantic 2.14.4, pydantic-settings 2.16.4, sqlalchemy 2.0.59, alembic 1.20.1, `psycopg[binary,pool]`
  3.3.11, pyyaml 6.0.5, openai 3.76.1, llama-index-core 0.14.26, llama-index-vector-stores-postgres 0.10.0, langgraph 1.3.6,
  langgraph-checkpoint-postgres 3.3.0, fastapi 0.168.5, uvicorn 0.58.0, python-multipart 0.0.37, pypdf 7.4.2, boto3 1.45.8, arq 0.28.0
  (needs redis 5.3.1), opentelemetry-sdk and opentelemetry-exporter-otlp-proto-http 1.46.2. Dev: pytest 9.2.0,
  `moto[s3]` 5.2.7, ruff 0.17.8, mypy 2.5.0, imageio-ffmpeg 0.8.2. npm: typescript 7.1.2, vite 8.4.6, vitest 5.1.2, react 19.3.1.
- **openai 3.x uses `httpx2`, not `httpx`**: tests pass `OpenAI(..., http_client=httpx2.Client(transport=httpx2.MockTransport(handler)))`
  and `max_retries=0`. `client.videos` is deprecated and Sora's API is gone:
  piece 9 asks LiteLLM's routes over plain HTTP. A server that isn't an OpenAI API gives a `str` or an answer without its parts, and no error: check with `expect`.
- **LlamaIndex**: `SentenceSplitter` fails under uv's hard-linked installs (nltk refuses linked files). Use
  `TokenTextSplitter`, which works offline. `VectorStoreIndex(nodes, storage_context=..., embed_model=...)` and
  `VectorStoreIndex.from_vector_store(store, embed_model=...)`; filter with `MetadataFilters([MetadataFilter(key=, value=)])`.
  A custom embedding subclasses `BaseEmbedding` and defines `_get_query_embedding`, `_aget_query_embedding`, `_get_text_embedding`.
  `PGVectorStore.from_params(connection_string="postgresql+psycopg://…", async_connection_string="postgresql+asyncpg://…",
  table_name=, embed_dim=, use_jsonb=True)` creates table `data_<table_name>` and the extension.
- **LangGraph**: a node that calls `interrupt(value)` runs again from its start when resumed with `Command(resume=…)`, so
  nothing before `interrupt` may have side effects. `compile(checkpointer=, interrupt_before=["assemble_film"])` pauses there without
  `interrupt()`; `invoke(None, config)` continues. `get_state(config).next` names the waiting node and is `()` at the end.
  `config = {"configurable": {"thread_id": run_id}}`. A node returning `Command(goto=…)` needs `destinations=(…)` in `add_node`.
- **Checkpoints**: only plain types may go in graph state. Custom classes print "Deserializing unregistered type" and will be
  refused. `PostgresSaver(ConnectionPool(url, kwargs={"autocommit": True, "row_factory": dict_row, "prepare_threshold": 0}))`,
  then `.setup()`, which can run twice, but never two at once. Offline: `langgraph.checkpoint.memory.InMemorySaver`.
- **Arq**: `enqueue_job(name, …, _job_id=, _defer_by=)` returns `None` when that id is queued, running or **finished within
  `keep_result`**, so a retry needs a new id (`render:<job>:<attempt>`). A worker stopped mid-job leaves the job in the queue and it runs
  again. `Worker(functions, redis_settings=, burst=True, handle_signals=False)` suits tests.
- **Pipeline**: verification runs `uv sync --locked` and `npm ci`, then `python -m pytest -q && npm test`. Runners have no FFmpeg:
  tests use the dev dependency `imageio-ffmpeg` (`imageio_ffmpeg.get_ffmpeg_exe()`).

## Done

- **Piece 1** (`src/studio/domain/`): every model, enum and rule of the studio, exported from `studio.domain`; `tests/builders.py` makes a valid one of each (`make_run`, `make_script`, `make_job`, …). `contracts/domain.schema.json` is the
  contract with the browser, and `frontend/src/domain.ts` holds its lists of values, checked by `npm test`. CI has the jobs `python` and `web`.
- **Piece 2** (`src/studio/settings.py`, `src/studio/store/`): `Settings.database_url`; `make_engine`, `make_session_factory` and `Base` from `studio.store`; `RunStore`, `Step` and the refusals `RunNotFound`, `RecordNotFound`, `AlreadyRecorded`, `StaleJob` from `studio.store.run_store`. Lists are given as
  tuples. The database itself refuses to change or empty `audit_events`. `migrations/` has `0001`; `script.py.mako` is still missing. `tests/conftest.py` has the fixtures `postgres_url`, `database_url` and `engine`; `tests/builders.py` gained `make_decision`, `make_grant` and `make_compensation`. CI has the job `postgres`.
- **Piece 3** (`src/studio/policy/`): `PolicyEngine`, `YamlPolicyEngine(rules)`, `PolicyRules`, `load_rules(path=DEFAULT_RULES)`, `OpaInput` and `OpaResult`, exported from `studio.policy`; `plain` and `has_term` in `studio.policy.text`. `tests/builders.py` has `make_policy_input` and `make_video_model`.
- **Piece 4** (`src/studio/gateways/`): `load_catalog`, `ModelCatalog` with `scripting_profile(id)` and `scripting_choices()`, `ModelChoice`, `UnknownProfile`, `OpenAIProfile`; `ScriptingGateway`, `ScriptRequest`, `ScriptReply`, `ScriptDraft`; `ModelError(message, usage=None)` with `ModelUnavailable`, `ModelRefused`, `ScriptRejected`;
  `make_client`, `asking(name)` and `expect(kind, answer, name)`, which refuses an answer that isn't of that kind; `make_scripting_gateway`, `find_key` and `MissingKey`. `catalog.yaml` has `mock`, `direct` and `litellm`. Tests have `tests/gateways/provider.py`, a model server in memory, and the builders `make_draft` and `make_script_request`.
- **Piece 5** (`src/studio/artifacts/`, `src/studio/rag/`): `ArtifactStore`, `ArtifactNotFound`, `InMemoryArtifactStore`, `sources_prefix`, `source_key` and `source_name` from `studio.artifacts`; a name that is empty, `.`, `..`, over 800 bytes or holds a NUL is a `ValueError`.
  `load_source(name, data) -> SourceDocument` with `SourceError`, `UnsupportedSource`, `UnreadableSource` in `studio.rag.loader`; `make_vector_store(engine, profile)` in `studio.rag.stores`; `EvidenceIndex(vector_store, embedding, chunk_tokens=256, overlap=32)` with `ingest(run_id, documents)` and `retrieve(run_id, query, top_k=6)` in `studio.rag.index`, which replaces a run's pieces in one transaction and compares only numbers of the same model.
  The catalog has `embedding` profiles `mock`, `direct` and `litellm`, `embedding_profile(id)` and `scripting_choices()`; `make_embedding(profile, environ)` is in `factory.py`; `Settings` has `embedding_profile`. `tests/conftest.py` gained `postgres_engine`; `tests/rag/pdfs.py` makes PDFs.
- **Piece 6** (`src/studio/graph/`, `src/studio/migrate.py`): `ReviewCommand` (`ApproveScript`, `RejectScript`, `ReviseScript`, `EditScript`), `ScriptReview`, `edited` and `EditRefused` from `studio.domain`; `RunStore` with `save_evidence`, `list_evidence`, `save_review`, `get_review` and the refusal `StaleReview`; `make_run_lock(engine)` in `studio.store.run_lock`, with connections of its own.
  `RunService(store, artifacts, dispatcher)`, `NewRun`, `SourceFile` in `studio.graph.service`; `RenderDispatcher` in `studio.graph.dispatcher`; `StudioNodes(store, artifacts, index, scripting, policy, dispatcher)` in `studio.graph.nodes`; `build_graph(nodes, checkpointer)` and `WorkflowRunner(store, lock, graph).advance(run_id)` in `studio.graph.runner`; `open_checkpointer(settings)` in `studio.graph.checkpointer`; `python -m studio.migrate`.
  The checkpoints are only a bookmark: without them a run goes on from what is saved. Tests have `tests/graph/queue.py` (`Queue`) and `tests/graph/studio.py` (`Studio`, `SNAILS`, `approve`, `assert_rendering`), and `Bomb` and `CrashingSaver` in `test_crashes.py`.
- **Piece 7** (`src/studio/api/`, `src/studio/container.py`, `src/studio/worker/inline.py`): `open_container(settings, environ)` gives a `Container` (`settings`, `catalog`, `store`, `service`, `dispatcher`, `checks`); `InlineDispatcher` with `connect(advance)`, `drain()` for tests and `working()`; `create_app(container)`, `python -m studio.api`, and `python -m studio.api.contract`, which writes `contracts/openapi.json`.
  Refusals are `ApiError(code, message, field)`, made with `answer_with`; `Refusal(status, code, message, field=None)` is raised by handlers. `Settings` gained `api_token`, `api_host`, `api_port`, `model_catalog` and `policy_file`; an empty `STUDIO_API_TOKEN` refuses to start. The catalog has `video` profiles, `video_profile(id)` and `choices()`; `check_type(name)` is in `studio.rag.loader`. `ScriptVersion` and `storable` are in `studio.domain.base`.
  Tests have `Desk`, `desk` and `open_studio` in `tests/api/conftest.py`, and `refusal` in `tests/api/test_runs.py`.
- **Piece 8** (`src/studio/artifacts/`): `ArtifactStore` with `put_file`, `download_to`, `presign_get` and `check`; `ArtifactStoreUnavailable`, `clip_key`, `film_key` and `temporary_prefix` from `studio.artifacts`; `S3ArtifactStore` and `make_s3_client(region, endpoint, *, patient=True)` in `s3.py`; `make_artifact_store(settings)` in `factory.py`; `python -m studio.artifacts.ensure_bucket`, which reads the studio's settings.
  `Settings` gained `s3_bucket`, `s3_region`, `s3_endpoint_url` and `s3_public_endpoint_url`, and the type `Optional`, for which an empty value is none. `/readyz` has the check `artifact store`; a storage that is out is 503 `storage_unavailable`. Tests have the fixtures `s3` and `artifacts` and the name `BUCKET` in `tests/artifacts/conftest.py`.
- **Piece 9** (`src/studio/gateways/`, `src/studio/ffmpeg.py`): `VideoRequest`, `ProviderJob`, `VideoGatewayError`, `VideoGateway` in `video.py`; `refusal_kind` and `failure_kind` in `video_errors.py`; `MockVideoAdapter(clip_maker, failures)` with `billed` and `submitted`, `MockFailure`, `DEMO_FAILURES`; `ClipMaker`, `BytesClipMaker`, `FfmpegClipMaker`; `HttpVideoAdapter`, `LiteLLMVideoAdapter`, `DirectVideoAdapter`;
  `make_video_gateway(profile, environ, http, clip_maker)` in `factory.py`; `Ffmpeg(path, timeout_seconds).run(*arguments)`, which is `async`, and `FfmpegFailed`. `VideoModelConfig` has `clip_seconds` and `paid_seconds(wanted)`; `RenderJob` has `failure: RenderFailure | None`. The catalog has the kinds `mock`, `litellm` and `direct`; its file names the first two. Tests have the builder `make_video_request`, and `imageio-ffmpeg` brings an FFmpeg.
- **Piece 10** (`src/studio/worker/`, `src/studio/logs.py`): `RenderService(store, artifacts, video, dispatcher, retry_policy, clock).render_scene(job_id, attempt)` and `RetryPolicy` in `render_service.py`; `settle` and `recover_stalled_work` in `recovery.py`; `InlineDispatcher.connect(Hands(advance, render, recover))`; `connected(container, dispatcher)` in `local.py`; `open_render_service(container)`, an async context manager, in `rendering.py`;
  `open_queue(url)`, a context manager, and `ArqRenderDispatcher` in `arq_dispatcher.py`; `work(container, queue)` in `process.py`; `Pulse` and `health_server` in `health.py`; `python -m studio.worker`; `start_logging()`. `RenderDispatcher.advance_run(run_id, *, follow_up=True)`; `RunStore.list_runs_in(statuses)` and `list_jobs_in(statuses)`; `ModelCatalog.video_profile_of(chosen)`; `open_container(settings, environ, dispatcher)`, and `Container` has `environ`, `artifacts` and `runner`.
  `Settings` gained `redis_url`, `worker_grace_seconds`, `worker_health_port` and `ffmpeg`. Tests have `Queue` with `runs`, `follow_ups` and `renders` in `tests/graph/queue.py`, `Site` and `Video` in `tests/worker/test_render_service.py`, and `Plant` in `tests/worker/test_process.py`; the marks `postgres` and `redis` need `STUDIO_TEST_POSTGRES_URL` and `STUDIO_TEST_REDIS_URL`, and CI has both.
- **Piece 11** (`src/studio/film/`, `src/studio/domain/next_step.py`, `src/studio/worker/compensation.py`, `src/studio/store/leftovers.py`): `FilmAssembler(artifacts, joiner).assemble(run, script, clips)`, `FfmpegJoiner(ffmpeg)`, `Clip`, `AssemblyFailed`, `make_captions`; `next_step(run, jobs) -> NextStep`; `plan_render`, `newest_jobs`, `clips_that_count`, `takeover_reason` in `domain/render.py`; `captions_key`; `FfmpegStopped`.
  `RunService(store, artifacts, policy, dispatcher)` has `take_over(run_id, scene_id, SceneChange, actor)` and `cancel(run_id, actor)`, with `NothingChanged` and `PolicyDenied`; `NotStuck` and `Takeover` are in `run_store.py`. `Container` has `compensator`, and `Hands(advance, render, compensate, recover)`. `PolicyInput` has `scene_models` and `spent_usd`; `RenderJob` has `provider_called`.
  Routes: `POST /api/runs/{id}/scenes/{scene}/resume`, `POST /api/runs/{id}/cancel`, `GET /api/runs/{id}/film`, `GET /api/runs/{id}/captions`; `RunView` has `next_step`. Tests have the fixture `studio` in `tests/graph/conftest.py` and what workers do to a scene in `tests/graph/scenes.py`.
- **Piece 12** (`src/studio/telemetry/`, `src/studio/evals/`): `in_run(run_id, attributes)` and `root_id` in `telemetry/run_context.py`; `RunSpans(sessions)` with `trace(run_id) -> RunTrace(run_id, spans)` and `SpanView` in `run_spans.py`; `open_tracing(exporters)` and `make_exporters(settings)` in `setup.py`; the wrappers `traced_nodes`, `TracedEvidence`, `TracedScripting`, `TracedPolicy`, `TracedVideo` and `TracedRenderer` in `traced.py`. `Settings` has `otlp_endpoint`; `Container` has `traces` and `tracing`; migration `0003` makes `run_spans`.
  Route: `GET /api/runs/{id}/trace`. `python -m studio.evals [--json] [--live PROFILE]` judges the cases of `evals/cases.yaml` with `evals/checks.CHECKS`; CI's job `python` runs it. A real exporter in tests is flushed with `container.tracing.force_flush()`.
- **Piece 13** (`frontend/`): the web app, a React page that Vite builds into `frontend/dist`. It talks to `/api` on its own address (`npm run dev` passes that on to port 8000) and plays films from the storage's address. Pages: `/`, `/runs/:id`, `/runs/:id/script`; any other path is the page, too. `FilmLinks` has `download_url`, `presign_get` has `save_as`.
  `npm run types` writes `frontend/src/api/schema.ts` from `contracts/openapi.json`; CI's job `web` runs it, `npm run lint`, `typecheck`, `test` and `build`.
- **Piece 14** (`docker-compose.yml`, `docker/`, `deploy/`, `tests/e2e/`): `docker/studio.Dockerfile` with the targets `api` and `worker` (user 10001), `docker/frontend.Dockerfile` (user 101, port 8080) with the template `docker/studio.conf.template`, which takes `STUDIO_API`, `STUDIO_HOSTS` and `STUDIO_STORAGE_ORIGIN`. The storage is Garage. Profiles `litellm` (`deploy/litellm/config.yaml`) and `observability`.
  `scripts/smoke.sh [address]` makes one offline film and fetches it, with `STUDIO_API_TOKEN` when there is one. `OwnPagesOnly` in `api/access.py` refuses other websites. The `Makefile` has `help`, `install`, `check`, `format`, `evals`, `up`, `down`, `logs` and `smoke`. CI has the job `stack`; `tests/test_ci.py`, `tests/test_readme.py` and `tests/test_compose.py` hold the rules for CI, the README and Compose.
- **Piece 15** (`infra/terraform/`, `scripts/helm_values.py`): the smallest cluster, tested with a mocked AWS and never applied to a real one. Outputs: `cluster_name`, `aws_region`, `ecr_repository_urls`, `s3_bucket_name`, `app_namespace`, `app_service_account_name`, `app_service_account_role_arn`, `kubeconfig_command`, `ecr_login_command`.
  `make helm-values` writes `deploy/helm/values-eks.yaml` with `images.<name>.repository`, `serviceAccount.name`, `storage.bucket` and `storage.region`. The images' tags can't be moved. CI has the job `terraform`.
- **Piece 16** (`deploy/helm/`, `scripts/eks.sh`, `docs/deploy-eks.md`): the chart `deploy/helm/ai-video-studio/`, with `ci/default-values.yaml` and `ci/external-values.yaml` as its smallest and largest installation. `python -m studio.migrate` makes the tables and `--wait` waits for them. `make connect`, `push`, `deploy` and `undeploy`.
  CI has the job `chart`. Tried on a local Kubernetes (k3s 1.33), never on EKS.

## Extension points

| Left out of v1 | The seam | What changes later |
| :-- | :-- | :-- |
| OPA/Rego sidecar | `PolicyEngine.evaluate(PolicyInput) -> PolicyDecision`, with OPA's `{"input"}`/`{"result"}` JSON | a second engine that posts to the sidecar; no graph change |
| Temporal | `RenderDispatcher` and `RenderService` | a dispatcher that starts Temporal workflows |
| MCP / FastMCP | the API's typed commands | a server that wraps them as tools |
| RDS and ElastiCache | `externalDatabase` and `externalRedis` in the Helm values | values and a Secret, no template change |
| User accounts | the bearer token and `X-Studio-Actor` header | an identity provider in front of the same actor field |
