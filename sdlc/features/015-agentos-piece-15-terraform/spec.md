<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-4.md#conventions-from-microservices-lab,docs/phase-4.md#piece-15@5813eea -->
## Summary

Adds a three-phase Terraform definition in `infra/terraform` for the Studio’s network, registries and bucket; its EKS cluster and IAM; and generated Helm values, with the scripts, tests, CI and documentation wiring needed to review and run it offline. It is for contributors and reviewers who need repeatable AWS infrastructure that can be destroyed without leftovers and verified with a mocked provider. It does not change the Studio’s application code or runtime behaviour.

## Behaviour

1. Given the repository checkout, when the Phase 1 paths are inspected, then `infra/terraform/backend.tf`, `infra/terraform/backend.hcl.example`, `infra/terraform/providers.tf`, `infra/terraform/.terraform.lock.hcl`, `infra/terraform/variables.tf`, `infra/terraform/network.tf`, `infra/terraform/container-registry.tf`, `infra/terraform/artifact-storage.tf`, `infra/terraform/bucket-guard.sh`, `tests/infra/__init__.py`, and `tests/infra/test_bucket_guard.py` exist.
2. Given the Terraform configuration, when `terraform init -backend=false -lockfile=readonly` and `terraform validate` run, then Terraform accepts `required_version >= 1.10`, AWS provider `hashicorp/aws ~> 5.70`, a partial `backend "s3" {}` backend, and `backend.hcl.example`.
3. Given `infra/terraform/variables.tf`, when `tests/infra/test_terraform.py` parses it, then every variable has a non-empty description; `public_access_cidrs` has no default; size and name variables have validation rules; and the defaults match the values in Interfaces.
4. Given `public_access_cidrs` is omitted, when `terraform test` runs the refused-variable case, then the configuration is refused.
5. Given a mocked AWS provider, when the network resources are planned, then the configuration creates one VPC, two public subnets tagged for the load balancer, one internet gateway, one route table, and one S3 gateway endpoint.
6. Given the same network plan, when it is checked for paid or over-broad networking, then the configuration creates zero NAT gateways and no `aws_security_group` resource of its own.
7. Given the three excluded zone ids, when subnets are planned, then no subnet is placed in any of those ids.
8. Given a mocked AWS provider, when ECR repositories are checked, then repositories named `api`, `worker`, and `frontend` exist with scan-on-push enabled, lifecycle retention keeping the newest 10 images, and force delete enabled.
9. Given a mocked AWS provider, when the artifact bucket is checked, then it is private, encrypted, TLS-only, has no versions, expires `tmp/` objects after 1 day, and expires unfinished multipart uploads after 1 day.
10. Given a stub `aws` reports at least one file in the bucket and `force_destroy_artifacts` is false, when `bucket-guard.sh` runs, then it exits nonzero and bucket destruction is refused.
11. Given `force_destroy_artifacts` is true, when `bucket-guard.sh` runs against a non-empty bucket, then it exits zero and bucket destruction is allowed.
12. Given the bucket is empty, when `bucket-guard.sh` runs, then it exits zero and bucket destruction is allowed.
13. Given a destroy plan, when destruction order is inspected, then `terraform_data.artifacts_guard` is destroyed before the artifact bucket is removed.
14. Given a mocked apply succeeds with an empty bucket or with `force_destroy_artifacts` true, when `terraform destroy` completes, then Terraform state contains no resources from this configuration.
15. Given the repository checkout, when the Phase 2 paths are inspected, then `infra/terraform/iam.tf`, `infra/terraform/kubernetes-cluster.tf`, `infra/terraform/outputs.tf`, `infra/terraform/tests/studio.tftest.hcl`, `tests/infra/test_terraform.py`, `.github/workflows/ci.yml`, and `tests/test_ci.py` exist.
16. Given a mocked AWS provider, when EKS logging is checked, then log types `api` and `audit` are enabled and sent to a Terraform-created CloudWatch log group with 7-day retention.
17. Given a mocked AWS provider, when the EKS endpoint configuration is checked, then API access is used, the private endpoint is enabled for nodes, and public access is limited by the required `public_access_cidrs` input.
18. Given a mocked AWS provider, when EKS add-ons and node dependencies are checked, then `vpc-cni` is installed with network policies enabled before the node group, and `eks-pod-identity-agent` and `aws-ebs-csi-driver` are installed after the node group.
19. Given a mocked AWS provider, when the node group is checked, then exactly one node group exists in one zone, follows the control plane Kubernetes version, uses encrypted gp3 disks, requires IMDSv2 with hop limit 1, and has create, update, and delete timeouts each between 15 and 20 minutes.
20. Given a mocked AWS provider, when IAM is checked, then roles exist for the cluster, nodes, EBS volume driver, and app; the volume driver and app roles are associated through EKS Pod Identity; and the app role trust allows `pods.eks.amazonaws.com` with `sts:AssumeRole` and `sts:TagSession`.
21. Given a mocked AWS provider, when the app role S3 policy is checked, then it allows `s3:GetObject`, `s3:PutObject`, `s3:DeleteObject`, and `s3:AbortMultipartUpload` on the bucket’s `runs/*` and `tmp/*`, allows `s3:ListBucket` on the bucket ARN without a condition, and allows no other S3 actions.
22. Given a mocked AWS provider, when Terraform outputs are read, then `cluster_name`, `aws_region`, `ecr_repository_urls`, `s3_bucket_name`, `app_namespace`, `app_service_account_name`, `app_service_account_role_arn`, `kubeconfig_command`, and `ecr_login_command` exist.
23. Given the Terraform files, when they are scanned, then there is no `helm_release` resource and no Kubernetes provider.
24. Given no AWS credentials and a mocked provider, when `terraform test` runs `infra/terraform/tests/studio.tftest.hcl`, then the test applies the configuration and checks S3 rights, private bucket settings, hop limit 1, zones, the `force_destroy_artifacts` toggle, and refused variables.
25. Given the repository files, when `pytest tests/infra/test_terraform.py` runs, then it fails if the configuration contains a NAT gateway, RDS, ElastiCache, an access key, or any variable or output without a description.
26. Given `.github/workflows/ci.yml`, when `tests/test_ci.py` inspects it, then the `terraform` job runs `terraform fmt -check -recursive`, `terraform init -backend=false -lockfile=readonly`, `terraform validate`, and `terraform test`.
27. Given the repository checkout, when the Phase 3 paths are inspected, then `scripts/helm_values.py` and `tests/infra/test_helm_values.py` exist, and `pyproject.toml`, `Makefile`, `README.md`, and `.gitignore` are updated for the generated Helm values.
28. Given a fake `terraform` emits full JSON for `terraform -chdir=infra/terraform output -json`, when `make helm-values` runs, then `deploy/helm/values-eks.yaml` is written with `images.<name>.repository`, `serviceAccount.name`, `storage.bucket`, and `storage.region` derived from the outputs.
29. Given Terraform output JSON omits or empties one or more required outputs, when `scripts/helm_values.py` runs, then it exits nonzero, names the missing outputs, and does not write or overwrite `deploy/helm/values-eks.yaml`.
30. Given `deploy/helm/values-eks.yaml` exists, when Git checks ignore rules, then the generated file is ignored.
31. Given `pyproject.toml`, when `mypy` runs, then it checks `scripts/helm_values.py` as well as `src/studio`, and passes without blanket ignores.
32. Given the completed change, when the existing `python -m pytest -q` and `npm test` suites run without network access, secrets, or manual steps, then they pass.

