# Build log: 016-agentos-piece-16-helm-ci-and

## Phase 1: Migration wait, checkpoint check and regional S3

Status: done

Files: the five targets of the plan.

Built: `python -m studio.migrate --wait`, which ends when Alembic's tables and LangGraph's are both as new as the code, and S3 links that name the region everywhere.

Verify: `python -m pytest tests/graph/test_checkpointer.py tests/artifacts/test_factory.py -v` → 10 passed, 3 skipped in 1.81s

The tests that need Postgres are skipped where there is none. They passed on a real one, and CI's job `postgres` runs them.

Deviations:
- `--wait` changes nothing at all, as the design says. In the plan it would bring the tables up to date itself: then every pod would do so at the same time, which LangGraph's setup can't stand.
- `has_checkpoint_tables` compares the newest number in `checkpoint_migrations` with the installed LangGraph. The plan looks only for the names of the tables, and would let new code meet old columns.
- The log gives the database's own answer, never its address, so there is no password to hide.
- The tests have other names than in the plan. On SQLite there are no checkpoint tables, so nothing is missing there.

## Phase 2: Helm chart, compose file move and chart CI

Status: done

Files: the targets of the plan. `deploy/litellm/config.yaml` is gone; it is `files/litellm.yaml` in the chart now.

Built: the chart, with a schema that refuses unknown values, and CI's job `chart`. It was installed, upgraded, rolled back and removed on a real Kubernetes (k3s 1.33), and made films there, with its own database and with one outside.

Verify: `python -m pytest -m helm tests/deploy/test_chart.py -v`, `python -m pytest tests/test_compose.py tests/test_ci.py -v` and `python -m pytest -m helm --collect-only` → 35 passed in 1.75s

Deviations:
- Postgres and Redis are StatefulSets with a volume. In the plan they keep their files in an `emptyDir`, and every restart would forget all films.
- The Job runs `studio.migrate`, and the pods wait with `--wait`. In the plan everybody runs `--wait`, so nobody would make the tables.
- `images.*.repository`, `storage.bucket` and the database's Secret have no default, and the template says so. The plan's `latest` and made-up names would start pods that never find an image.
- `inClusterPostgres`, `externalDatabase` and their Redis twins have `enabled`, as in the design, instead of being null.
- Redis in the cluster has no password: only the API and the worker reach it. The storage class is made only when asked for, because a cluster has one name for it.
- The chart's own checks run in the tests on the rendered objects, for both files of values. Names of tests and helpers are others than in the plan.
- The first check on GitHub failed: a test signed a link and found no AWS key there, while the machine it was written on had one. It now brings a made-up key along.
- The second check stopped because GitHub refused four downloads of Kubernetes schemas. The job `chart` now keeps what has arrived and tries again twice.

## Phase 3: EKS script, values, Makefile targets and runbook

Status: done

Files: the seven targets of the plan.

Built: `scripts/eks.sh` with a `make` target for each command, and the runbook from nothing to a film on EKS and back. The script's `deploy` and `undeploy` ran against a real Kubernetes with a stand-in for Terraform. Nothing was run on AWS.

Verify: `python -m pytest tests/deploy/test_eks.py -v` → 10 passed in 0.14s

Deviations:
- Names, registries and the way to log in come from Terraform's outputs. The plan takes the first cluster that `aws eks list-clusters` names, which can be somebody else's.
- `eks.yaml` keeps the database and Redis in the cluster, as in the design; the plan has them outside, where Terraform makes none.
- `undeploy` deletes the claims and waits until the disks of its own namespace are gone. The plan waits for claims that Helm never deletes, and would always time out.
- The `make` targets are `connect`, `push`, `deploy` and `undeploy`. The kubeconfig is set once for the whole script, not in each command.
- `TAG` names another tag than the commit, for a rehearsal.

## Review fixes

The code was reviewed before this build, with `code-review`, and all faults that it found are fixed here. The worst: films wouldn't have played in `us-east-1`; new code that was in no commit could get into an image that is named after one; new pods could meet LangGraph's old tables; and an upgrade with two workers on one small node would never have ended.

After the pipeline's review: with four copies of the API or more, Kubernetes would have taken an old one away before its replacement was ready; the chart now forbids it. `push` names the files that are in no commit.
The review measures the build against the plan. Where it misses a migration by every pod, a password for Redis, `eks-*` targets or `--kubeconfig` in each command, the build follows the design.
