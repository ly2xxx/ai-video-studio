<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-3.md#piece-14@8f5a4ba -->
## Summary

Adds a local Docker Compose stack that starts the studio’s production-shaped services, with pinned non-root images, a nginx frontend template, LiteLLM and observability profiles, a CI `stack` job, a smoke script, a README and Makefile targets. It also adds one end-to-end suite that drives the four run paths through the API against a local HTTP `FilmHouse` stand-in for the video provider. Existing studio behaviour, API contracts, schema and migration history stay unchanged.

## Behaviour

1. Given a request to `/api` whose `Sec-Fetch-Site` header is present and is neither `same-origin` nor `none`, when `OwnPagesOnly` handles it, then the response is `403` with error code `other_website`.
2. Given a request to `/api` with no `Sec-Fetch-Site` header, when `OwnPagesOnly` handles it, then it is not refused.
3. Given a request to `/api` with `Sec-Fetch-Site: same-origin` or `Sec-Fetch-Site: none`, when `OwnPagesOnly` handles it, then it is not refused.
4. Given a request to `/healthz` or to a path outside `/api`, when `OwnPagesOnly` handles it with any `Sec-Fetch-Site` value, then it is not refused.
5. Given a request to `/api` with a foreign `Sec-Fetch-Site` and no valid API token, when the app handles it, then it returns `403 other_website`, proving `OwnPagesOnly` is asked before `TokenCheck`.
6. Given `src/studio/gateways/catalog.yaml`, when the `direct` profile is loaded, then it uses `gpt-5.6-luna` at `0.0002` USD per 1,000 input tokens and `0.0012` USD per 1,000 output tokens.
7. Given `docker/studio.Dockerfile`, when its `api` target is inspected, then it runs as user `10001` and contains no FFmpeg.
8. Given `docker/studio.Dockerfile`, when its `worker` target is inspected, then it runs as user `10001` and contains FFmpeg copied from the pinned `imageio-ffmpeg` package.
9. Given `pyproject.toml`, when dependency groups are read, then the `ffmpeg` group contains `imageio-ffmpeg==0.8.2` and the `dev` group includes `ffmpeg`.
10. Given `docker/studio.Dockerfile` and `docker/frontend.Dockerfile`, when their `FROM` instructions are parsed, then every base image is pinned by digest.
11. Given `docker/frontend.Dockerfile`, when its final stage is inspected, then it ends from `nginxinc/nginx-unprivileged` 1.29 and runs as user `101`.
12. Given `.dockerignore`, when it is parsed, then only files and paths explicitly named by the approved design are admitted.
13. Given `docker-compose.yml`, when it is parsed, then it defines `postgres`, `redis`, `storage`, `migrate`, `api`, `worker` and `frontend`, with health checks and `depends_on` conditions.
14. Given `docker-compose.yml`, when service restart settings are parsed, then every service except `migrate` has a restart policy and `migrate` does not.
15. Given `docker-compose.yml`, when published ports are parsed, then the only published ports are `8080` and `3900`, and each host binding is `127.0.0.1`.
16. Given `docker-compose.yml`, when service security settings are parsed, then every service drops Linux capabilities.
17. Given `docker-compose.yml`, when the `worker` service is parsed, then it mounts a volume at `/tmp` and sets `stop_grace_period` to 90 seconds.
18. Given no provider API key is present, when the `api` and `worker` services are configured from `docker-compose.yml`, then they select the offline `mock` models.
19. Given the `litellm` profile, when compose config is parsed, then `deploy/litellm/config.yaml` is mounted and its `num_retries` value is `0`.
20. Given the `litellm` profile, when `deploy/litellm/config.yaml` is parsed, then its video model is `gemini/veo-3.1-generate-001`.
21. Given the `observability` profile, when compose config is parsed, then a Jaeger service is added and port `16686` is published on `127.0.0.1`.
22. Given `docker/studio.conf.template`, when it is rendered, then the `STUDIO_API` upstream re-resolves `api:8000` every 5 seconds.
23. Given a request whose `Host` is not matched by `STUDIO_HOSTS`, when the path is not `/healthz`, then nginx returns `421`.
24. Given a request whose `Host` is not matched by `STUDIO_HOSTS`, when the path is `/healthz`, then nginx does not return `421`.
25. Given an allowed host, when nginx returns a response, then it includes the security headers configured by `studio.conf.template`.
26. Given an existing asset request, when nginx serves it, then the asset is cached for one year.
27. Given a missing asset request, when nginx handles it, then it returns `404` instead of serving the frontend page.
28. Given a non-asset path under an allowed host with no matching file, when nginx handles it, then it serves the frontend page.
29. Given an upload request, when it passes through nginx, then nginx applies no size cap of its own.
30. Given `tests/e2e/test_four_paths.py`, when it configures the studio, then the catalog profile `house` is `kind: litellm` and only `RetryPolicy.delay` is `0`.
31. Given a run whose script a person rejects, when the run stops, then `FilmHouse.asked` contains no order.
32. Given a run whose script the policy forbids, when the run stops, then `FilmHouse.asked` contains no order.
33. Given a prompt containing `[busy]`, when its clip is rendered, then the same idempotency key is submitted twice and `FilmHouse.ledger` has one entry for that key.
34. Given a prompt containing `[lost]`, when its clip is rendered, then the same idempotency key is submitted twice and `FilmHouse.ledger` has one entry for that key.
35. Given a prompt containing `[blocked]`, when the provider returns `failed` with `content_policy_violation`, then the run waits for a person.
36. Given a blocked run waiting for a person, when a new prompt is submitted, then every unchanged clip keeps the same idempotency key and the same bytes.
37. Given a blocked run waiting for a person, when a new prompt is submitted, then exactly one new order is paid in `FilmHouse.ledger`.
38. Given `auto_approve_script=true`, when a run is started, then it reaches a completed run without a human review pause.
39. Given any run that reaches a finished state in the e2e suite, when its film is fetched, then the bytes are an MP4.
40. Given `tests/e2e/test_four_paths.py`, when it drives the four paths, then it uses only the API and the local `FilmHouse`, with no direct calls to studio internals and no external provider.
41. Given `.github/workflows/ci.yml`, when parsed, then job `stack` runs `docker compose --profile litellm --profile observability config --quiet`, `docker compose up --build --wait --wait-timeout 300` and `scripts/smoke.sh`.
42. Given the `stack` job, when one of its commands fails, then the job shows the compose logs.
43. Given a running stack with `STUDIO_API_TOKEN` set, when `scripts/smoke.sh` is given an address, then it orders one offline film through the frontend, fetches it from storage using that token, checks that it is an MP4, and exits `0`.
44. Given `scripts/smoke.sh`, when `STUDIO_API_TOKEN` is missing, then it exits non-zero.
45. Given `README.md`, when `tests/test_readme.py` parses it, then every linked repository path exists.
46. Given `README.md`, when it mentions a `make` command, then that target exists in `Makefile`.
47. Given `Makefile`, when parsed, then it has targets `install`, `check`, `format`, `evals`, `up`, `down`, `logs`, `smoke` and `help`.
48. Given the existing test suite, when it runs, then it still passes.

