<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-4.md#conventions-from-microservices-lab,docs/phase-4.md#piece-16@60296c0 -->
## Approach
Add the smallest Kubernetes-facing seam: make `studio.migrate --wait` wait, apply Alembic, and set up LangGraph’s checkpoint tables only when missing; make S3 presigning regional; then add one self-contained Helm chart with strict schema, security, migration, network, rollout and CI checks; finally add one EKS shell script, values file, Makefile targets and runbook, proven with Helm rendering and recording stubs for `aws`, `kubectl`, `helm`, `docker` and `sleep`.

## Coverage
| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `python -m studio.migrate --wait` logs what it waits for and waits for a database that is not answering yet, then changes nothing when Alembic’s heads and LangGraph’s `checkpoint_migrations` are current and `has_checkpoint_tables` is satisfied; `python -m studio.migrate` keeps its current create-tables behaviour. | 1–4 | Phase 1 |
| S3 links name the region in `us-east-1` (`us_east_1_regional_endpoint: regional`) so films are fetched from the address the page allows. | 5 | Phase 1 |
| `deploy/helm/ai-video-studio` lints strictly, renders under both CI value sets through `kubeconform`, rejects unknown values, refuses anything but exactly one database and one Redis, takes secrets only from `existingSecret`, requires the token secret for outside access, creates one migration Job per revision that the API and worker wait for with `--wait`, rolls out a new API pod before an old one goes and an old worker before a new one with a 90-second grace, limits the scratch `emptyDir`, sets non-root/read-only/no-capabilities/`seccompProfile`/probes/requests/limits/no Kubernetes token/a PodDisruptionBudget when more than one replica/NetworkPolicies allowing only the app to Postgres and Redis and only the frontend to the API, names the proxy Service `litellm`, and CI’s job `chart` runs `helm lint --strict`, `helm template` through `kubeconform` and `pytest -m helm` on the rendered objects. | 6–27 | Phase 2 |
| `scripts/eks.sh connect | push | deploy | undeploy`, with corresponding `make` targets, uses only `deploy/kubeconfig`; `push` refuses files that are in no commit and leaves an existing tag alone; `undeploy` waits until the disks are gone. | 32–37 | Phase 3 |
| The EKS values file and runbook cover `terraform apply`, the way to the cluster, images, secrets, `make deploy`, a smoke test, the hourly cost, letting others in, later changes, and ordered teardown with a check that nothing is left; `deploy/helm/values-mine.yaml` is git-ignored, and nothing here deploys by itself. | 28–31, 38 | Phase 3 |
| The existing tests still pass. | 39 | Phases 1–3 |

## Phase 1: Migration wait, checkpoint check and regional S3
<!-- phase: 1 -->
<!-- targets: src/studio/migrate.py, src/studio/graph/checkpointer.py, src/studio/artifacts/s3.py, tests/graph/test_checkpointer.py, tests/artifacts/test_factory.py -->
<!-- frozen: tests/graph/test_crashes.py, tests/graph/queue.py, tests/graph/studio.py, tests/graph/scenes.py, tests/artifacts/conftest.py -->

**Goal:** `python -m studio.migrate --wait` waits without printing a password and is idempotent when current, while `python -m studio.migrate` and regional S3 presigning keep the behaviour the tests expect.

**Changes:**
- `src/studio/migrate.py`: keep `main() -> None` and the no-flag create-tables body exactly as today. Add `--wait` with `argparse.ArgumentParser()` and `parser.add_argument("--wait", action="store_true")`. Add `_database_label(database_url: str) -> str`: parse with `sqlalchemy.engine.make_url`, return `f"{url.drivername}://{url.host or ''}/{url.database or ''}"`, so user, password and query are never included. Add `_connect(settings: Settings) -> None`: `engine = create_engine(settings.database_url); engine.connect().close(); engine.dispose()`. Add `_wait_for_database(settings: Settings, *, connect: Callable[[], None] | None = None, sleep: Callable[[float], None] = time.sleep) -> None`: loop, log `"waiting for the database (%s)", _database_label(settings.database_url)` with `logging.getLogger(__name__)`, call `connect()`, catch only `sqlalchemy.exc.OperationalError` and continue after `sleep(2)`; return when the connection succeeds. Add `_upgrade(settings: Settings) -> None`: `Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))`, `config.set_main_option("sqlalchemy.url", settings.database_url)`, `alembic.command.upgrade(config, "head")`. Add `_bring_up_to_date(settings: Settings) -> None`: call `_upgrade(settings)`, then call `make_checkpoint_tables(settings)` only when `has_checkpoint_tables(settings)` is false. In `main()`, when `args.wait` is true call `_wait_for_database(settings)` then `_bring_up_to_date(settings)`; otherwise run the existing body unchanged.
- `src/studio/graph/checkpointer.py`: leave `open_checkpointer` and `make_checkpoint_tables` unchanged. Add `def has_checkpoint_tables(settings: Settings) -> bool`: `engine = create_engine(settings.database_url)`, `names = set(inspect(engine).get_table_names())`, dispose in `finally`, and return `{"checkpoint_migrations", "checkpoints", "checkpoint_blobs", "checkpoint_writes"} <= names`.
- `src/studio/artifacts/s3.py`: leave `make_s3_client(region: str | None, endpoint: str | None, *, patient: bool = True) -> "S3Client"` and `S3ArtifactStore` signatures unchanged. Add `s3={"us_east_1_regional_endpoint": "regional"}` to the existing `botocore.config.Config(...)` passed to `boto3.client("s3", ...)`, preserving the existing retry/patient settings.
- `tests/graph/test_checkpointer.py`: add the wait, no-op, catch-up, no-flag and `has_checkpoint_tables` tests below.
- `tests/artifacts/test_factory.py`: add the regional presigned URL test below.

