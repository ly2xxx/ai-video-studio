# Workflows, and the settings they need

Every file here is a caller. The engines behind `sdlc*.yml` and `vdlc-*.yml` live in other repositories; the
settings a caller needs live in this one, under **Settings → Secrets and variables → Actions** and
**Settings → Environments**.

| File | What it does | What you must set here |
| :-- | :-- | :-- |
| [ci.yml](ci.yml) | Every change: ruff, mypy, pytest and the evals; the same against a real Postgres and Redis; the page (lint, types, tests, build, and `schema.ts` regenerated to match the API); one film through compose; the chart; the Terraform | Nothing |
| [deploy.yml](deploy.yml) | The AWS infrastructure: `plan → apply`, and `destroy` | Two secrets, three variables, two environments — below |
| [sdlc.yml](sdlc.yml) | One run of the SDLC Pipeline: idea → intent → spec → plan → build → review → pull request | `OLLAMA_API_KEY`, `LLM_API_KEY`, `SDLC_PR_TOKEN`; `OLLAMA_MODEL`, `OLLAMA_THINK`, `OLLAMA_HOST` |
| [sdlc-phase.yml](sdlc-phase.yml) | Checks one phase's pull request against the plan before it merges | Nothing |
| [sdlc-trace.yml](sdlc-trace.yml) | One page per feature: every run, what was refused, what stands behind each requirement | Nothing |
| [vdlc-book.yml](vdlc-book.yml) | Makes a picture book from `cards/` | `OLLAMA_API_KEY`, the `vdlc-review` environment, the `vdlc` label |
| [vdlc-cartoon.yml](vdlc-cartoon.yml) | Turns a finished book into a cartoon | `OLLAMA_API_KEY`, the `vdlc-cartoon` label |

## deploy.yml: the infrastructure

Manual only: nothing is created by a commit, and nothing is destroyed without the word `destroy` and a second
person's approval.

```text
plan ──► apply   (environment aws-setup: waits for a reviewer)
destroy          (environment aws-destroy: waits for a reviewer, and for confirm=destroy)
```

It makes the cluster, the bucket, the registries and the service account, and stops there: it does not install
`deploy/helm/ai-video-studio`. The chart needs Secrets that a workflow should not invent — `studio-postgres`
with its password, and `api-token` as soon as the studio is reachable from outside the cluster. See
[docs/deploy-eks.md](../../docs/deploy-eks.md).

### Variables

**Settings → Secrets and variables → Actions → Variables.**

| Variable | Required | Default | What it is |
| :-- | :-- | :-- | :-- |
| `TF_STATE_BUCKET` | **yes** | — | The bucket that holds the state, for example `my-terraform-state`. It must exist already, and it must **not** be the studio's own bucket: that one goes with `terraform destroy`. |
| `PUBLIC_ACCESS_CIDRS` | **yes**, unless typed at each run | — | Comma separated networks that may reach the Kubernetes API, for example `203.0.113.7/32`. There is no default on purpose: an API open to the world is how a lab becomes somebody else's miner. |
| `AWS_REGION` | no | `eu-west-1` | Region of every resource. Also the region of the state bucket. |
| `APP_NAME` | no | `ai-video-studio` | Beginning of every name, and the cluster's name. 3 to 32 lowercase letters, digits and hyphens. |
| `TF_STATE_KEY` | no | `ai-video-studio/terraform.tfstate` | Where inside that bucket the state lives. |
| `AWS_ROLE_ARN` | no | — | Only for OIDC instead of the two secrets below. Add `id-token: write` under `permissions` and `role-to-assume` to the credentials step; [deploy.yml](deploy.yml) says where in a comment. |

The state bucket, once, with versioning on so a bad apply can be undone:

```bash
aws s3api create-bucket --bucket my-terraform-state --region eu-west-1 \
  --create-bucket-configuration LocationConstraint=eu-west-1
aws s3api put-bucket-versioning --bucket my-terraform-state --versioning-configuration Status=Enabled
```

### Secrets

**Settings → Secrets and variables → Actions → Secrets.**

| Secret | What it is |
| :-- | :-- |
| `AWS_ACCESS_KEY_ID` | An IAM user that may make clusters, buckets, roles and ECR repositories. |
| `AWS_SECRET_ACCESS_KEY` | Its key. |

Both are read by every job. With `AWS_ROLE_ARN` set instead, neither is needed and nothing long-lived is stored.

### Environments

**Settings → Environments.** Create both, and add yourself (or a team) under **Required reviewers**, so a run
stops at the job and waits instead of provisioning or deleting on its own.

| Environment | Guards |
| :-- | :-- |
| `aws-setup` | `apply` |
| `aws-destroy` | `destroy` |

### The inputs of a run

**Actions → Infrastructure (EKS) → Run workflow.**

| Input | Default | What it does |
| :-- | :-- | :-- |
| `action` | `apply` | `apply` plans and applies; `destroy` removes everything |
| `confirm` | — | Must be exactly `destroy`, or the destroy job does not start |
| `public_access_cidrs` | the `PUBLIC_ACCESS_CIDRS` variable | This run's networks, for a laptop on a new address |
| `destroy_films` | `no` | `yes` adds `force_destroy_artifacts`, so the bucket with the films goes too. Otherwise a bucket that still holds films stops the destroy. |

### What a run leaves behind

| Job | Artifact | Job summary |
| :-- | :-- | :-- |
| `plan` | `tfplan` — the plan, plus the provider lock file and the variables it was made with | The whole plan, and every resource that would be **replaced** (the disruptive ones) |
| `apply` | `helm-values` — `deploy/helm/values-eks.yaml`, made by [scripts/helm_values.py](../../scripts/helm_values.py) | Every output, and the four commands of the next step |
| `destroy` | — | What is left: the state, empty, and whether the films were kept |

### After apply, on a computer with these credentials

```bash
make helm-values   # or take the helm-values artifact of the run
make connect       # writes the way to this cluster into deploy/kubeconfig
make push          # builds this commit's three images and sends them to ECR
make deploy        # installs the chart; make the Secrets first
```

`make undeploy` takes the studio off the cluster without touching the infrastructure; `destroy` in the workflow
does both, in that order. The order matters: the database's volume is deleted by the EBS driver after its claim
is gone, so a destroy that starts with Terraform fails on a volume that will not go.

## A note on versions

[ci.yml](ci.yml) names its actions by commit, with the version in a comment, and `deploy.yml` follows it for
checkout, `setup-uv` and `setup-terraform`. The rest of [deploy.yml](deploy.yml) is still named by tag
(`configure-aws-credentials@v4`, `upload-artifact@v4`, `download-artifact@v4`, `setup-helm@v4`); pinning those
four the same way is a change of one line each, and worth doing before this workflow is trusted with keys.