## Interfaces

### `src/studio/api/access.py`

```python
class OwnPagesOnly:
    def __init__(self, app: ASGIApp) -> None: ...
    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None: ...
```

`OwnPagesOnly` is ASGI middleware. It refuses `/api` requests with a foreign `Sec-Fetch-Site` as `403 other_website`.

### `src/studio/api/app.py`

```python
def create_app(container: Container) -> FastAPI: ...
```

Changed behaviour only: install `OwnPagesOnly` before `TokenCheck`.

### `src/studio/gateways/catalog.yaml`

Configuration names required:

- `direct` scripting profile uses `gpt-5.6-luna` with input price `0.0002` and output price `0.0012` USD per 1,000 tokens.
- The end-to-end catalog profile `house` has `kind: litellm`.

### `tests/api/conftest.py`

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

Return types remain the existing ones; only the two parameters shown are added.

### `tests/e2e/film_house.py`

```python
def open_film_house() -> FilmHouse: ...

class FilmHouse:
    address: ...  # real local HTTP address
    asked: ...    # every order
    ledger: ...   # one entry for each Idempotency-Key
```

HTTP routes exposed by `FilmHouse`:

- `POST /v1/videos`
- `GET /v1/videos/{id}`
- `GET /v1/videos/{id}/content`

The element types of `asked` and `ledger` are not fixed by the approved excerpt; see Open questions.