## Interfaces

No production Python API in `src/studio` changes.

### Terraform inputs — `infra/terraform/variables.tf`

Every variable must have a description. Types below are the Terraform types implied by the approved defaults; the exact explicit type constraints are not printed in the supplied facts.

| Name | Type | Default / required |
| :-- | :-- | :-- |
| `app_name` | string | `"ai-video-studio"` |
| `aws_region` | string | `"eu-west-1"` |
| `vpc_cidr` | string | a /16 CIDR; exact CIDR not printed in supplied facts |
| `kubernetes_version` | string | `"1.37"` |
| `public_access_cidrs` | list(string) | required; no default |
| `node_instance_type` | string | `"t3.large"` |
| `node_count` | number | `1` |
| `node_min_count` | number | `1` |
| `node_max_count` | number | `3` |
| `node_disk_gb` | number | `40` |
| `app_namespace` | string | no default stated in approved design |
| `app_service_account` | string | no default stated in approved design |
| `force_destroy_artifacts` | bool | `false` |

### Terraform outputs — `infra/terraform/outputs.tf`

Every output must have a description.

| Name | Shape |
| :-- | :-- |
| `cluster_name` | string |
| `aws_region` | string |
| `ecr_repository_urls` | repository URLs keyed by `api`, `worker`, `frontend` |
| `s3_bucket_name` | string |
| `app_namespace` | string |
| `app_service_account_name` | string |
| `app_service_account_role_arn` | string |
| `kubeconfig_command` | string |
| `ecr_login_command` | string |

