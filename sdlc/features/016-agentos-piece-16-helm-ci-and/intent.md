<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-4.md#conventions-from-microservices-lab,docs/phase-4.md#piece-16@c731b16 -->
# Intent: Helm, chart CI and the EKS runbook

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
An owner who has the studio’s Terraform cluster and images still cannot take the application from nothing to a running film on EKS and back to nothing without bespoke Kubernetes YAML, manual migration sequencing and ad-hoc notes. That costs time on every deployment, risks starting pods against a half-migrated database or exposing a service without the API token, and makes teardown easy to get wrong and leave paid resources behind.

## Outcome
An operator can install one self-contained Helm release for the studio, let CI prove the chart and its rendered objects, and use one script and runbook to connect to the Terraform-created EKS cluster, push immutable commit-tagged images, deploy, smoke-test, and remove the release and its disks in the right order. The Kubernetes-facing prerequisites are in place: migrations can wait for a database that is not answering yet, and S3 links use the regional `us-east-1` endpoint; the release keeps secrets out of values, permits exactly one database and one Redis, and defaults to restricted pods and network policy.

## Done when
- `python -m studio.migrate --wait` logs what it waits for and waits for a database that is not answering yet, then changes nothing when Alembic’s heads and LangGraph’s `checkpoint_migrations` are current and `has_checkpoint_tables` is satisfied; `python -m studio.migrate` keeps its current create-tables behaviour.
- S3 links name the region in `us-east-1` (`us_east_1_regional_endpoint: regional`) so films are fetched from the address the page allows.
- `deploy/helm/ai-video-studio` lints strictly, renders under `ci/default-values.yaml` and `ci/external-values.yaml` through `kubeconform`, rejects unknown values, refuses more or fewer than one database and one Redis with a clear message, takes secrets only from `existingSecret`, requires the token secret for outside access, creates one migration Job per revision that the API and worker wait for with `--wait`, rolls out a new API pod before an old one goes and an old worker before a new one with a 90-second grace, limits the scratch `emptyDir`, sets non-root/read-only/no-capabilities/`seccompProfile`/probes/requests/limits/no Kubernetes token/a PodDisruptionBudget when more than one replica/NetworkPolicies allowing only the app to Postgres and Redis and only the frontend to the API, names the proxy Service `litellm`, and CI’s job `chart` runs `helm lint --strict`, `helm template` through `kubeconform` and `pytest -m helm` on the rendered objects.
- `scripts/eks.sh connect | push | deploy | undeploy`, with corresponding `make` targets, uses only `deploy/kubeconfig`; `push` refuses files that are in no commit and leaves an existing tag alone; `undeploy` waits until the disks are gone.
- The EKS values file and runbook cover `terraform apply`, the way to the cluster, images, secrets, `make deploy`, a smoke test, the hourly cost, letting others in, later changes, and ordered teardown with a check that nothing is left; `deploy/helm/values-mine.yaml` is git-ignored, and nothing here deploys by itself.
- The existing tests still pass.

## Not in scope
Applying Terraform to a real AWS account from the pipeline, provisioning a cluster, deploying from CI, adding local `kubeconform`/`terraform`/cluster access to the phase-verification machines, changing studio behaviour outside the migration, S3, Helm and deployment files, and the v1 exclusions: an OPA sidecar, a Temporal cluster, an MCP server, Terraform-managed RDS or ElastiCache, and user accounts.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/design.md#rules-for-every-piece`
- `docs/design.md#facts-the-plan-must-not-guess`
- `docs/design.md#done`
- `docs/phase-4.md#conventions-from-microservices-lab`
- `docs/phase-4.md#piece-16`

