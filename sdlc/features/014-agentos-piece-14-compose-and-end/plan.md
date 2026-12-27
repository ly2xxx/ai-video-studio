<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-3.md#piece-14@f1549bc -->
## Approach
Add only piece 14’s seams: `OwnPagesOnly` and the catalog entries, a test-only HTTP `FilmHouse` plus the four-path API test, the pinned non-root images and nginx template, the Compose stack and profile configs, and the CI `stack` job, smoke script, Makefile and README. No domain, store, API contract or migration changes are made; each phase leaves the repository working and proves itself with the smallest pytest file that can run without Docker, secrets or external services.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `docker compose up --build --wait` starts postgres, redis, Garage storage, migrate, api, worker and frontend with health checks and dependencies; `migrate` runs once, every other service restarts, capabilities are dropped, ports are bound to 127.0.0.1, the worker has a `/tmp` volume and 90 seconds to stop, and no provider key falls back to the offline models; the `litellm` profile sets `num_retries: 0` and the `observability` profile adds Jaeger; `test_compose.py` proves ports stay local, services come back, and the proxy does not retry. | 13–21 | 3, 4 |
| `tests/e2e/test_four_paths.py` goes through the API only against a real local HTTP `FilmHouse` (profile `house`, `kind: litellm`, `RetryPolicy.delay` 0) and proves: a rejected or policy-forbidden script orders nothing; `[busy]` and `[lost]` are ordered twice under one idempotency key and appear once in the ledger; `[blocked]` waits for a person, and after a new prompt the other clips keep the same key and bytes while only one new order is paid; `auto_approve_script=true` reaches a film. Every finished run’s film is an MP4. | 1–6, 30–40 | 1 |
| The images build from digest-pinned bases and run as non-root with read-only root filesystems: one `studio` image with `api` and `worker` targets, only the worker carrying FFmpeg copied from `imageio-ffmpeg` through the `ffmpeg` dependency group that `dev` includes; one frontend image ending in `nginxinc/nginx-unprivileged`. `.dockerignore` admits only named files, and `studio.conf.template` re-resolves `api:8000` every 5 seconds, enforces `STUDIO_HOSTS` (421 except `/healthz`), sets security headers, caches assets for a year, returns 404 for missing assets, falls back to the page, and does not cap uploads. | 7–12, 22–29 | 2 |
| CI’s job `stack` runs `docker compose --profile litellm --profile observability config --quiet`, `docker compose up --build --wait --wait-timeout 300` and `scripts/smoke.sh`, showing logs on failure; smoke orders one offline film through the front end, fetches it from storage using `STUDIO_API_TOKEN`, and checks that it is an MP4. | 41–44 | 4 |
| `README.md` explains what this is, how to start it, the four ways a run can go, and a reading order with the pieces, their books and code; `Makefile` has `install`, `check`, `format`, `evals`, `up`, `down`, `logs`, `smoke` and `help`; `test_readme.py` proves every link and make command exists. | 45–47 | 4 |
| The existing tests still pass. | 48 | 1–4 |

## Phase 1: Four paths through the API