### Images and nginx

`docker/studio.Dockerfile`:

- targets `api` and `worker`
- user `10001`
- only `worker` has FFmpeg copied from `imageio-ffmpeg`
- digest-pinned bases
- `uv 0.11.32`
- `uv sync --locked --no-dev --no-editable`
- includes `alembic.ini` and `migrations/`

`docker/frontend.Dockerfile`:

- final base `nginxinc/nginx-unprivileged` 1.29
- user `101`
- digest-pinned base

`docker/studio.conf.template` names:

- `STUDIO_API`
- `STUDIO_STORAGE_ORIGIN`
- `STUDIO_HOSTS`

### `pyproject.toml`

Add dependency group `ffmpeg` containing `imageio-ffmpeg==0.8.2`; `dev` includes `ffmpeg`. `uv.lock` changes with it.

### `docker-compose.yml`

Services:

- `postgres`
- `redis`
- `storage`
- `migrate`
- `api`
- `worker`
- `frontend`

Profiles:

- `litellm`
- `observability`

Published ports:

- `8080`
- `3900`

Storage is `dxflrs/garage:v2.6.0` with `--single-node --default-bucket`.

### `deploy/litellm/config.yaml`

Contains `num_retries: 0` and video model `gemini/veo-3.1-generate-001`.

### `scripts/smoke.sh`

```sh
scripts/smoke.sh [address]
```

Reads `STUDIO_API_TOKEN` from the environment.

### `Makefile`

Targets:

- `install`
- `check`
- `format`
- `evals`
- `up`
- `down`
- `logs`
- `smoke`
- `help`

### CI

`.github/workflows/ci.yml` gains job `stack`. Existing jobs are not changed.

### Tests to add

- `tests/api/test_access.py`
- `tests/gateways/test_catalog.py`
- `tests/e2e/__init__.py`
- `tests/e2e/test_four_paths.py`
- `tests/test_skeleton.py`
- `tests/test_compose.py`
- `tests/test_ci.py`
- `tests/test_readme.py`

## Out of scope

- New studio behaviour or changes to the domain, store, policy, gateways, graph, worker, film, telemetry, evals, or frontend beyond what the four paths and compose stack need.
- Production deployment: EKS manifests, Terraform, RDS, ElastiCache, a secret manager, DNS or TLS.
- User accounts or production authentication.
- Replacing Garage or LiteLLM with other providers.
- Changing the existing API contract, database schema or migration history.
- Changing existing CI jobs rather than adding the `stack` job.
- A new CLI; `make up` is the one command.

## Open questions

- The approved excerpt names `FilmHouse.address`, `asked` and `ledger` but does not show their types or the return type of `open_film_house()`. Assumption: the engineer uses the prototype’s existing test-only annotations; this spec fixes only the names and roles.
- The exact `open_studio` and `Desk.start` return types are not shown in the approved excerpt. Assumption: they stay unchanged.
- The default `address` for `scripts/smoke.sh` is not shown. Assumption: when omitted, it uses the frontend at `http://127.0.0.1:8080`, since `8080` is the published frontend port.
- The exact YAML keys for the `direct` token prices and the `house` profile are not shown. Assumption: they follow the existing catalog schema.
- The exact JSON body for `403 other_website` is not shown. Assumption: it follows the existing API refusal shape.
- The source of `auto_approve_script` is not shown. Assumption: it is an existing setting read through `Settings`, not a new API route.