### Terraform files and named resources

- `infra/terraform/backend.tf`: partial `backend "s3" {}`.
- `infra/terraform/backend.hcl.example`: example backend configuration.
- `infra/terraform/providers.tf`: `required_version >= 1.10`, `hashicorp/aws ~> 5.70`, default tags `Application` and `ManagedBy = "Terraform"`.
- `infra/terraform/network.tf`: VPC, two public load-balancer-tagged subnets, internet gateway, one route table, S3 gateway endpoint, no NAT gateway, no `aws_security_group`.
- `infra/terraform/container-registry.tf`: ECR repositories `api`, `worker`, `frontend`.
- `infra/terraform/artifact-storage.tf`: artifact bucket and `terraform_data.artifacts_guard`.
- `infra/terraform/bucket-guard.sh`: run by `terraform_data.artifacts_guard`; exit zero allows bucket destruction, nonzero refuses it; tests provide their own `aws` executable.
- `infra/terraform/iam.tf`: cluster, node, EBS volume driver, and app roles; Pod Identity associations; app S3 policy with `s3:GetObject`, `s3:PutObject`, `s3:DeleteObject`, `s3:AbortMultipartUpload` on `runs/*` and `tmp/*`, and unconditional `s3:ListBucket`.
- `infra/terraform/kubernetes-cluster.tf`: EKS cluster, 7-day Terraform-owned log group, log types `api` and `audit`, private endpoint, add-ons `vpc-cni`, `eks-pod-identity-agent`, `aws-ebs-csi-driver`, and one node group.

### Scripts, Makefile, CI, and configuration

- `scripts/helm_values.py`: command-line interface `python scripts/helm_values.py <values-path>`; reads Terraform `output -json` from stdin; exits zero after writing `<values-path>`, or exits nonzero naming missing outputs; no function API is specified.
- `Makefile`: target `helm-values` runs `terraform -chdir=infra/terraform output -json | python scripts/helm_values.py deploy/helm/values-eks.yaml`.
- `.gitignore`: ignores `deploy/helm/values-eks.yaml`.
- `pyproject.toml`: mypy configuration includes `scripts/helm_values.py` in addition to `src/studio`.
- `.github/workflows/ci.yml`: job `terraform` runs `terraform fmt -check -recursive`, `terraform init -backend=false -lockfile=readonly`, `terraform validate`, and `terraform test`.
- `tests/test_ci.py`: checks the `terraform` CI job.
- `tests/infra/test_bucket_guard.py`: tests `bucket-guard.sh` with a stub `aws`.
- `tests/infra/test_terraform.py`: checks the Terraform files for forbidden resources/access keys and described variables and outputs.
- `tests/infra/test_helm_values.py`: tests `scripts/helm_values.py`.
- `infra/terraform/tests/studio.tftest.hcl`: mocked-provider Terraform test for the promises above.
- `README.md`: documents the Terraform phases and `make helm-values`.

## Out of scope

- Terraform-managed RDS or ElastiCache, an OPA sidecar, a Temporal cluster, an MCP server, or user accounts.
- A NAT gateway, a default VPC, a Helm release, a Kubernetes provider, or access keys in the configuration.
- Applying the stack to a real AWS account in CI; Terraform tests use a mocked provider and local script harness.
- Changes to the Studio’s application code or runtime behaviour.
- Kubernetes resources created by Terraform beyond the EKS cluster, add-ons, and node group.

## Open questions

- The exact default CIDR for `vpc_cidr` and the three excluded zone ids are not printed in the supplied facts. Assumption: the implementation and tests use the same constants from the approved design; confirm those exact values before coding.
- The input contract of `bucket-guard.sh` and the exact file owning `terraform_data.artifacts_guard` are not printed. Assumption: the guard lives in `artifact-storage.tf`, receives its inputs from that resource, and is tested through a stub `aws` on `PATH`.
- The explicit Terraform type of `ecr_repository_urls` and the defaults for `app_namespace` and `app_service_account` are not printed. Assumption: `ecr_repository_urls` is keyed by `api`, `worker`, and `frontend`, and the two app variables are required.
- Exact validation bounds for size and name variables are not printed. Assumption: enforce the obvious size/name constraints implied by the approved design and test rejection of out-of-range or empty values.