<!-- phase: 1 -->
<!-- targets: src/studio/api/access.py, src/studio/api/app.py, src/studio/gateways/catalog.yaml, tests/api/conftest.py, tests/api/test_access.py, tests/gateways/test_catalog.py, tests/e2e/__init__.py, tests/e2e/film_house.py, tests/e2e/test_four_paths.py -->
<!-- frozen: tests/api/test_runs.py, tests/conftest.py, tests/builders.py, tests/domain/**, tests/store/**, tests/policy/**, tests/graph/**, tests/worker/**, tests/film/**, tests/rag/**, tests/artifacts/**, tests/telemetry/**, tests/evals/**, tests/gateways/provider.py, src/studio/settings.py, src/studio/container.py -->

**Goal:** A reviewer can see a foreign browser origin refused before the token check, the direct and house catalog entries present, and one API-level test proving the four run paths against a real local HTTP `FilmHouse`.

**Changes:**
- `src/studio/api/access.py`: add exactly:
  ```python
  class OwnPagesOnly:
      def __init__(self, app: ASGIApp) -> None: ...
      async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None: ...
  ```
  In `__call__`, pass non-HTTP scopes straight through. For HTTP, treat `scope["path"] == "/api"` or `scope["path"].startswith("/api/")` as an API request. Read `sec-fetch-site` case-insensitively from `starlette.datastructures.Headers(scope=scope)`. If the header is absent, or is `same-origin` or `none`, call the wrapped app. Otherwise send a `starlette.responses.JSONResponse(status_code=403, content={"error": {"code": "other_website", "message": "This API is only for the studio's own pages."}})`. Match the existing `TokenCheck` refusal envelope; if `TokenCheck` already builds its body inline, factor only the JSON body construction into a private helper in this file and reuse it from both classes.
- `src/studio/api/app.py`: import `OwnPagesOnly` and install it as the outermost ASGI middleware. With Starlette `add_middleware`, add `TokenCheck` first and `OwnPagesOnly` second so `OwnPagesOnly` runs before `TokenCheck`. Do not change route signatures or the `create_app(container: Container) -> FastAPI` contract.
- `src/studio/gateways/catalog.yaml`: in the existing `direct` scripting profile set the model to `gpt-5.6-luna`, the input price to `0.0002` and the output price to `0.0012` USD per 1,000 tokens, using the catalog’s existing price keys. Add a `house` scripting profile with `kind: litellm` and the same required keys the existing `litellm` profile uses. Do not change `mock` or other profiles.
- `tests/api/conftest.py`: change the helper signatures to:
  ```python
  def open_studio(environ: Mapping[str, str], **settings: object) -> ...: ...

  class Desk:
      def start(
          self,
          files: list[UploadFile],
          headers: Mapping[str, str],
          **fields: object,
      ) -> ...: ...
  ```
  Keep existing return types. `open_studio` forwards `environ` into `open_container(settings, environ, dispatcher)` and applies `settings` as test overrides. `Desk.start` posts to `/api/runs` with the supplied `files` and `headers`, and puts remaining `fields` into multipart form data. Add two small `Desk` helpers for the e2e file:
  ```python
  def review(self, run_id: str, body: Mapping[str, object]) -> Response: ...
  def resume(self, run_id: str, scene_id: str, body: Mapping[str, object]) -> Response: ...
  ```
  `review` posts to `/api/runs/{run_id}/script/review`; `resume` posts to `/api/runs/{run_id}/scenes/{scene_id}/resume`. Both forward `self.headers` and return the raw response.
- `tests/e2e/film_house.py`: create a test-only HTTP provider outside `src/studio`. Define:
  ```python
  @dataclass
  class Order:
      key: str
      prompt: str
      job_id: str
      status: str
      error: str | None = None

  class FilmHouse:
      address: str
      asked: list[Order]
      ledger: dict[str, Order]
      def close(self) -> None: ...
      def __enter__(self) -> FilmHouse: ...
      def __exit__(self, *exc: object) -> None: ...

  def open_film_house() -> FilmHouse: ...
  ```
  `open_film_house()` starts `http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)` in a daemon thread and returns a started `FilmHouse`; `address` is `http://127.0.0.1:<server_port>`. `close()` calls `shutdown()`, `server_close()` and joins the thread. Protect `asked` and `ledger` with a `threading.Lock`. Expose:
  - `POST /v1/videos`: require `Idempotency-Key`; parse JSON and read `prompt` from `prompt` or `input`. Append an `Order` to `asked` for every POST. If the prompt contains `[busy]` and this key has not been sent before, answer `429` and do not add to `ledger`. If it contains `[lost]` and this key has not been sent before, answer `504` and do not add to `ledger`. Otherwise create a job id `job-<n>`, add `ledger[key] = order`, and answer `200` with `{"id": job_id, "status": "queued", "output": {"url": f"{address}/v1/videos/{job_id}/content"}}`. A `[blocked]` prompt is accepted into `ledger` and stored with status `failed` and error `content_policy_violation`.
  - `GET /v1/videos/{id}`: return `{"id": id, "status": "completed", "output": {"url": ...}}` for non-blocked jobs, and `{"id": id, "status": "failed", "error": {"code": "content_policy_violation", "message": "blocked"}}` for blocked jobs.
  - `GET /v1/videos/{id}/content`: return cached real MP4 bytes for the job’s prompt. Generate the first clip for each prompt with `imageio_ffmpeg.get_ffmpeg_exe()` and `subprocess.run([...], check=True)` using a 64×64, 0.1-second H.264 MP4. Cache bytes by prompt so the same prompt always returns the same bytes.
- `tests/e2e/test_four_paths.py`: use only `Desk`, the API, and `FilmHouse`; no direct studio internals and no external provider. Use a fixture that does `house = open_film_house()`, `yield house`, then `house.close()` in `finally`. Create a temporary catalog file based on `src/studio/gateways/catalog.yaml` with `house` set to `kind: litellm` and a base URL equal to `house.address`. Create temporary policy and source files with `tmp_path`. Call `open_studio(environ={"STUDIO_API_TOKEN": "test"}, model_catalog=tmp_catalog, policy_file=tmp_policy, retry_policy=RetryPolicy(delay=0), auto_approve_script=False)` and use `Desk` to start, review, resume and poll runs. Cover:
  - reject a run’s script through `Desk.review(... {"action": "reject"})`, wait for a stopped state, assert `house.asked == []`;
  - start a run whose brief/script is denied by the temporary policy file, wait for a stopped state, assert `house.asked == []`;
  - start `auto_approve_script=True` runs containing `[busy]` and `[lost]`, wait for `completed`, assert each `house.asked` has two entries with the same `Idempotency-Key` and `len(house.ledger) == 1` for that key;
  - start an `auto_approve_script=True` run containing `[blocked]`, wait for the human-takeover state, record keys and fetched bytes for every unchanged clip, submit a new prompt with `Desk.resume(...)`, wait for completion, assert unchanged clips have the same keys and bytes and `len(house.ledger)` increased by exactly one;
  - start an `auto_approve_script=True` run with no failure marker, wait for `completed`;
  - for every completed run in the test, `GET /api/runs/{id}/film`, fetch `download_url`, and assert the first 12 bytes contain `ftyp`.
  Use bounded polling with `time.monotonic()` and a 10-second cap; never call `time.sleep` more than 0.05 seconds per retry. Always stop the API container and FilmHouse in `finally`.

**Definition of done:**
- [ ] `tests/api/test_access.py`, `test_foreign_sec_fetch_site_is_refused`: posts to `/api` with `Sec-Fetch-Site: https://other.example` and asserts `403` and `response.json()["error"]["code"] == "other_website"` (spec 1).
- [ ] `tests/api/test_access.py`, `test_missing_same_origin_none_and_non_api_are_allowed`: omits the header, sends `same-origin`, sends `none`, sends a foreign header to `/healthz` and to `/not-api`, and asserts none is refused by `OwnPagesOnly` (spec 2–4).
- [ ] `tests/api/test_access.py`, `test_own_pages_only_runs_before_token_check`: opens a studio with a token, sends a foreign `Sec-Fetch-Site` and no token header, and asserts `403 other_website` rather than a token refusal (spec 5).
- [ ] `tests/gateways/test_catalog.py`, `test_direct_uses_gpt_5_6_luna_prices`: loads `src/studio/gateways/catalog.yaml` with `load_catalog`, gets `scripting_profile("direct")`, and asserts model `gpt-5.6-luna`, input price `0.0002`, output price `0.0012` (spec 6).
- [ ] `tests/gateways/test_catalog.py`, `test_house_profile_is_litellm`: gets `scripting_profile("house")` and asserts `kind == "litellm"` (spec 30 start).
- [ ] `tests/e2e/test_four_paths.py`, `test_rejected_and_policy_forbidden_order_nothing`: drives both stopped paths through the API and asserts `house.asked == []` in each (spec 31–32).
- [ ] `tests/e2e/test_four_paths.py`, `test_busy_and_lost_retry_once_in_ledger`: drives `[busy]` and `[lost]` through the API and asserts two `asked` entries per key and one `ledger` entry per key (spec 33–34).
- [ ] `tests/e2e/test_four_paths.py`, `test_blocked_waits_then_reprompt_pays_once_more`: asserts the blocked run waits, then after `Desk.resume` every unchanged clip has the same key and bytes and `len(house.ledger)` grew by exactly one (spec 35–37).
- [ ] `tests/e2e/test_four_paths.py`, `test_auto_approve_reaches_mp4_film`: starts with `auto_approve_script=True`, waits for completion, fetches `/api/runs/{id}/film`, downloads it, and asserts the bytes are MP4 (spec 38–39).
- [ ] Every completed run in `tests/e2e/test_four_paths.py` is checked for an MP4 film (spec 39).
- [ ] The FilmHouse fixture closes its HTTP server and joins its thread in `finally`, leaving no thread or socket open (spec 40 teardown).

**Verify:**
```bash
python -m pytest tests/api/test_access.py tests/gateways/test_catalog.py tests/e2e/test_four_paths.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Pinned non-root images and the nginx template

<!-- phase: 2 -->
<!-- targets: .dockerignore, docker/studio.Dockerfile, docker/frontend.Dockerfile, docker/studio.conf.template, pyproject.toml, uv.lock, tests/test_skeleton.py -->
<!-- frozen: src/studio/**, tests/api/**, tests/gateways/**, tests/e2e/**, tests/conftest.py, tests/builders.py, tests/domain/**, tests/store/**, tests/policy/**, tests/graph/**, tests/worker/**, tests/film/**, tests/rag/**, tests/artifacts/**, tests/telemetry/**, tests/evals/**, package.json, package-lock.json, frontend/** -->

**Goal:** A reviewer can see two digest-pinned Dockerfiles, a split studio image with FFmpeg only in the worker, a named allow-list `.dockerignore`, and an nginx template whose rules are asserted by `test_skeleton.py`.

**Changes:**
- `pyproject.toml`: add a PEP 735 dependency group:
  ```toml
  [dependency-groups]
  ffmpeg = ["imageio-ffmpeg==0.8.2"]
  ```
  Make the existing `dev` group include `{include-group = "ffmpeg"}` and keep its existing entries. Run `uv lock` and commit the resulting `uv.lock`.
- `.dockerignore`: start with `*` and admit only these named paths with `!`:
  `pyproject.toml`, `uv.lock`, `alembic.ini`, `migrations/**`, `src/**`, `package.json`, `package-lock.json`, `frontend/**`, `docker/studio.Dockerfile`, `docker/frontend.Dockerfile`, `docker/studio.conf.template`. Do not admit the repository root wholesale.
- `docker/studio.Dockerfile`: build a multi-stage Python 3.12 image. Every `FROM` must use `@sha256:<64 hex>`; use `ghcr.io/astral-sh/uv:0.11.32@sha256:<digest>` for the uv binary stage and `python:3.12-slim@sha256:<digest>` for the app base. Copy `pyproject.toml`, `uv.lock`, `alembic.ini`, `migrations/` and `src/`; run `uv sync --locked --no-dev --no-editable`. Define `FROM base AS api` with `USER 10001:10001` and no FFmpeg. Define `FROM base AS worker`, run `uv sync --locked --no-dev --no-editable --group ffmpeg`, copy the FFmpeg executable from `imageio_ffmpeg.get_ffmpeg_exe()` into `/usr/local/bin/ffmpeg`, then `USER 10001:10001`. Both targets end with `CMD ["python", "-m", ...]` for the API and worker modules respectively.
- `docker/frontend.Dockerfile`: build `frontend/dist` in a Node stage whose `FROM` is digest-pinned, copying `package.json`, `package-lock.json`, `frontend/`; run `npm ci` and `npm run build --workspace frontend`. Final stage must be `FROM nginxinc/nginx-unprivileged:1.29@sha256:<digest>`, `USER 101`, copy `frontend/dist` to the web root and `docker/studio.conf.template` to `/etc/nginx/templates/default.conf.template`. Do not add a writable root layer.
- `docker/studio.conf.template`: write nginx config with:
  - `resolver 127.0.0.11 valid=5s;` and `set $studio_api http://${STUDIO_API}; proxy_pass $studio_api;` so `api:8000` is re-resolved every 5 seconds;
  - a host allow-map from `STUDIO_HOSTS` and `if ($studio_host_ok = 0) { return 421; }` in the page/API location, with `location = /healthz` placed before it and exempt;
  - `add_header X-Content-Type-Options "nosniff" always;`, `add_header X-Frame-Options "DENY" always;`, `add_header Referrer-Policy "no-referrer" always;`, and a `Content-Security-Policy` that uses `${STUDIO_STORAGE_ORIGIN}` in `media-src`;
  - `location ~* \\.(?:css|js|png|jpg|jpeg|svg|woff2?)$ { try_files $uri =404; add_header Cache-Control "public, max-age=31536000, immutable"; }`;
  - `location / { try_files $uri /index.html; }`;
  - `client_max_body_size 0;`.
- `tests/test_skeleton.py`: parse these files as data. Use `re` for Dockerfiles and nginx, `tomllib` for `pyproject.toml`, and plain lines for `.dockerignore`. Assert:
  - every `FROM` in both Dockerfiles matches `@sha256:[0-9a-f]{64}`;
  - studio has both `AS api` and `AS worker`, both run `USER 10001`, and only the worker stage contains `imageio_ffmpeg`/`get_ffmpeg_exe`;
  - frontend final stage contains `nginxinc/nginx-unprivileged:1.29@sha256:` and `USER 101`;
  - `dependency-groups.ffmpeg` contains `imageio-ffmpeg==0.8.2` and the `dev` group includes `ffmpeg`;
  - `.dockerignore` allow-list is exactly the named set above;
  - the template contains the 5-second resolver, variable `proxy_pass`, `421`, `/healthz`, the security headers, one-year cache, missing-asset `404`, `index.html` fallback and `client_max_body_size 0;`.

**Definition of done:**
- [ ] `tests/test_skeleton.py`, `test_studio_image_pins_bases_and_splits_ffmpeg`: proves spec 7–11 for the studio target, including user 10001 and worker-only FFmpeg.
- [ ] `tests/test_skeleton.py`, `test_frontend_image_ends_in_unprivileged_nginx`: proves the frontend final base and user 101 (spec 11).
- [ ] `tests/test_skeleton.py`, `test_ffmpeg_group_is_pinned_and_dev_includes_it`: proves `imageio-ffmpeg==0.8.2` and the dev include-group (spec 9).
- [ ] `tests/test_skeleton.py`, `test_dockerignore_admits_only_named_paths`: proves the allow-list (spec 12).
- [ ] `tests/test_skeleton.py`, `test_nginx_template_keeps_resolution_hosts_and_assets`: proves five-second re-resolution, host 421 except `/healthz`, security headers, one-year asset cache, missing-asset 404, page fallback and no upload cap (spec 22–29).

**Verify:**
```bash
python -m pytest tests/test_skeleton.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: One Compose command

<!-- phase: 3 -->
<!-- targets: docker-compose.yml, .env.example, .gitignore, deploy/garage/garage.toml, deploy/litellm/config.yaml, tests/test_compose.py -->
<!-- frozen: src/studio/**, docker/**, .dockerignore, pyproject.toml, uv.lock, tests/test_skeleton.py, tests/api/**, tests/gateways/**, tests/e2e/**, tests/conftest.py, tests/builders.py, tests/domain/**, tests/store/**, tests/policy/**, tests/graph/**, tests/worker/**, tests/film/**, tests/rag/**, tests/artifacts/**, tests/telemetry/**, tests/evals/** -->

**Goal:** A reviewer can see one Compose file that names the production-shaped services, keeps ports local, restarts everything except migrate, defaults to offline models, and adds the LiteLLM and Jaeger profiles.

**Changes:**
- `docker-compose.yml`: define `postgres`, `redis`, `storage`, `migrate`, `api`, `worker`, `frontend`, plus profiled `litellm` and `jaeger`.
  - `postgres`: `pgvector/pgvector:pg16`, healthcheck `pg_isready`, `restart: unless-stopped`, `cap_drop: [ALL]`.
  - `redis`: `redis:7.4-alpine`, `command: ["redis-server", "--appendonly", "yes"]`, healthcheck `redis-cli ping`, `restart: unless-stopped`, `cap_drop: [ALL]`.
  - `storage`: `dxflrs/garage:v2.6.0`, command `/garage server --single-node --default-bucket --config /etc/garage.toml`, mount `deploy/garage/garage.toml`, publish only `127.0.0.1:3900:3900`, healthcheck `garage status`, `restart: unless-stopped`, `cap_drop: [ALL]`.
  - `migrate`: build `docker/studio.Dockerfile` target `api`, command `python -m studio.migrate`, depend on `postgres` healthy, `cap_drop: [ALL]`, and no `restart` key.
  - `api`: build target `api`, same database/redis/storage environment, `STUDIO_API_TOKEN: ${STUDIO_API_TOKEN:?STUDIO_API_TOKEN must be set}`, offline defaults `STUDIO_SCRIPTING_PROFILE: ${STUDIO_SCRIPTING_PROFILE:-mock}`, `STUDIO_VIDEO_PROFILE: ${STUDIO_VIDEO_PROFILE:-mock}`, `STUDIO_EMBEDDING_PROFILE: ${STUDIO_EMBEDDING_PROFILE:-mock}`, depend on `postgres`, `redis`, `storage` healthy and `migrate` completed, healthcheck `/healthz`, `restart: unless-stopped`, `read_only: true`, `tmpfs: ["/tmp"]`, `cap_drop: [ALL]`.
  - `worker`: build target `worker`, same environment, command `python -m studio.worker`, depend on the same services, mount a named volume at `/tmp`, `stop_grace_period: 90s`, healthcheck using the worker health port, `restart: unless-stopped`, `read_only: true`, `cap_drop: [ALL]`.
  - `frontend`: build `docker/frontend.Dockerfile`, publish only `127.0.0.1:8080:8080`, environment `STUDIO_API: api:8000`, `STUDIO_STORAGE_ORIGIN: http://127.0.0.1:3900`, `STUDIO_HOSTS: ${STUDIO_HOSTS:-localhost,127.0.0.1}`, depend on `api` healthy, healthcheck `/healthz`, `restart: unless-stopped`, `read_only: true`, `tmpfs: ["/tmp", "/var/cache/nginx", "/var/run"]`, `cap_drop: [ALL]`.
  - `litellm`: `profiles: ["litellm"]`, image `litellm/litellm:v1.115.1`, mount `deploy/litellm/config.yaml` read-only, command `--config /app/config.yaml --port 4000`, `restart: unless-stopped`, `cap_drop: [ALL]`.
  - `jaeger`: `profiles: ["observability"]`, image `jaegertracing/jaeger:2.23.0`, publish `127.0.0.1:16686:16686`, `restart: unless-stopped`, `cap_drop: [ALL]`.
- `deploy/litellm/config.yaml`: contain a model list entry named `gemini/veo-3.1-generate-001` and `litellm_settings: {num_retries: 0}`.
- `deploy/garage/garage.toml`: define metadata/data directories, SQLite engine, replication factor 1, S3 API bind on `[::]:3900`, admin API bind on `[::]:3903`, and the single-node defaults needed by `--single-node --default-bucket`.
- `.env.example`: document the Compose inputs without secrets: `STUDIO_API_TOKEN=change-me`, `STUDIO_HOSTS=localhost,127.0.0.1`, `GEMINI_API_KEY=`, and the profile variables. `.gitignore`: add `.env`.
- `tests/test_compose.py`: load `docker-compose.yml` with `yaml.safe_load`. Assert:
  - the seven base services exist; each has `healthcheck` and `depends_on` where the spec requires dependencies;
  - every service except `migrate` has `restart: unless-stopped`, and `migrate` has no `restart`;
  - base published ports are exactly `127.0.0.1:8080:8080` and `127.0.0.1:3900:3900`; `jaeger` adds only `127.0.0.1:16686:16686`;
  - every service has `cap_drop: ["ALL"]`;
  - `worker` has a volume mounted at `/tmp` and `stop_grace_period: "90s"`;
  - with no provider keys, `api` and `worker` environment selects the `mock` script/video/embedding profiles;
  - `litellm` has profile `litellm`, mounts `deploy/litellm/config.yaml`, and `num_retries` parses as `0`;
  - the LiteLLM model name is `gemini/veo-3.1-generate-001`;
  - `jaeger` has profile `observability` and the local 16686 port;
  - studio services set `read_only: true`.

**Definition of done:**
- [ ] `tests/test_compose.py`, `test_compose_has_services_healthchecks_and_dependencies`: proves spec 13 and the service/dependency set.
- [ ] `tests/test_compose.py`, `test_restart_ports_capabilities_and_worker_limits`: proves spec 14–17, including only local 8080/3900 and the worker `/tmp` plus 90-second stop.
- [ ] `tests/test_compose.py`, `test_offline_defaults_and_litellm_profile`: proves spec 18–20 and that `num_retries` is zero.
- [ ] `tests/test_compose.py`, `test_observability_profile_adds_jaeger`: proves spec 21 and local port 16686.

**Verify:**
```bash
python -m pytest tests/test_compose.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: A film in CI, README and Makefile

<!-- phase: 4 -->
<!-- targets: scripts/smoke.sh, .github/workflows/ci.yml, tests/test_ci.py, Makefile, README.md, tests/test_readme.py -->
<!-- frozen: src/studio/**, docker/**, docker-compose.yml, deploy/**, .dockerignore, pyproject.toml, uv.lock, tests/api/**, tests/gateways/**, tests/e2e/**, tests/test_skeleton.py, tests/test_compose.py, tests/conftest.py, tests/builders.py, tests/domain/**, tests/store/**, tests/policy/**, tests/graph/**, tests/worker/**, tests/film/**, tests/rag/**, tests/artifacts/**, tests/telemetry/**, tests/evals/** -->

**Goal:** A reviewer can see a CI `stack` job that runs Compose and smoke, a smoke script that requires `STUDIO_API_TOKEN` and proves one offline MP4, and a README/Makefile whose links and targets are checked.

**Changes:**
- `scripts/smoke.sh`: make executable shell with `set -euo pipefail`. Read `address="${1:-http://127.0.0.1:8080}"`; if `STUDIO_API_TOKEN` is unset or empty, exit 1 with a message. Create one temporary source file with `mktemp` and write a short valid text brief. Use `curl -fsS -X POST "$address/api/runs" -H "X-Studio-Token: $STUDIO_API_TOKEN" -H "X-Studio-Actor: smoke" -F "brief=smoke test" -F "script_profile=mock" -F "video_profile=mock" -F "files=@$tmp;type=text/plain"` to order a run. Parse the run id from JSON with `python -c 'import json,sys; print(json.load(sys.stdin)["id"])'`. Poll `GET "$address/api/runs/$run_id"` with the same token until status is `awaiting_approval`, `completed` or `failed`; if `awaiting_approval`, call `POST "$address/api/runs/$run_id/script/review"` with JSON `{"action": "approve"}` and the same token. Continue polling until `completed` or `failed`. On failure, print the response and exit non-zero. On success, `GET "$address/api/runs/$run_id/film"` with the token, read `download_url`, fetch it with `curl -fsS`, and assert the first 12 bytes contain `ftyp` using `python -c 'import sys; assert b"ftyp" in sys.stdin.buffer.read(12)'`. Remove the temporary file in a `trap`. The default address is the frontend, as assumed in Open questions.
- `.github/workflows/ci.yml`: add a job `stack` without changing existing jobs. Set job-level `STUDIO_API_TOKEN: smoke-token`. Steps: checkout; run `docker compose --profile litellm --profile observability config --quiet`; run `docker compose up --build --wait --wait-timeout 300`; run `scripts/smoke.sh`; add a final step with `if: failure()` that runs `docker compose logs --no-color`.
- `Makefile`: add `.PHONY` targets and exactly these target names: `install`, `check`, `format`, `evals`, `up`, `down`, `logs`, `smoke`, `help`. `install` runs `uv sync --locked` and `npm ci` when `package-lock.json` exists. `check` runs `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src/studio`, `npm run typecheck --workspace frontend`, and `npm test`. `format` runs `uv run ruff format .`. `evals` runs `uv run python -m studio.evals`. `up` runs `docker compose up --build`. `down` runs `docker compose down -v`. `logs` runs `docker compose logs -f`. `smoke` runs `scripts/smoke.sh`. `help` prints the target list.
- `README.md`: add sections “What this is”, “Start it”, “The four ways a run can go”, “Reading order”, and “Make targets”. Link only to existing repository paths such as `docs/design.md`, `sdlc/features/014-agentos-piece-14-compose-and-end/intent.md`, `src/studio/api/app.py`, `tests/e2e/test_four_paths.py`, and `docker-compose.yml`. Mention each `make` target exactly as an inline code span, e.g. `` `make up` ``. Describe the four paths as rejection/policy denial, busy/lost retry with one paid order, blocked wait plus reprompt with one new paid order, and auto-approve to an MP4 film.
- `tests/test_ci.py`: parse `.github/workflows/ci.yml` with `yaml.safe_load`; assert `jobs["stack"]` exists; collect all `run` strings from its steps and assert they include the three exact commands from spec 41; assert a step with `if: failure()` runs `docker compose logs` (spec 42). Do not assert unchanged existing jobs.
- `tests/test_readme.py`: read `README.md` and `Makefile`. Assert every Markdown link target that is not `http:`, `https:`, `mailto:` or `#...` resolves to an existing repository path (spec 45). Find every `` `make <target>` `` occurrence and assert the target exists in `Makefile` (spec 46). Parse Makefile target names with `re.findall(r"^([A-Za-z0-9_-]+):", flags=re.MULTILINE)` and assert the required set from spec 47 is present.

**Definition of done:**
- [ ] `tests/test_ci.py`, `test_stack_job_runs_config_up_and_smoke`: proves spec 41.
- [ ] `tests/test_ci.py`, `test_stack_job_shows_logs_on_failure`: proves spec 42.
- [ ] `tests/test_readme.py`, `test_readme_links_exist`: proves every repository link exists (spec 45).
- [ ] `tests/test_readme.py`, `test_readme_make_commands_exist`: proves every `make` command mentioned exists (spec 46).
- [ ] `tests/test_readme.py`, `test_makefile_has_required_targets`: proves spec 47.
- [ ] `scripts/smoke.sh` exits non-zero when `STUDIO_API_TOKEN` is missing (spec 44).
- [ ] The CI `stack` job and smoke script are the only executable proof of spec 43; `scripts/smoke.sh` asserts the fetched film contains `ftyp`.

**Verify:**
```bash
python -m pytest tests/test_ci.py tests/test_readme.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Middleware ordering can silently put `TokenCheck` first; `tests/api/test_access.py::test_own_pages_only_runs_before_token_check` catches it in Phase 1.
- The real local `FilmHouse` JSON shape may not match the existing LiteLLM adapter; Phase 1’s e2e test catches it because it drives the real API and adapter.
- The e2e suite may hang on retry delay or HTTP polling; `RetryPolicy(delay=0)` and bounded polling in Phase 1 are the guard.
- Docker base-image digests, FFmpeg copying and `uv` group resolution can break image builds; `tests/test_skeleton.py` checks the file rules and the Phase 4 `stack` job checks the actual build.
- nginx `envsubst` can eat nginx variables; `tests/test_skeleton.py` checks the template rules and the Phase 4 smoke call through the frontend catches runtime template failure.
- Compose healthchecks can keep `--wait` from finishing; `tests/test_compose.py` checks their presence and Phase 4’s `stack` job runs the real `up --wait`.
- The smoke script’s review route or token header may differ from the plan assumptions; the `stack` job and `scripts/smoke.sh` will fail loudly, while Open questions records the assumption.
- Adding `test_compose.py` and `test_ci.py` can conflict with the rule against re-stating file contents; these tests assert only the invariants the spec names, not incidental versions.

## Open questions
- The approved excerpt does not give actual digest values for the base images. Assumption: the implementer uses any valid digest for the named image and tests only that a `@sha256:<64 hex>` pin exists.
- The exact `catalog.yaml` keys and `ModelChoice` field names are not shown. Assumption: the existing catalog schema is extended in place with `gpt-5.6-luna`, `0.0002`, `0.0012`, and a `house` entry with `kind: litellm`; tests use the existing loader where possible.
- The exact review and resume API routes and `ReviewCommand`/`ResumeScene` bodies are not shown. Assumption: review is `POST /api/runs/{run_id}/script/review` with `{"action": "approve"|"reject"|"revise"}`, and resume is `POST /api/runs/{run_id}/scenes/{scene_id}/resume` with the existing `ResumeScene` body.
- The token header name is not shown. Assumption: `X-Studio-Token`, matching the existing API tests’ `Desk` headers.
- `open_studio(..., retry_policy=RetryPolicy(delay=0))` is not shown as an existing override. Assumption: the test helper forwards that setting to the container construction.
- `FilmHouse.asked` and `FilmHouse.ledger` element types are not fixed by the excerpt. Assumption: this plan defines `Order` in `tests/e2e/film_house.py` and uses `asked: list[Order]` and `ledger: dict[str, Order]`.
- The worker health port and path are not shown. Assumption: `STUDIO_WORKER_HEALTH_PORT=8001` and `/healthz`.
- The exact Compose environment names for scripting, video and embedding profiles are not shown. Assumption: they are `STUDIO_SCRIPTING_PROFILE`, `STUDIO_VIDEO_PROFILE` and `STUDIO_EMBEDDING_PROFILE`.
- `scripts/smoke.sh` needs an approval route; the default address assumption is `http://127.0.0.1:8080`. If `auto_approve_script` is available only through a settings environment variable, the smoke path must use the assumed review route above rather than adding a new API.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/014-agentos-piece-14-compose-and-end/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/014-agentos-piece-14-compose-and-end`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

