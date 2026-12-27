# Build log: 015-agentos-piece-15-terraform

## Phase 1: Network, registries and artifact bucket

Status: done

Files: the twelve targets of the plan.

Built: a network of the studio's own without a NAT gateway, three registries, a private bucket, and a guard that stops `terraform destroy` while the bucket has films. `terraform fmt` and `terraform validate` pass.

Verify: `python -m pytest tests/infra/test_bucket_guard.py -v` → 5 passed in 0.03s

Deviations, where the design says it otherwise:
- `app_namespace` and `app_service_account` have the default `ai-video-studio`. The network is `10.42.0.0/16`, and its subnets are /20.
- The zones without EKS are left out by their real ids (`use1-az3`, `usw1-az2`, `cac1-az3`). The plan names three zones of Ireland, where nothing is wrong.
- The bucket's name ends in the account's number, so that it can be known. Versions are off because nobody turns them on.
- The guard asks for one name, not for a count, and says how to delete the films on purpose. Unfinished uploads are no films, so it doesn't ask for them. Its variables are `BUCKET`, `REGION` and `FORCE`. It goes before the bucket's settings: with the plan's order, a refused destroy would leave a bucket without its protection.
- The lock file holds real checksums for Linux and macOS, made by `terraform providers lock`. The plan has an empty list, with which nothing would be checked.
- No test compares the files with words of the plan. The promises are checked by `terraform test` in phase 2, on what Terraform would make.

## Phase 2: EKS, IAM, outputs and CI

Status: done

Files: the seven targets of the plan.

Built: the cluster, its nodes and add-ons, four roles, the outputs, and eight tests that apply all of it to a mocked AWS. `terraform test`: 8 passed, 0 failed. Nothing was applied to a real account.

Verify: `python -m pytest tests/infra/test_terraform.py tests/test_ci.py -v` → 7 passed in 0.03s

Deviations:
- The nodes wait for `vpc-cni` and the volumes' driver waits for its rights, so that a destroy happens in the right order.
- The nodes may pull images, not read the registries (`AmazonEC2ContainerRegistryPullOnly`).
- CI has Terraform 1.17.3. Actions are pinned to a commit, as in the other jobs.
- Names of resources and tests are others than in the plan. Every output of the design is there.

## Phase 3: Helm values from Terraform outputs

Status: done

Files: the five targets of the plan.

Built: `make helm-values`, which writes what only Terraform knows into the chart's values, and names what is missing instead of a file with gaps.

Verify: `python -m pytest tests/infra/test_helm_values.py -v` → 6 passed in 1.34s

Deviations:
- The outputs are checked by Pydantic models. The functions have other names than in the plan.
- The tests write into a temporary folder, not into the repository.
- The README has a line for the piece in its table. How to use it all is in the runbook of piece 16.

## Review fixes

The code was reviewed before this build, with `code-review`, and all faults that it found are fixed here. The worst: a node could join before pods could get an address; new versions of Kubernetes left the nodes behind; a database's volume could end up in a zone without a node; and a destroy that stopped at a full bucket had already taken the bucket's protection away.

The pipeline's security scan then found five things.

- Fixed: the tags of images can't be moved any more (AWS-0031). A tag is a commit.
- Narrowed and accepted: the Kubernetes API can be reached from outside (AWS-0040), for without a VPN there is no other way in. `public_access_cidrs` still has no default, and now refuses any network wider than /8.
- Accepted: nodes with public addresses (AWS-0164), as the design has no NAT gateway; no port is open to them. AWS's own keys, not ours, for the bucket (AWS-0132) and for what Kubernetes stores (AWS-0039).

The reason for each stands beside the resource, and the exception holds for that resource only. `terraform test`: 10 passed, 0 failed.

The pipeline's review found that the test of the app's rights would have let one right too many pass. It now compares the whole list.