**Definition of done:**
- [ ] `tests/graph/test_checkpointer.py`, `test_migrate_wait_logs_and_keeps_waiting_for_unreachable_database`: starts `subprocess.Popen([sys.executable, "-m", "studio.migrate", "--wait"], stdout=PIPE, stderr=STDOUT, text=True, env=env)` with `STUDIO_DATABASE_URL=postgresql+psycopg://studio:secret@127.0.0.1:1/studio`; reads one line, asserts it contains `waiting for the database`, asserts `secret` is not in the line, asserts `proc.poll() is None`; teardown terminates and `wait(timeout=5)`.
- [ ] `tests/graph/test_checkpointer.py`, `test_migrate_wait_is_a_noop_when_every_head_is_current`: marked `@pytest.mark.postgres`, uses `postgres_url`; calls `_upgrade` and `make_checkpoint_tables` once, snapshots `alembic_version` and `checkpoint_migrations` rows, runs `python -m studio.migrate --wait` with `STUDIO_DATABASE_URL=postgres_url`, asserts exit 0 and the two snapshots unchanged.
- [ ] `tests/graph/test_checkpointer.py`, `test_migrate_wait_brings_an_empty_database_up_to_date`: marked `@pytest.mark.postgres`, uses fresh `postgres_url`; runs `python -m studio.migrate --wait`, asserts exit 0, `has_checkpoint_tables(Settings(database_url=postgres_url))` is true, and `alembic_version` equals the current head from `alembic.script.ScriptDirectory.from_config(Config("alembic.ini")).get_current_head()`.
- [ ] `tests/graph/test_checkpointer.py`, `test_migrate_without_wait_fails_without_wait_line`: runs `python -m studio.migrate` with the same refusing URL, asserts non-zero exit and `waiting for the database` absent from output.
- [ ] `tests/graph/test_checkpointer.py`, `test_has_checkpoint_tables_checks_langgraph_tables`: uses a temporary SQLite `Settings(database_url=...)`; creates the four tables with `CREATE TABLE ... (id INTEGER)`, asserts true; drops `checkpoints`, asserts false.
- [ ] `tests/artifacts/test_factory.py`, `test_presigned_url_uses_regional_us_east_1_endpoint`: sets dummy `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_DEFAULT_REGION`; builds `S3ArtifactStore(make_s3_client("us-east-1", None), "bucket")`; calls `presign_get("key", 60)`; parses with `urlparse`; asserts host is `s3.us-east-1.amazonaws.com` or ends with `.s3.us-east-1.amazonaws.com`.

