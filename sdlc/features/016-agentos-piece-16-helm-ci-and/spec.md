<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-4.md#conventions-from-microservices-lab,docs/phase-4.md#piece-16@8ee3119 -->
## Summary

Adds the Kubernetes-facing prerequisites to the studio (`migrate --wait`, LangGraph's `has_checkpoint_tables`, regional `us-east-1` S3 links), a self-contained Helm chart at `deploy/helm/ai-video-studio` proven by a new `chart` CI job, and `scripts/eks.sh` plus `deploy/helm/eks.yaml` and `docs/deploy-eks.md` so one operator can go from the Terraform cluster to a running film on EKS and back to nothing. Nothing here provisions a cluster, deploys from CI, or changes studio behaviour outside migration, the S3 endpoint, Helm and the deployment files.

## Behaviour

1. **Migration waits.** Given a database URL that refuses connections, when `python -m studio.migrate --wait` starts, then it writes a line saying it is waiting for the database, that line carries no password, and the process is still running after it.

2. **Migration changes nothing when current.** Given a database already at every Alembic head with LangGraph's `checkpoint_migrations` current and `has_checkpoint_tables` true, when `python -m studio.migrate --wait` runs, then it exits 0 and every revision row and `checkpoint_migrations` row is unchanged.

3. **Migration brings an empty database up to date.** Given a reachable database with no studio tables, when `python -m studio.migrate --wait` runs, then it exits 0, every Alembic revision is applied, and `has_checkpoint_tables` returns true afterwards.

4. **Migration without `--wait` keeps today's behaviour.** Given a database that refuses connections, when `python -m studio.migrate` runs without `--wait`, then it exits non-zero without ever writing the wait line.

5. **S3 links are regional.** Given a store built as `S3ArtifactStore(make_s3_client("us-east-1", None), "bucket")`, when `presign_get("key", 60)` is called, then the returned URL's host is under `s3.us-east-1.amazonaws.com`.

6. **The chart lints strictly.** Given `deploy/helm/ai-video-studio`, when `helm lint --strict deploy/helm/ai-video-studio` runs, then it exits 0 and its output contains no `[WARNING]`.

7. **The chart renders both CI value sets.** Given each of `ci/default-values.yaml` and `ci/external-values.yaml`, when `helm template` renders the chart with it, then it exits 0 and every rendered document parses as YAML with `apiVersion` and `kind`.

8. **Unknown values are refused.** Given a values file containing `unknownKey: 1`, when `helm template` renders the chart with it, then it exits non-zero and its output names `unknownKey`.

9. **Exactly one database.** Given a values file that sets both `inClusterPostgres` and `externalDatabase`, when the chart is rendered, then it fails with a message saying exactly one database must be chosen; given one that sets neither, it fails with the same message.

10. **Exactly one Redis.** Given a values file that sets both `inClusterRedis` and `externalRedis`, when the chart is rendered, then it fails with a message saying exactly one Redis must be chosen; given one that sets neither, it fails with the same message.

11. **The chart never makes a Secret.** Given either CI values file, when the chart is rendered, then no rendered document has `kind: Secret`.

12. **Outside access needs the token secret.** Given a values file whose render exposes a Service of a `type` other than `ClusterIP`, or enables an Ingress, when `auth.existingSecret` is empty, then rendering fails with a message naming `auth.existingSecret`; given `auth.existingSecret` is set, rendering succeeds.

13. **One migration Job per revision, not a hook.** Given two renders that differ only in `.Release.Revision`, when each is rendered, then the migration Job's `metadata.name` differs between them, and neither Job carries a `helm.sh/hook` annotation.

14. **Pods wait for the migration.** Given a render, when the api and worker pod specs are read, then each has an init container whose arguments contain `studio.migrate` and `--wait`.

15. **Rollout order and grace.** Given a render, then the api Deployment's strategy sets `maxUnavailable: 0`, the worker Deployment's strategy sets `maxSurge: 0`, and the worker pod sets `terminationGracePeriodSeconds: 90`.

16. **Scratch disk is limited.** Given a render, then every `emptyDir` volume declares a `sizeLimit`.

17. **Containers are restricted.** Given a render, then every container sets `runAsNonRoot: true`, `readOnlyRootFilesystem: true`, `seccompProfile.type: RuntimeDefault`, and drops `ALL` capabilities.

18. **No Kubernetes token.** Given a render, then every pod spec sets `automountServiceAccountToken: false`.

19. **Probes.** Given a render, then the api and worker containers each declare a `readinessProbe` and a `livenessProbe`.

20. **Requests and limits.** Given a render, then every container declares `resources.requests` and `resources.limits`.

21. **PodDisruptionBudget only above one replica.** Given a values file that renders a workload with two replicas, when the chart is rendered, then a PodDisruptionBudget exists that selects that workload's pods; given every workload is rendered with one replica, then no PodDisruptionBudget is rendered.

22. **Only the app reaches Postgres and Redis.** Given the default CI values, when the chart is rendered, then a NetworkPolicy selects the Postgres pods with ingress only from the api and worker pods, and a NetworkPolicy selects the Redis pods with ingress only from the api and worker pods.

23. **Only the frontend reaches the API.** Given a render, then a NetworkPolicy selects the api pods with ingress only from the frontend pods.

24. **The proxy Service is named `litellm`.** Given a values file with `litellmProxy` enabled, when the chart is rendered, then a Service whose `metadata.name` is exactly `litellm` is rendered; given `litellmProxy` is disabled, then no Service named `litellm` is rendered.

25. **Compose mounts the chart's proxy file.** Given `docker-compose.yml`, when the `litellm` profile's service definition is read, then its config volume mounts `deploy/helm/ai-video-studio/files/litellm.yaml`, and `deploy/litellm/config.yaml` no longer exists.

26. **`pytest -m helm` selects the chart tests.** Given the registered marker `helm`, when `pytest -m helm --collect-only` runs, then it exits 0 without an unknown-marker warning and collects the tests in `tests/deploy/test_chart.py`.

27. **CI has the `chart` job.** Given `.github/workflows/ci.yml`, when it is read, then it defines a job `chart` whose steps run `helm lint --strict`, run `helm template` with `ci/default-values.yaml` and with `ci/external-values.yaml` and pipe each render to `kubeconform`, and run `pytest -m helm`.

28. **The EKS values render an encrypted gp3 class and no plaintext secrets.** Given `deploy/helm/eks.yaml` and the image repositories, when the chart is rendered with it, then rendering exits 0, the output contains a StorageClass whose parameters include `type: gp3` and `encrypted: "true"`, and every rendered environment variable for the API token or a password or URL takes its value from `secretKeyRef`, never from `value`.

29. **The runbook tears down in order.** Given `docs/deploy-eks.md`, when it is read, then the step running `scripts/eks.sh undeploy` appears before the step running `terraform destroy`, and a later step checks that no PersistentVolumeClaim remains.

30. **The runbook only names targets that exist.** Given every `make <target>` mentioned in `docs/deploy-eks.md` and `README.md`, when each is checked against the root `Makefile`, then every one of them is a defined target.

31. **`values-mine.yaml` is ignored.** Given a file `deploy/helm/values-mine.yaml`, when `git check-ignore deploy/helm/values-mine.yaml` runs, then it reports the path as ignored.

32. **The script only meets one cluster.** Given recording stubs for `aws`, `kubectl`, `helm` and `docker` on `PATH`, when each of `scripts/eks.sh connect|push|deploy|undeploy` runs, then every `kubectl` and every `helm` invocation the script makes carries `--kubeconfig <repo>/deploy/kubeconfig`.

33. **`push` refuses work that is in no commit.** Given a working tree with an untracked file, and separately one with a modified tracked file, when `scripts/eks.sh push` runs, then it exits non-zero, its output names the offending path, and no `docker push` is called.

34. **`push` tags with the commit and leaves an existing tag alone.** Given a clean working tree, when `scripts/eks.sh push` runs, then each image named by `deploy/helm/values-eks.yaml` is pushed tagged with `git rev-parse HEAD`; given the registry's stub already reports that tag, then that image is not pushed and the script exits 0.

35. **`deploy` installs the release at the commit tag.** Given a clean working tree, when `scripts/eks.sh deploy` runs, then `helm upgrade --install` is called with the chart, `deploy/helm/eks.yaml` and `images.tag` set to `git rev-parse HEAD`.

36. **`undeploy` waits for the disks.** Given a stub `kubectl` that lists one PersistentVolumeClaim on its first call and none on its second, when `scripts/eks.sh undeploy` runs, then it exits 0 after the second call; given the claim is listed on every call past the script's timeout, then it exits non-zero.

37. **Each subcommand has a make target.** Given the root `Makefile`, then `make -n eks-connect`, `make -n eks-push`, `make -n eks-deploy` and `make -n eks-undeploy` each print a command containing `scripts/eks.sh` and the matching subcommand.

38. **Nothing deploys by itself.** Given every file under `.github/workflows/`, when it is read, then no step runs `terraform apply`, `kubectl`, `helm install`, `helm upgrade` or `scripts/eks.sh`.

39. **The existing suites still pass.** Given the change, when `python -m pytest -q` and `npm test` run, then they pass.

## Interfaces

### Migration and checkpointer

`src/studio/migrate.py` — no new function name; the module's command line gains one flag:

```text
python -m studio.migrate            # as today: create the tables, do not wait
python -m studio.migrate --wait     # wait for the database, then bring it to current
main() -> None                      # signature unchanged
```

`src/studio/graph/checkpointer.py` — add, beside the two functions already there:

```python
def has_checkpoint_tables(settings: Settings) -> bool
```

`open_checkpointer(settings: Settings) -> Iterator[BaseCheckpointSaver[str]]` and `make_checkpoint_tables(settings: Settings) -> None` are unchanged.

### Artifacts

`src/studio/artifacts/s3.py` — signature unchanged; the client it returns is built with botocore's regional setting:

```python
def make_s3_client(region: str | None, endpoint: str | None, *, patient: bool = True) -> "S3Client"
# the client is constructed with Config(s3={"us_east_1_regional_endpoint": "regional"})
```

`S3ArtifactStore.__init__(self, client, bucket, presign_client=None, prober=None)`, `presign_get(self, key: str, expires_seconds: int, *, save_as: str | None = None) -> str` and the other members are unchanged.

### Chart files — `deploy/helm/ai-video-studio/`

```text
Chart.yaml                  name: ai-video-studio
.helmignore
values.yaml
values.schema.json          defines exactly the keys below; every other key fails validation
ci/default-values.yaml      in-cluster Postgres and Redis, ClusterIP services
ci/external-values.yaml     externalDatabase and externalRedis
files/litellm.yaml          moved from deploy/litellm/config.yaml, which is deleted
templates/_helpers.tpl
templates/checks.yaml       the two "exactly one" failures
templates/serviceaccount.yaml
templates/migrate.yaml      Job; metadata.name contains .Release.Revision; no helm.sh/hook
templates/api.yaml
templates/api-policy.yaml
templates/worker.yaml
templates/frontend.yaml
templates/postgres.yaml
templates/redis.yaml
templates/litellm.yaml      Service metadata.name: litellm
templates/disruption.yaml
templates/storageclass.yaml
templates/NOTES.txt
```

Top-level values keys, exactly as the design names them; the Secret keys are the only inner keys the design fixes:

```text
images.tag
images.api.repository
images.worker.repository
images.frontend.repository
serviceAccount.name
storage.bucket, storage.region
auth.existingSecret                # Secret key: api-token
models
api
worker
frontend
ingress
inClusterPostgres.existingSecret   # Secret key: password
externalDatabase.existingSecret    # Secret key: url
externalRedis.existingSecret       # Secret key: url
inClusterRedis
litellmProxy
```

The sub-structure of `models`, `api`, `worker`, `frontend`, `ingress`, `storage`, `litellmProxy` and `inClusterRedis` is not given by the facts; see Open questions.

### Compose

`docker-compose.yml` — the `litellm` profile's service mounts `deploy/helm/ai-video-studio/files/litellm.yaml`; `deploy/litellm/config.yaml` is removed. `tests/test_compose.py` gains the rule for that mount.

### CI and pytest

`.github/workflows/ci.yml` — new job `chart`, whose steps run `helm lint --strict`, `helm template` with `ci/default-values.yaml` and with `ci/external-values.yaml` piped to `kubeconform`, and `pytest -m helm`.

`pyproject.toml` — the pytest configuration registers the marker `helm`.

### EKS script, values and docs

`scripts/eks.sh` — one argument, one of:

```text
scripts/eks.sh connect
scripts/eks.sh push
scripts/eks.sh deploy
scripts/eks.sh undeploy
```

It reads `deploy/kubeconfig` and nothing else for cluster access, and reads `images.api.repository`, `images.worker.repository` and `images.frontend.repository` from `deploy/helm/values-eks.yaml` for `push` and `deploy`.

`Makefile` — targets `eks-connect`, `eks-push`, `eks-deploy`, `eks-undeploy`, each running `scripts/eks.sh` with the matching subcommand, listed by `help`.

`deploy/helm/eks.yaml` — a values file: the encrypted gp3 StorageClass, and the Secret names for `auth.existingSecret`, the chosen database's `existingSecret` and the chosen Redis's `existingSecret`.

`.gitignore` — the line `deploy/helm/values-mine.yaml`.

`docs/deploy-eks.md` — the runbook. `README.md` — a pointer to the chart and the runbook.

### Tests

```text
tests/graph/test_checkpointer.py        has_checkpoint_tables, the --wait no-op and catch-up
tests/artifacts/test_factory.py         the regional presigned URL
tests/deploy/__init__.py
tests/deploy/conftest.py                shared helpers for rendering the chart
tests/deploy/test_chart.py              every chart criterion, marked helm
tests/deploy/test_eks.py                every scripts/eks.sh, Makefile and runbook criterion
tests/test_compose.py                   the moved litellm file
tests/test_ci.py                        the chart job
```

## Out of scope

- Applying Terraform to a real AWS account from any pipeline, test or script; provisioning a cluster.
- Deploying from CI, or from any workflow, at all.
- Adding `kubeconform`, `terraform` or cluster access to the phase-verification machines.
- Any change to studio behaviour outside `src/studio/migrate.py`, `src/studio/graph/checkpointer.py` and `src/studio/artifacts/s3.py` — no API, domain, store, worker, graph, gateway or frontend behaviour changes.
- Creating Kubernetes Secrets from values, or installing the migration as a Helm hook.
- Changing `scripts/helm_values.py` or `infra/terraform/`.
- The v1 exclusions: an OPA sidecar, a Temporal cluster, an MCP server, Terraform-managed RDS or ElastiCache, and user accounts.

## Open questions

None of these change the intent; each is the assumption the plan should take where the design names a thing but not its shape.

1. **`has_checkpoint_tables` signature.** The design names the check but not its parameters; assumed `has_checkpoint_tables(settings: Settings) -> bool`, reading `checkpoint_migrations` and the checkpoint tables the way `make_checkpoint_tables` writes them.
2. **How a database or Redis is turned on.** No `enabled` flag is named; assumed an object is enabled by being present in the values (`inClusterPostgres` or `externalDatabase`, `inClusterRedis` or `externalRedis`), and that `values.schema.json` models it that way.
3. **Values sub-structure.** `models`, `api`, `worker`, `frontend`, `ingress`, `storage`, `litellmProxy`, `inClusterRedis.existingSecret` (the design fixes only the keys `password` for `inClusterPostgres` and `url` for the two external ones) and the containers' ports are not in the facts; assumed `api.replicas`, `worker.replicas`, `frontend.replicas`, `resources`, a port per workload, `ingress.enabled`, `litellmProxy.enabled`, and the key `password` for `inClusterRedis.existingSecret`.
4. **How the pods wait.** The design says the api and worker wait "with `--wait`"; assumed each renders an init container running `python -m studio.migrate --wait`.
5. **`make` target names.** Not given; assumed `eks-connect`, `eks-push`, `eks-deploy`, `eks-undeploy`.
6. **What `deploy` and `push` read.** Assumed `deploy` passes `deploy/helm/eks.yaml`, `deploy/helm/values-eks.yaml` and, when it exists, `deploy/helm/values-mine.yaml`, and sets `images.tag` to `git rev-parse HEAD`; assumed `push` takes the repositories from `deploy/helm/values-eks.yaml`.
7. **`undeploy`'s namespace and timeout.** Not given; assumed it works in the namespace of the current context in `deploy/kubeconfig`, and that the wait has a fixed timeout after which it exits non-zero.
8. **`--wait`'s patience.** Assumed it retries at a fixed interval with no overall deadline, and says what it waits for once per attempt, without credentials.
9. **Chart version and release name.** `Chart.yaml`'s version and the release name the runbook uses are not in the facts; the plan chooses them and the runbook states them.
10. **`.env.example`.** The design lists it in this piece but does not say what changes; assumed nothing in the intent adds a variable, so it is touched only if it names a path that moved.
