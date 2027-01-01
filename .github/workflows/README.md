# Workflows, and the settings they need

Every file here is a caller. The engines behind `sdlc*.yml` and `vdlc-*.yml` live in other repositories; the
settings a caller needs live in this one, under **Settings → Secrets and variables → Actions** and
**Settings → Environments**.

| File | What it does | What you must set here |
| :-- | :-- | :-- |
| [ci.yml](ci.yml) | Every change: ruff, mypy, pytest and the evals; the same against a real Postgres and Redis; the page (lint, types, tests, build, and `schema.ts` regenerated to match the API); one film through compose; the chart; the Terraform | Nothing |
| [deploy.yml](deploy.yml) | The AWS infrastructure: `plan → apply`, and `destroy` | Two secrets, three variables, two environments — below |
| [studio.yml](studio.yml) | The studio on that cluster: `deploy` builds the images and installs the chart, `undeploy` takes it away | The same as deploy.yml, and `STUDIO_API_TOKEN` for a public URL |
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
`deploy/helm/ai-video-studio`. [studio.yml](studio.yml) does that, or a person does, as in
[docs/deploy-eks.md](../../docs/deploy-eks.md).

### Variables

**Settings → Secrets and variables → Actions → Variables.**

| Variable | Required | Default | What it is |
| :-- | :-- | :-- | :-- |
| `TF_STATE_BUCKET` | **yes** | — | The bucket that holds the state, for example `my-terraform-state`. It must exist already, and it must **not** be the studio's own bucket: that one goes with `terraform destroy`. |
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
| `PUBLIC_ACCESS_CIDRS` | Required, unless typed at each run: comma separated networks that may reach the Kubernetes API, for example `203.0.113.7/32`. There is no default on purpose: an API open to the world is how a lab becomes somebody else's miner. `0.0.0.0/0` is accepted — the destroy job needs it when the runner's address is one of GitHub's — and then IAM is the only thing refusing strangers. |

The two AWS keys are read by every job. With `AWS_ROLE_ARN` set instead, neither is needed and nothing long-lived
is stored.

`PUBLIC_ACCESS_CIDRS` is the one setting a repository owner may prefer not to publish, and a secret is the better
home for it: GitHub prints a masked secret as `***` wherever a step happens to echo it, and a variable it prints
as it is. [deploy.yml](deploy.yml) reads all three places — the run's input first, then the variable, then the
secret — so a value already in a variable keeps working, and the input still wins for a laptop on a new address.

### What a secret does not hide

A secret keeps the value out of the log. Three places still hold it, all of them readable by anyone who can read
this repository or its state bucket:

| Where | Why |
| :-- | :-- |
| The `tfplan` artifact | A saved plan carries the values it was made with. The cluster's `public_access_cidrs` is among them. |
| The state in `TF_STATE_BUCKET` | The state records every attribute of every resource. |
| The plan itself, if it were printed | The reason `plan` shows counts and resource addresses in the summary, never values. |

So if the networks must stay out of sight of everybody, the answer is not a secret: it is a cluster whose API is
private (`endpoint_public_access = false`), reached through a VPN or a bastion. That is a change to
[kubernetes-cluster.tf](../../infra/terraform/kubernetes-cluster.tf#L27) and a way into the VPC, not a repository
setting.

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
| `confirm` | — | Must be `destroy`, in any case, or the destroy job stops at its first step with that as the error. A job that never starts leaves no log, so the check is inside the job rather than in its `if:`. |
| `public_access_cidrs` | the `PUBLIC_ACCESS_CIDRS` setting | This run's networks, for a laptop on a new address |
| `destroy_films` | `no` | `yes` adds `force_destroy_artifacts`, so the bucket with the films goes too. Otherwise a bucket that still holds films stops the destroy. |

### What a run leaves behind

| Job | Artifact | Job summary |
| :-- | :-- | :-- |
| `plan` | `tfplan` — the saved plan, plus the provider lock file it was made with | How many resources are added, changed, destroyed or replaced, and the address of each addition and each replacement. Values are never printed; see [What a secret does not hide](#what-a-secret-does-not-hide). |
| `apply` | `helm-values` — `deploy/helm/values-eks.yaml`, made by [scripts/helm_values.py](../../scripts/helm_values.py) | Every output, and the four commands of the next step |
| `destroy` | — | What is left: the state, empty, and whether the films were kept |

`app_name` and `aws_region` reach Terraform in `ci.tfvars`; `public_access_cidrs` reaches it through
`TF_VAR_public_access_cidrs` in the environment, so the value stays out of every file the run writes.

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

## studio.yml: the studio on the cluster

Manual only, after `deploy.yml` has applied. It uses the same secrets and variables, and never runs at the same
time as `deploy.yml`. The runner must be able to reach the Kubernetes API, so `PUBLIC_ACCESS_CIDRS` must let it in.

- `deploy` runs `scripts/eks.sh push` and `deploy` for the commit it is started on, makes `studio-postgres` with a
  random password when there is none, and makes one film with the offline models.
- `undeploy` wants the word `undeploy`, and deletes the database. Run it before `deploy.yml` destroys the cluster.

With `access: public`, which is the default, AWS gives the studio a URL, and the run's summary shows it. With
`private` there is none, and one that was there is taken away.

| Setting | Required | What it is |
| :-- | :-- | :-- |
| secret `STUDIO_API_TOKEN` | for `public` | What people type to use the studio; 20 characters or more, for example from `openssl rand -hex 32`. Whoever has it can spend your money. |
| secret or variable `STUDIO_ALLOWED_CIDRS` | no | Only these networks reach the URL, for example `203.0.113.7/32`. Without it, everybody reaches the page, and the token guards the rest. It is not `PUBLIC_ACCESS_CIDRS`, which is about the Kubernetes API. |

The URL is plain HTTP, so the token travels where others on the way can read it. That is for a lab.

It installs the offline models. Keys for other models, and a name of your own with HTTPS,
need Secrets and values of your own: see [docs/deploy-eks.md](../../docs/deploy-eks.md).

## A note on versions

[ci.yml](ci.yml) names its actions by commit, with the version in a comment, and `deploy.yml` follows it for
checkout, `setup-uv` and `setup-terraform`. The rest of [deploy.yml](deploy.yml) is still named by tag
(`configure-aws-credentials@v4`, `upload-artifact@v4`, `download-artifact@v4`, `setup-helm@v4`); pinning those
four the same way is a change of one line each, and worth doing before this workflow is trusted with keys.