**Verify:**
```bash
python -m pytest tests/graph/test_checkpointer.py tests/artifacts/test_factory.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Helm chart, compose file move and chart CI
<!-- phase: 2 -->
<!-- targets: deploy/helm/ai-video-studio/**, deploy/litellm/config.yaml, docker-compose.yml, .env.example, pyproject.toml, .github/workflows/ci.yml, tests/deploy/__init__.py, tests/deploy/conftest.py, tests/deploy/test_chart.py, tests/test_compose.py, tests/test_ci.py -->
<!-- frozen: src/studio/migrate.py, src/studio/graph/checkpointer.py, src/studio/artifacts/s3.py, tests/graph/test_checkpointer.py, tests/artifacts/test_factory.py, tests/graph/test_crashes.py, tests/artifacts/conftest.py -->

**Goal:** `helm lint --strict deploy/helm/ai-video-studio` is clean, both CI value files render valid objects, every required chart security and rollout rule is rendered, compose mounts the moved proxy file, and CI’s `chart` job proves the render.

**Changes:**
- `deploy/helm/ai-video-studio/Chart.yaml`: `apiVersion: v2`, `name: ai-video-studio`, `version: 0.1.0`, `appVersion: "0.1.0"`.
- `deploy/helm/ai-video-studio/.helmignore`: ignore `.git`, `*.tmp`, `values-mine.yaml`, editor files.
- `deploy/helm/ai-video-studio/values.yaml`: defaults exactly under `images.tag`, `images.api.repository`, `images.worker.repository`, `images.frontend.repository`, `serviceAccount.name`, `storage.bucket`, `storage.region`, `auth.existingSecret`, `models`, `api`, `worker`, `frontend`, `ingress`, `inClusterPostgres`, `externalDatabase`, `externalRedis`, `inClusterRedis`, `litellmProxy`. Use `images.tag: latest`, repositories `studio-api`, `studio-worker`, `studio-frontend`; `serviceAccount.name: ""`; `storage.bucket: studio-films`; `storage.region: us-east-1`; `auth.existingSecret: ""`; `models: {scripting: mock, embedding: mock, video: mock}`; `api: {replicas: 1, port: 8000, service: {type: ClusterIP}, resources: {requests: {cpu: 50m, memory: 128Mi}, limits: {cpu: 500m, memory: 512Mi}}}`; `worker: {replicas: 1, port: 8001, resources: same}`; `frontend: {replicas: 1, port: 8080, service: {type: ClusterIP}, resources: same}`; `ingress: {enabled: false, host: ""}`; `inClusterPostgres: {existingSecret: studio-postgres}`; `externalDatabase: null`; `externalRedis: null`; `inClusterRedis: {existingSecret: studio-redis}`; `litellmProxy: {enabled: false}`.
- `deploy/helm/ai-video-studio/values.schema.json`: JSON Schema draft 2020-12, top-level `additionalProperties: false`, and nested `additionalProperties: false` everywhere. Require `images`, `serviceAccount`, `storage`, `auth`, `models`, `api`, `worker`, `frontend`, `ingress`, `litellmProxy`. Allow `inClusterPostgres`, `externalDatabase`, `externalRedis`, `inClusterRedis` to be object or null. Fix `auth.existingSecret`; `inClusterPostgres.existingSecret`; `externalDatabase.existingSecret`; `externalRedis.existingSecret`; `inClusterRedis.existingSecret`; `images.tag`; `images.{api,worker,frontend}.repository`; `serviceAccount.name`; `storage.bucket`; `storage.region`; `api.replicas`, `api.port`, `api.service.type`, `api.resources`; `worker.replicas`, `worker.port`, `worker.resources`; `frontend.replicas`, `frontend.port`, `frontend.service.type`, `frontend.resources`; `ingress.enabled`, `ingress.host`; `litellmProxy.enabled`; `models.scripting`, `models.embedding`, `models.video`.
- `deploy/helm/ai-video-studio/ci/default-values.yaml`: in-cluster Postgres and Redis present with existing Secrets `studio-postgres` and `studio-redis`; `auth.existingSecret: studio-api-token`; `images.tag: test`; `serviceAccount.name: studio`; `storage.bucket: studio-test`; `storage.region: us-east-1`.
- `deploy/helm/ai-video-studio/ci/external-values.yaml`: `inClusterPostgres: null`, `inClusterRedis: null`, `externalDatabase.existingSecret: studio-database`, `externalRedis.existingSecret: studio-redis`, `auth.existingSecret: studio-api-token`, `images.tag: test`, `serviceAccount.name: studio`, `storage.bucket: studio-test`, `storage.region: us-east-1`.
- `deploy/helm/ai-video-studio/files/litellm.yaml`: move the exact contents of `deploy/litellm/config.yaml` here; delete `deploy/litellm/config.yaml`.
- `deploy/helm/ai-video-studio/templates/_helpers.tpl`: define `ai-video-studio.fullname`, `ai-video-studio.labels`, `ai-video-studio.selectorLabels`, and `ai-video-studio.image` taking a repository and `.Values.images.tag`. Labels use `app.kubernetes.io/name: ai-video-studio`, `app.kubernetes.io/instance: {{ .Release.Name }}`, `app.kubernetes.io/component: <api|worker|frontend|postgres|redis|litellm>`.
- `deploy/helm/ai-video-studio/templates/checks.yaml`: `fail "exactly one database must be chosen: set inClusterPostgres or externalDatabase"` when both or neither are present; same message with `Redis` and `inClusterRedis`/`externalRedis`; `fail "auth.existingSecret is required when a Service is not ClusterIP or an Ingress is enabled"` when `ingress.enabled` or `api.service.type != "ClusterIP"` or `frontend.service.type != "ClusterIP"` and `auth.existingSecret` is empty.
- `deploy/helm/ai-video-studio/templates/serviceaccount.yaml`: render a ServiceAccount named `serviceAccount.name` when set, otherwise the fullname; set `automountServiceAccountToken: false`.
- `deploy/helm/ai-video-studio/templates/migrate.yaml`: render a `batch/v1` Job only. `metadata.name: {{ include "ai-video-studio.fullname" . }}-migrate-{{ .Release.Revision }}`. No `helm.sh/hook` annotation. Container command `["python", "-m", "studio.migrate", "--wait"]`; pod sets `automountServiceAccountToken: false`, restricted `securityContext`, resources, and the database/Redis secret env.
- `deploy/helm/ai-video-studio/templates/api.yaml`: render the API Deployment and ClusterIP Service. Deployment strategy `rollingUpdate: {maxUnavailable: 0, maxSurge: 1}`. Init container name `migrate`, same image as API, command `["python", "-m", "studio.migrate", "--wait"]`. App container declares port `api.port`, readiness and liveness probes, resources, restricted security context. Env: `STUDIO_API_TOKEN` from `secretKeyRef` `auth.existingSecret` key `api-token`; `STUDIO_DATABASE_URL` from `externalDatabase.existingSecret` key `url` when external, otherwise value using `$(POSTGRES_PASSWORD)` with `POSTGRES_PASSWORD` from `inClusterPostgres.existingSecret` key `password`; `STUDIO_REDIS_URL` from `externalRedis.existingSecret` key `url` when external, otherwise value using `$(REDIS_PASSWORD)` with `REDIS_PASSWORD` from `inClusterRedis.existingSecret` key `password`; `STUDIO_S3_BUCKET`, `STUDIO_S3_REGION`, `STUDIO_MODEL_CATALOG`, `STUDIO_POLICY_FILE` as values.
- `deploy/helm/ai-video-studio/templates/worker.yaml`: render the worker Deployment with init container identical to API, `strategy.rollingUpdate: {maxSurge: 0, maxUnavailable: 1}`, `terminationGracePeriodSeconds: 90`, probes, resources, restricted security context, same secret env.
- `deploy/helm/ai-video-studio/templates/frontend.yaml`: render the frontend Deployment and ClusterIP Service on `frontend.port`; when `ingress.enabled` render an Ingress in this file. Pod restricted, resources, probes.
- `deploy/helm/ai-video-studio/templates/postgres.yaml`: when `inClusterPostgres` is present render a Deployment and Service named `postgres`; `POSTGRES_PASSWORD` from `inClusterPostgres.existingSecret` key `password`; one `emptyDir` with `sizeLimit: 1Gi`; NetworkPolicy selecting `component: postgres` with ingress only from `component: api` and `component: worker`.
- `deploy/helm/ai-video-studio/templates/redis.yaml`: same shape for Redis, Service `redis`, `REDIS_PASSWORD` from `inClusterRedis.existingSecret` key `password`, `emptyDir` with `sizeLimit`, NetworkPolicy ingress only from api and worker.
- `deploy/helm/ai-video-studio/templates/litellm.yaml`: when `litellmProxy.enabled` render a ConfigMap from `.Files.Get "files/litellm.yaml"`, a Deployment, and a Service with `metadata.name: litellm`; when disabled render no Service named `litellm`.
- `deploy/helm/ai-video-studio/templates/disruption.yaml`: for api, worker and frontend render a `policy/v1` PodDisruptionBudget with `minAvailable: 1` only when that workload’s `replicas > 1`, selecting that workload’s `selectorLabels`.
- `deploy/helm/ai-video-studio/templates/storageclass.yaml`: render a `storage.k8s.io/v1` StorageClass named `{{ include "ai-video-studio.fullname" . }}-gp3`, provisioner `ebs.csi.aws.com`, `parameters: {type: gp3, encrypted: "true"}`, `volumeBindingMode: WaitForFirstConsumer`.
- `deploy/helm/ai-video-studio/templates/NOTES.txt`: state the release name, required existing Secrets, and the `helm status` command.
- `docker-compose.yml`: in the service with `profiles: [litellm]`, change the config volume source to `deploy/helm/ai-video-studio/files/litellm.yaml`; keep the target unchanged.
- `.env.example`: change any `deploy/litellm/config.yaml` path to `deploy/helm/ai-video-studio/files/litellm.yaml`; make no other change.
- `pyproject.toml`: in `[tool.pytest.ini_options]` add `"helm: checks that render the Helm chart"` to `markers`.
- `.github/workflows/ci.yml`: add job `chart` with steps that run `helm lint --strict deploy/helm/ai-video-studio`; run `helm template studio deploy/helm/ai-video-studio -f deploy/helm/ai-video-studio/ci/default-values.yaml | kubeconform -strict -summary`; run the same with `ci/external-values.yaml`; run `python -m pytest -m helm`. Install Helm, Python, project dependencies and kubeconform in steps before those commands. Do not add any deploy command.
- `tests/deploy/__init__.py`: empty package marker.
- `tests/deploy/conftest.py`: define `CHART = Path("deploy/helm/ai-video-studio")`, `DEFAULT_VALUES`, `EXTERNAL_VALUES`, `def render(*values: Path, set_values: dict[str, str] | None = None, is_upgrade: bool = False) -> list[dict]`, and `def render_failure(...) -> tuple[int, str]`. `render` runs `helm template studio <CHART> -f <each values>` plus `--set key=value` and `--is-upgrade`, parses with `yaml.safe_load_all`, and returns only non-empty documents. `render_failure` returns `(returncode, stdout + stderr)`.
- `tests/deploy/test_chart.py`: `pytestmark = pytest.mark.helm`; add the chart tests listed below.
- `tests/test_compose.py`: add `test_litellm_profile_mounts_chart_file_and_old_file_is_gone`.
- `tests/test_ci.py`: add `test_chart_job_lints_renders_and_tests`.

**Definition of done:**
- [ ] `tests/deploy/test_chart.py::test_lint_is_strict` (behaviour 6): runs `helm lint --strict deploy/helm/ai-video-studio`; asserts returncode 0 and `[WARNING]` not in output.
- [ ] `tests/deploy/test_chart.py::test_ci_value_files_render_valid_yaml` (7): renders with `ci/default-values.yaml` and `ci/external-values.yaml`; asserts every non-empty document has `apiVersion` and `kind`.
- [ ] `tests/deploy/test_chart.py::test_unknown_values_are_refused` (8): writes `unknownKey: 1` to `tmp_path`; `render_failure`; asserts non-zero and `unknownKey` in output.
- [ ] `tests/deploy/test_chart.py::test_exactly_one_database_is_required` (9): one values file with both `inClusterPostgres` and `externalDatabase`, one with both null; each `render_failure` is non-zero and contains `exactly one database must be chosen`.
- [ ] `tests/deploy/test_chart.py::test_exactly_one_redis_is_required` (10): same for `inClusterRedis`/`externalRedis`, message `exactly one Redis must be chosen`.
- [ ] `tests/deploy/test_chart.py::test_no_secret_is_rendered` (11): renders both CI files; asserts no document has `kind: Secret`.
- [ ] `tests/deploy/test_chart.py::test_outside_access_requires_auth_existing_secret` (12): temporary values with `frontend.service.type: NodePort` and with `ingress.enabled: true`; with empty `auth.existingSecret` each render fails and output names `auth.existingSecret`; with `auth.existingSecret: studio-api-token` both render successfully.
- [ ] `tests/deploy/test_chart.py::test_migration_job_tracks_revision_without_hook` (13): renders default and `is_upgrade=True`; finds the `kind: Job` documents; asserts names differ and neither has a `helm.sh/hook` annotation.
- [ ] `tests/deploy/test_chart.py::test_api_and_worker_wait_for_migrations` (14): reads the api and worker pod specs; asserts each has an init container whose `args` contains `studio.migrate` and `--wait`.
- [ ] `tests/deploy/test_chart.py::test_rollout_order_and_worker_grace` (15): asserts api Deployment `strategy.rollingUpdate.maxUnavailable == 0`, worker Deployment `strategy.rollingUpdate.maxSurge == 0`, and worker pod `terminationGracePeriodSeconds == 90`.
- [ ] `tests/deploy/test_chart.py::test_empty_dir_volumes_have_size_limit` (16): loops every pod spec volume; every `emptyDir` has a truthy `sizeLimit`.
- [ ] `tests/deploy/test_chart.py::test_container_security_token_resources_and_probes` (17,18,19,20): for every container including init, asserts `securityContext.runAsNonRoot: true`, `readOnlyRootFilesystem: true`, `seccompProfile.type: RuntimeDefault`, `capabilities.drop` contains `ALL`, `resources.requests` and `resources.limits`; every pod spec has `automountServiceAccountToken: false`; api and worker app containers each have `readinessProbe` and `livenessProbe`.
- [ ] `tests/deploy/test_chart.py::test_pdb_only_above_one_replica` (21): renders with `api.replicas=2`; asserts a PodDisruptionBudget selects api pods; renders with every workload replica equal to 1; asserts no PodDisruptionBudget is rendered.
- [ ] `tests/deploy/test_chart.py::test_network_policies` (22,23): renders default CI values; asserts a NetworkPolicy selects Postgres with ingress only from api and worker pods, a NetworkPolicy selects Redis with ingress only from api and worker pods, and a NetworkPolicy selects api with ingress only from frontend pods.
- [ ] `tests/deploy/test_chart.py::test_litellm_service_is_named_litellm` (24): renders with `litellmProxy.enabled=true`; asserts one Service has `metadata.name == "litellm"`; renders disabled and asserts no Service named `litellm`.
- [ ] `tests/test_compose.py::test_litellm_profile_mounts_chart_file_and_old_file_is_gone` (25): loads `docker-compose.yml`; finds the service with `profiles` containing `litellm`; asserts a volume source contains `deploy/helm/ai-video-studio/files/litellm.yaml`; asserts `Path("deploy/litellm/config.yaml").exists()` is false.
- [ ] `tests/test_ci.py::test_chart_job_lints_renders_and_tests` (27): loads `.github/workflows/ci.yml`; asserts `jobs.chart.steps` run commands containing `helm lint --strict deploy/helm/ai-video-studio`, `helm template` with both CI value files, `kubeconform`, and `pytest -m helm`.
- [ ] CLI check (26): `python -m pytest -m helm --collect-only` exits 0, collects `tests/deploy/test_chart.py`, and produces no unknown-marker warning.

**Verify:**
```bash
python -m pytest -m helm tests/deploy/test_chart.py -v
python -m pytest tests/test_compose.py tests/test_ci.py -v
python -m pytest -m helm --collect-only
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: EKS script, values, Makefile targets and runbook
<!-- phase: 3 -->
<!-- targets: scripts/eks.sh, deploy/helm/eks.yaml, Makefile, .gitignore, tests/deploy/test_eks.py, docs/deploy-eks.md, README.md -->
<!-- frozen: deploy/helm/ai-video-studio/**, tests/deploy/__init__.py, tests/deploy/conftest.py, tests/deploy/test_chart.py, tests/test_compose.py, tests/test_ci.py, src/studio/migrate.py, src/studio/graph/checkpointer.py, src/studio/artifacts/s3.py, tests/graph/test_checkpointer.py, tests/artifacts/test_factory.py -->

**Goal:** one operator can run `scripts/eks.sh connect|push|deploy|undeploy` through `deploy/kubeconfig`, every required `make` target exists, the EKS values render an encrypted gp3 class and only secret-backed env, and the runbook tears down in the right order.

**Changes:**
- `scripts/eks.sh`: executable Bash with `set -euo pipefail`. Compute `ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"`, `KUBECONFIG="$ROOT/deploy/kubeconfig"`, `CHART="$ROOT/deploy/helm/ai-video-studio"`, `EKS_VALUES="$ROOT/deploy/helm/eks.yaml"`, `VALUES="$ROOT/deploy/helm/values-eks.yaml"`, `MINE="$ROOT/deploy/helm/values-mine.yaml"`, `RELEASE="${EKS_RELEASE:-ai-video-studio}"`. Dispatch exactly one argument: `connect`, `push`, `deploy`, `undeploy`; anything else prints usage and exits 2.
- `connect`: choose `cluster="${EKS_CLUSTER_NAME:-$(aws eks list-clusters --query 'clusters[0]' --output text)}"` and run `aws eks update-kubeconfig --kubeconfig "$KUBECONFIG" --name "$cluster"`. It must not call `kubectl` or `helm`.
- `push`: run `dirty="$(git -C "$ROOT" status --porcelain --untracked-files=all)"`; if non-empty, print each path and exit 1 before any `docker push`. Set `tag="$(git -C "$ROOT" rev-parse HEAD)"`. Read `images.api.repository`, `images.worker.repository`, `images.frontend.repository` from `$VALUES` with a short `python - "$VALUES"` YAML reader and print `name<TAB>repository`. For each name/repository: `image="$repo:$tag"`; if `docker manifest inspect "$image" >/dev/null 2>&1` succeeds, print that it is already pushed and skip; otherwise `docker build --target <api|worker> -t "$image" -f "$ROOT/docker/studio.Dockerfile" "$ROOT"` or `docker build --target frontend -t "$image" -f "$ROOT/docker/frontend.Dockerfile" "$ROOT"`, then `docker push "$image"`.
- `deploy`: require a clean tree with the same `git status` check; set `tag="$(git -C "$ROOT" rev-parse HEAD)"`; run `helm --kubeconfig "$KUBECONFIG" upgrade --install "$RELEASE" "$CHART" -f "$EKS_VALUES" -f "$VALUES" --set "images.tag=$tag"`; append `-f "$MINE"` only when `$MINE` exists.
- `undeploy`: run `helm --kubeconfig "$KUBECONFIG" uninstall "$RELEASE" --ignore-not-found`; then loop until `kubectl --kubeconfig "$KUBECONFIG" get pvc -o name` prints nothing, using `EKS_UNDEPLOY_TIMEOUT_SECONDS` default `600` and `EKS_UNDEPLOY_POLL_SECONDS` default `5`; on timeout print remaining PVC names to stderr and exit 1.
- `deploy/helm/eks.yaml`: chart values with `inClusterPostgres: null`, `externalDatabase.existingSecret: studio-database`, `inClusterRedis: null`, `externalRedis.existingSecret: studio-redis`, `auth.existingSecret: studio-api-token`, `storage.bucket: studio-films`, `storage.region: us-east-1`. Do not put secret values in this file.
- `Makefile`: add `.PHONY: eks-connect eks-push eks-deploy eks-undeploy deploy`; targets `eks-connect: ./scripts/eks.sh connect`, `eks-push: ./scripts/eks.sh push`, `eks-deploy: ./scripts/eks.sh deploy`, `eks-undeploy: ./scripts/eks.sh undeploy`; add `deploy: eks-deploy` as the intent’s `make deploy` entry point; list all five in `help`.
- `.gitignore`: add exactly `deploy/helm/values-mine.yaml`.
- `docs/deploy-eks.md`: write the runbook with sections in this order: what it costs per hour; `terraform -chdir=infra/terraform apply`; `make helm-values`; `make eks-connect`; create Secrets with `kubectl --kubeconfig deploy/kubeconfig create secret generic studio-api-token --from-literal=api-token=...`, `studio-database` with key `url`, `studio-redis` with key `url`; `make eks-push`; `make eks-deploy` (also show `scripts/eks.sh deploy`); `make smoke`; letting others in with `auth.existingSecret` and an Ingress or non-ClusterIP Service; later changes with `make eks-push` and `make eks-deploy`; teardown with `scripts/eks.sh undeploy` or `make eks-undeploy`, then `terraform -chdir=infra/terraform destroy`, then `kubectl --kubeconfig deploy/kubeconfig get pvc -A` and a statement that no PersistentVolumeClaim remains. State that nothing deploys by itself.
- `README.md`: add a short “Run it on EKS” section pointing at `deploy/helm/ai-video-studio` and `docs/deploy-eks.md`, and mentioning only `make` targets that exist.
- `tests/deploy/test_eks.py`: add the script, Makefile, gitignore, EKS values, runbook and workflow tests listed below. Use `tmp_path` to create a temporary git repo and copy `scripts/eks.sh` into it; create `deploy/helm/values-eks.yaml` with `images.{api,worker,frontend}.repository`; create `deploy/helm/eks.yaml` and the chart directory. Put executable stubs named `aws`, `kubectl`, `helm`, `docker` and `sleep` in a temporary `bin` directory, prepend it to `PATH`, and have each stub append its arguments to a log file.

**Definition of done:**
- [ ] `tests/deploy/test_eks.py::test_script_uses_only_deploy_kubeconfig` (32): runs each of `connect`, `push`, `deploy`, `undeploy` in the temporary repo with stubs; reads the log; asserts every line beginning `kubectl` and every line beginning `helm` contains `--kubeconfig <repo>/deploy/kubeconfig`.
- [ ] `tests/deploy/test_eks.py::test_push_refuses_untracked_and_modified` (33): in the temporary clean repo, creates an untracked file, runs `push`, asserts non-zero, output names the path, and the log contains no `docker push`; repeats with a modified tracked file.
- [ ] `tests/deploy/test_eks.py::test_push_tags_with_head_and_skips_existing` (34): clean repo; stub `docker manifest inspect` fails; runs `push`; asserts `docker push` was called with each repository and `git rev-parse HEAD`; then makes `manifest inspect` succeed and runs again; asserts no new `docker push` and exit 0.
- [ ] `tests/deploy/test_eks.py::test_deploy_uses_chart_eks_values_and_head_tag` (35): clean repo; runs `deploy`; asserts the helm log has `upgrade --install`, the chart path, `deploy/helm/eks.yaml`, `images.tag=<HEAD>`, and the deploy kubeconfig.
- [ ] `tests/deploy/test_eks.py::test_undeploy_waits_for_pvc_removal` (36): kubectl stub prints one PVC on the first `get pvc -o name` and nothing on the second; sets `EKS_UNDEPLOY_TIMEOUT_SECONDS=5` and `EKS_UNDEPLOY_POLL_SECONDS=0`; asserts exit 0 and two PVC calls. Then a stub that always prints one PVC with timeout `0`; asserts non-zero.
- [ ] `tests/deploy/test_eks.py::test_make_targets_run_eks_subcommands` (37): runs `make -n eks-connect`, `make -n eks-push`, `make -n eks-deploy`, `make -n eks-undeploy` from the repository root; each output contains `scripts/eks.sh` and the matching subcommand.
- [ ] `tests/deploy/test_eks.py::test_eks_values_render_encrypted_gp3_and_secret_refs` (28): uses `render` from `tests/deploy/conftest.py` with `deploy/helm/eks.yaml` plus a temporary values file containing the three image repositories; asserts a StorageClass has `parameters.type == "gp3"` and `parameters.encrypted == "true"`; asserts every rendered environment variable named `STUDIO_API_TOKEN`, `STUDIO_DATABASE_URL`, `STUDIO_REDIS_URL` has `valueFrom.secretKeyRef` and no `value`.
- [ ] `tests/deploy/test_eks.py::test_runbook_orders_teardown_and_checks_pvc` (29): reads `docs/deploy-eks.md`; asserts the index of `scripts/eks.sh undeploy` is less than the index of `terraform destroy`; asserts a later `kubectl --kubeconfig deploy/kubeconfig get pvc` and a no-PersistentVolumeClaim statement appear after `terraform destroy`.
- [ ] `tests/deploy/test_eks.py::test_runbook_and_readme_only_name_existing_make_targets` (30): regex `make\s+([A-Za-z0-9_-]+)` over `docs/deploy-eks.md` and `README.md`; regex `^([A-Za-z0-9_-]+):` over `Makefile`; asserts every mentioned target is defined.
- [ ] `tests/deploy/test_eks.py::test_values_mine_is_git_ignored` (31): runs `git check-ignore deploy/helm/values-mine.yaml` from the repository root; asserts exit 0 and the path in stdout.
- [ ] `tests/deploy/test_eks.py::test_no_workflow_deploys` (38): reads every file under `.github/workflows/`; asserts none contains `terraform apply`, `kubectl`, `helm install`, `helm upgrade` or `scripts/eks.sh`.

**Verify:**
```bash
python -m pytest tests/deploy/test_eks.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- LangGraph’s checkpoint table names or setup behaviour differ from `checkpoint_migrations`, `checkpoints`, `checkpoint_blobs`, `checkpoint_writes`; Phase 1’s `test_has_checkpoint_tables_checks_langgraph_tables` and the postgres catch-up test catch that.
- `helm template --is-upgrade` does not change `.Release.Revision`; Phase 2’s migration Job test catches it, and the render helper is the only place to fix the invocation.
- Helm deep-merging keeps a default in-cluster database/Redis when an external values file tries to null it; Phase 2’s exactly-one tests catch this.
- The compose litellm service name or mount target differs from the planned rule; Phase 2’s compose test catches it by finding the service by profile and checking the source path.
- The workflow’s existing jobs already contain a forbidden deploy command; Phase 3’s `test_no_workflow_deploys` catches it.
- The script’s temporary-repo stubs do not match real `git` dirty-tree output; Phase 3’s untracked and modified tests catch it.
- The runbook mentions a `make` target the Makefile does not define, or names `make deploy` without the planned alias; Phase 3’s target-existence test catches it.
- Postgres-marked migration tests skip on machines without `STUDIO_TEST_POSTGRES_URL`; the repository’s existing `postgres` CI job must run them, while the refusing-URL, no-flag and table-inspector tests still prove the wait and check locally.

## Open questions
- **Checkpoint table names:** assumed `checkpoint_migrations`, `checkpoints`, `checkpoint_blobs` and `checkpoint_writes`, matching LangGraph’s Postgres saver. If the installed version writes different names, `has_checkpoint_tables` and its test are the only places to adjust.
- **Chart values sub-structure:** the spec fixes the top-level keys but not `models`, `api`, `worker`, `frontend`, `ingress`, `litellmProxy` or `inClusterRedis` inner shape. The plan assumes the fields listed in Phase 2 and adds `api.service.type` and `frontend.service.type` solely to detect outside access; no spec behaviour depends on other unlisted inner keys.
- **`connect` cluster discovery:** assumed one EKS cluster, or `EKS_CLUSTER_NAME` set; otherwise the script uses the first `aws eks list-clusters` result. The runbook states this.
- **`undeploy` wait:** assumed a fixed default wait of 600 seconds, polled every 5 seconds, with `EKS_UNDEPLOY_TIMEOUT_SECONDS` and `EKS_UNDEPLOY_POLL_SECONDS` overrides so tests can avoid real sleeping.
- **`make deploy`:** the spec requires `eks-connect`, `eks-push`, `eks-deploy` and `eks-undeploy`; the plan also adds `deploy: eks-deploy` so the intent’s `make deploy` is a real target and the runbook can name it.
- **Chart version and release name:** `Chart.yaml` uses version `0.1.0`, and the runbook uses release name `ai-video-studio`; neither is fixed by the facts.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/016-agentos-piece-16-helm-ci-and/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/016-agentos-piece-16-helm-ci-and`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

