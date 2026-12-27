<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-4.md#conventions-from-microservices-lab,docs/phase-4.md#piece-15@97cf143 -->
## Approach
Build the approved three-phase Terraform configuration exactly as named, keeping each phase reviewable offline: Phase 1 adds the network, registries, artifact bucket, destruction guard, and static/bucket-guard pytest checks; Phase 2 adds EKS, IAM, outputs, the mocked-provider `terraform test` file, static Terraform rule tests, and the CI `terraform` job; Phase 3 adds the Helm-values generator, Makefile/README/mypy wiring, and its tests. Because pipeline machines have no Terraform, every phase Verify block runs only pytest, while the phase checks still enforce the Terraform rules statically and the CI job added in Phase 2 runs the real `terraform fmt/init/validate/test`.

## Coverage
| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| Phase 1's named files exist; the configuration has the required Terraform and AWS provider versions, partial S3 backend plus example, default tags, and described/validated variables; it builds a VPC with two public subnets tagged for the load balancer, an internet gateway, one route table, an S3 gateway endpoint, no NAT gateway and no security group of its own, leaving out the three zones where AWS cannot put a control plane by their ids; three ECR repositories with scan-on-push, newest-ten retention and force delete; a private encrypted TLS-only S3 bucket without versions and with one-day `tmp/` and unfinished-upload expiry; and `bucket-guard.sh`, tested with its own `aws`, refuses bucket destruction while the bucket has files unless `force_destroy_artifacts` was applied. | 1–14 | Phase 1 for files, static checks and bucket-guard tests; Phase 2 CI job for real `terraform init/validate/test` |
| Phase 2's named files exist; EKS logs `api` and `audit` to Terraform's own seven-day log group, uses API access with a private endpoint for nodes, installs `vpc-cni` with network policies before nodes and `eks-pod-identity-agent` and `aws-ebs-csi-driver` after them; one node group sits in one zone, follows the control plane version, uses encrypted gp3 disks, IMDSv2 with hop limit 1, and 15-to-20-minute timeouts; IAM roles cover cluster, nodes, volume driver and app through Pod Identity, with app S3 rights limited to the bucket's `runs/*` and `tmp/*` and unconditional `ListBucket`; the named outputs exist and there is no `helm_release` or Kubernetes provider. | 15–24 | Phase 2 |
| `studio.tftest.hcl` applies everything against a mocked provider and checks the S3 rights, private bucket, hop limit, zones, bucket toggle and refused variables; `tests/infra/test_terraform.py` checks that there is no NAT gateway, RDS, ElastiCache or access key, and that every variable and output is described; CI's `terraform` job runs `terraform fmt -check -recursive`, `init -backend=false -lockfile=readonly`, `validate` and `test`. | 24–26 | Phase 2 |
| Phase 3's named files and edits exist; `make helm-values` calls `terraform -chdir=infra/terraform output -json` into `scripts/helm_values.py`, writes git-ignored `deploy/helm/values-eks.yaml` with `images.<name>.repository`, `serviceAccount.name`, `storage.bucket` and `storage.region`, and names missing outputs instead of writing gaps; `tests/infra/test_helm_values.py` covers it, and mypy checks `scripts` too. | 27–31 | Phase 3 |
| `terraform destroy` uses the bucket guard as the first destroy step, and no resource from the configuration is left behind when it succeeds. | 13–14 | Phase 1 for guard script and static destroy ordering; Phase 2 `studio.tftest.hcl` apply/mocked-provider coverage |
| The existing tests still pass. | 32 | All phases; final verification runs `python -m pytest -q && npm test` |

## Phase 1: Network, registries and artifact bucket
<!-- phase: 1 -->
<!-- targets: infra/terraform/backend.tf, infra/terraform/backend.hcl.example, infra/terraform/providers.tf, infra/terraform/.terraform.lock.hcl, infra/terraform/variables.tf, infra/terraform/network.tf, infra/terraform/container-registry.tf, infra/terraform/artifact-storage.tf, infra/terraform/bucket-guard.sh, .gitignore, tests/infra/__init__.py, tests/infra/test_bucket_guard.py -->
<!-- frozen: tests/test_ci.py, tests/test_readme.py, tests/test_compose.py, src/studio/**, frontend/**, package.json, package-lock.json, uv.lock -->

**Goal:** A reviewer can inspect the first Terraform phase offline and run its bucket-guard and static configuration tests without AWS or Terraform.

**Changes:**
- `infra/terraform/backend.tf`: exactly `terraform { backend "s3" {} }`.
- `infra/terraform/backend.hcl.example`: example backend keys: `bucket = "replace-with-terraform-state-bucket"`, `key = "ai-video-studio/terraform.tfstate"`, `region = "eu-west-1"`, `encrypt = true`, `use_lockfile = true`.
- `infra/terraform/providers.tf`: `required_version = ">= 1.10"`; required provider `aws = { source = "hashicorp/aws", version = "~> 5.70" }`; `provider "aws" { region = var.aws_region }`; `default_tags { tags = { Application = var.app_name, ManagedBy = "Terraform" } }`.
- `infra/terraform/.terraform.lock.hcl`: commit a lock block for `registry.terraform.io/hashicorp/aws`, `version = "5.70.0"`, `constraints = "~> 5.70"`, `hashes = []` (see Open questions about checksum regeneration).
- `infra/terraform/variables.tf`: every variable has a non-empty `description` and an explicit `type`.
  - `app_name`: string, default `"ai-video-studio"`, validation `length(var.app_name) > 0 && length(var.app_name) <= 32 && can(regex("^[a-z][a-z0-9-]*$", var.app_name))`.
  - `aws_region`: string, default `"eu-west-1"`, validation `can(regex("^[a-z]{2}-[a-z]+-[0-9]$", var.aws_region))`.
  - `vpc_cidr`: string, default `"10.0.0.0/16"`, validation `can(cidrhost(var.vpc_cidr, 0)) && endswith(var.vpc_cidr, "/16")`.
  - `kubernetes_version`: string, default `"1.37"`, validation `can(regex("^1\\.[0-9]+$", var.kubernetes_version))`.
  - `public_access_cidrs`: `list(string)`, **no default**, validation `length(var.public_access_cidrs) > 0 && alltrue([for cidr in var.public_access_cidrs : can(cidrhost(cidr, 0))])`.
  - `node_instance_type`: string, default `"t3.large"`, validation `can(regex("^[a-z][a-z0-9-]*\\.[a-z0-9]+$", var.node_instance_type))`.
  - `node_count`: number, default `1`, validation `var.node_count >= 1 && var.node_count <= 10`.
  - `node_min_count`: number, default `1`, validation `var.node_min_count >= 1 && var.node_min_count <= 10`.
  - `node_max_count`: number, default `3`, validation `var.node_max_count >= 1 && var.node_max_count <= 10`.
  - `node_disk_gb`: number, default `40`, validation `var.node_disk_gb >= 20 && var.node_disk_gb <= 100`.
  - `app_namespace`: string, no default, validation `length(var.app_namespace) <= 63 && can(regex("^[a-z0-9]([-a-z0-9]*[a-z0-9])?$", var.app_namespace))`.
  - `app_service_account`: string, no default, same Kubernetes-name validation.
  - `force_destroy_artifacts`: bool, default `false`.
- `infra/terraform/network.tf`: add `locals { excluded_zone_ids = ["euw1-az3", "euw1-az4", "euw1-az5"] }`; `data "aws_availability_zones" "available" { state = "available"; exclude_zone_ids = local.excluded_zone_ids }`; `aws_vpc.studio` with `cidr_block = var.vpc_cidr`, DNS support and hostnames enabled; two `aws_subnet.public` (`count = 2`) using `cidrsubnet(var.vpc_cidr, 8, count.index)` and `slice(data.aws_availability_zones.available.names, 0, 2)[count.index]`, with `map_public_ip_on_launch = true` and tags `"kubernetes.io/role/elb" = "1"` and `"kubernetes.io/cluster/${var.app_name}" = "shared"`; `aws_internet_gateway.studio`; one `aws_route_table.public` with `0.0.0.0/0` to the gateway; two `aws_route_table_association.public`; `aws_vpc_endpoint.s3` with `service_name = "com.amazonaws.${var.aws_region}.s3"`, `vpc_endpoint_type = "Gateway"`, `route_table_ids = [aws_route_table.public.id]`. Do not add `aws_nat_gateway` or any `aws_security_group` resource.
- `infra/terraform/container-registry.tf`: `locals { image_names = ["api", "worker", "frontend"] }`; `aws_ecr_repository.studio` with `for_each = toset(local.image_names)`, `name = each.key`, `image_scanning_configuration { scan_on_push = true }`, `force_delete = true`; `aws_ecr_lifecycle_policy.studio` per repository with one rule selecting `tagStatus = "any"`, `countType = "imageCountMoreThan"`, `countNumber = 10`, action `type = "expire"`.
- `infra/terraform/artifact-storage.tf`: `aws_s3_bucket.artifacts` with `bucket_prefix = "${var.app_name}-artifacts-"` and `force_destroy = var.force_destroy_artifacts`; `aws_s3_bucket_public_access_block.artifacts` with all four flags `true`; `aws_s3_bucket_server_side_encryption_configuration.artifacts` with `sse_algorithm = "AES256"` and `bucket_key_enabled = true`; `aws_s3_bucket_versioning.artifacts` with `status = "Disabled"`; `aws_s3_bucket_lifecycle_configuration.artifacts` with rule `expire-tmp`, `filter { prefix = "tmp/" }`, `expiration { days = 1 }`, and rule `abort-unfinished-uploads`, `filter { prefix = "" }`, `abort_incomplete_multipart_upload { days_after_initiation = 1 }`; `aws_s3_bucket_policy.artifacts` with a `DenyInsecureTransport` statement denying `s3:*` when `aws:SecureTransport` is `"false"`; `terraform_data.artifacts_guard` with `triggers_replace = [aws_s3_bucket.artifacts.id]`, `input = { bucket = aws_s3_bucket.artifacts.id, force_destroy = var.force_destroy_artifacts }`, `provisioner "local-exec" { when = destroy; command = "bash ${path.module}/bucket-guard.sh"; environment = { ARTIFACTS_BUCKET = self.input.bucket, FORCE_DESTROY_ARTIFACTS = self.input.force_destroy ? "true" : "false" } }`, and `depends_on = [aws_s3_bucket.artifacts]` so the guard is destroyed before the bucket.
- `infra/terraform/bucket-guard.sh`: bash script with `set -euo pipefail`; read `ARTIFACTS_BUCKET` (required) and `FORCE_DESTROY_ARTIFACTS` (default `false`); if force is `true`, exit 0; otherwise run `aws s3api list-objects-v2 --bucket "$ARTIFACTS_BUCKET" --max-keys 1 --query 'Contents[].Key' --output text` and `aws s3api list-multipart-uploads --bucket "$ARTIFACTS_BUCKET" --query 'Uploads[].Key' --output text`; if either output is non-empty, print a refusal naming the bucket and `force_destroy_artifacts=true` to stderr and exit 1; otherwise exit 0. An `aws` failure is allowed to fail closed through `set -e`.
- `.gitignore`: add `infra/terraform/.terraform/`, `infra/terraform/*.tfstate`, `infra/terraform/*.tfstate.*`, `infra/terraform/backend.hcl`, and `deploy/helm/values-eks.yaml`.
- `tests/infra/__init__.py`: empty file.
- `tests/infra/test_bucket_guard.py`: create a fixture `guard_env(tmp_path: Path) -> tuple[Path, dict[str, str]]` that writes an executable stub `aws` under `tmp_path/bin/aws`, prepends that directory to `PATH`, and returns the script path plus env. The stub handles `s3api list-objects-v2` and `s3api list-multipart-uploads`, printing `AWS_STUB_OBJECTS` and `AWS_STUB_UPLOADS`. Add static file checks in this same test module, because this phase's Verify cannot run Terraform.

**Definition of done:**
- [ ] `tests/infra/test_bucket_guard.py`, test `test_refuses_non_empty_bucket_without_force`: stub objects output `one.txt`, uploads empty, `FORCE_DESTROY_ARTIFACTS=false`; run `bash infra/terraform/bucket-guard.sh`; assert returncode != 0 and stderr contains `refusing`. Stub and env live under `tmp_path`; no cleanup beyond pytest's temporary directory.
- [ ] `tests/infra/test_bucket_guard.py`, test `test_allows_when_force_destroy_artifacts_true`: same non-empty stub, `FORCE_DESTROY_ARTIFACTS=true`; assert returncode 0.
- [ ] `tests/infra/test_bucket_guard.py`, test `test_allows_empty_bucket`: both stub outputs empty, force false; assert returncode 0.
- [ ] `tests/infra/test_bucket_guard.py`, test `test_refuses_unfinished_multipart_upload`: objects empty, uploads output `part-1`, force false; assert returncode != 0.
- [ ] `tests/infra/test_bucket_guard.py`, test `test_phase_one_files_and_constraints`: assert all Phase 1 named files exist; read `providers.tf` and assert `required_version = ">= 1.10"`, `hashicorp/aws`, `~> 5.70`, `Application`, `ManagedBy = "Terraform"`; read `backend.tf` and assert partial `backend "s3" {}`; read `backend.hcl.example` and assert its keys; read `variables.tf` and assert `public_access_cidrs` has no `default` and `force_destroy_artifacts` defaults to `false`.
- [ ] `tests/infra/test_bucket_guard.py`, test `test_network_declarations`: read `network.tf`; assert `resource "aws_vpc"`, `count = 2`, `kubernetes.io/role/elb`, `aws_internet_gateway`, `aws_route_table`, `aws_vpc_endpoint`, `exclude_zone_ids`, and assert `aws_nat_gateway` and `aws_security_group` are absent.
- [ ] `tests/infra/test_bucket_guard.py`, test `test_registry_and_bucket_declarations`: read `container-registry.tf` and assert `"api"`, `"worker"`, `"frontend"`, `scan_on_push = true`, `countNumber = 10`, `force_delete = true`; read `artifact-storage.tf` and assert `force_destroy = var.force_destroy_artifacts`, `block_public_acls = true`, `sse_algorithm = "AES256"`, `status = "Disabled"`, `id = "expire-tmp"`, `prefix = "tmp/"`, `days = 1`, `id = "abort-unfinished-uploads"`, `days_after_initiation = 1`, `aws:SecureTransport`, `resource "terraform_data" "artifacts_guard"`, `when = destroy`, and `depends_on = [aws_s3_bucket.artifacts]`.

**Verify:**
```bash
python -m pytest tests/infra/test_bucket_guard.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: EKS, IAM, outputs and CI
<!-- phase: 2 -->
<!-- targets: infra/terraform/iam.tf, infra/terraform/kubernetes-cluster.tf, infra/terraform/outputs.tf, infra/terraform/tests/studio.tftest.hcl, tests/infra/test_terraform.py, .github/workflows/ci.yml, tests/test_ci.py -->
<!-- frozen: infra/terraform/backend.tf, infra/terraform/backend.hcl.example, infra/terraform/providers.tf, infra/terraform/.terraform.lock.hcl, infra/terraform/variables.tf, infra/terraform/network.tf, infra/terraform/container-registry.tf, infra/terraform/artifact-storage.tf, infra/terraform/bucket-guard.sh, tests/infra/test_bucket_guard.py, tests/test_readme.py, tests/test_compose.py, src/studio/**, frontend/**, package.json, package-lock.json, uv.lock -->

**Goal:** A reviewer can see the EKS cluster, node group, IAM, outputs, mocked Terraform test, static Terraform guards, and CI job that together make the cluster reviewable without an AWS account.

**Changes:**
- `infra/terraform/iam.tf`: create four roles with `jsonencode` assume-role policies and names built from `var.app_name`.
  - `aws_iam_role.cluster`: service principal `eks.amazonaws.com`, action `sts:AssumeRole`; attach `arn:aws:iam::aws:policy/AmazonEKSClusterPolicy`.
  - `aws_iam_role.nodes`: service principal `ec2.amazonaws.com`, action `sts:AssumeRole`; attach `AmazonEKSWorkerNodePolicy`, `AmazonEC2ContainerRegistryReadOnly`, and `AmazonEKS_CNI_Policy`.
  - `aws_iam_role.volume_driver`: service principal `pods.eks.amazonaws.com`, actions `["sts:AssumeRole", "sts:TagSession"]`; attach `arn:aws:iam::aws:policy/service-role/AmazonEBSCSIDriverPolicy`; add `aws_eks_pod_identity_association.volume_driver` with namespace `"kube-system"`, service account `"ebs-csi-controller-sa"`, and the role ARN.
  - `aws_iam_role.app`: same Pod Identity trust; add `aws_iam_role_policy.app_s3` whose policy has exactly two statements: statement 1 allows `["s3:GetObject", "s3:PutObject", "s3:DeleteObject", "s3:AbortMultipartUpload"]` on `["${aws_s3_bucket.artifacts.arn}/runs/*", "${aws_s3_bucket.artifacts.arn}/tmp/*"]`; statement 2 allows `["s3:ListBucket"]` on `[aws_s3_bucket.artifacts.arn]` with **no** `Condition`; add `aws_eks_pod_identity_association.app` with `namespace = var.app_namespace`, `service_account = var.app_service_account`, and the app role ARN.
- `infra/terraform/kubernetes-cluster.tf`:
  - `aws_cloudwatch_log_group.eks` with `name = "/aws/eks/${var.app_name}/cluster"` and `retention_in_days = 7`.
  - `aws_eks_cluster.studio` with `name = var.app_name`, `version = var.kubernetes_version`, `role_arn = aws_iam_role.cluster.arn`, `enabled_cluster_log_types = ["api", "audit"]`, `vpc_config { subnet_ids = aws_subnet.public[*].id; endpoint_private_access = true; endpoint_public_access = true; public_access_cidrs = var.public_access_cidrs }`, `access_config { authentication_mode = "API" }`, and `depends_on` on the log group and cluster policy attachment.
  - `aws_eks_addon.vpc_cni`: `addon_name = "vpc-cni"`, `configuration_values = jsonencode({ enableNetworkPolicy = "true" })`, depends on the cluster.
  - `aws_launch_template.nodes`: `vpc_security_group_ids = [aws_eks_cluster.studio.vpc_config[0].cluster_security_group_id]`; `metadata_options { http_endpoint = "enabled"; http_tokens = "required"; http_put_response_hop_limit = 1 }`; one `block_device_mappings` on `/dev/xvda` with `volume_type = "gp3"`, `volume_size = var.node_disk_gb`, `encrypted = true`, `delete_on_termination = true`.
  - `aws_eks_node_group.studio`: one node group, `cluster_name = aws_eks_cluster.studio.name`, `node_role_arn = aws_iam_role.nodes.arn`, `subnet_ids = [aws_subnet.public[0].id]`, `instance_types = [var.node_instance_type]`, `capacity_type = "ON_DEMAND"`, `version = aws_eks_cluster.studio.version`, `scaling_config { desired_size = var.node_count; min_size = var.node_min_count; max_size = var.node_max_count }`, `launch_template { id = aws_launch_template.nodes.id; version = aws_launch_template.nodes.latest_version }`, `timeouts { create = "20m"; update = "20m"; delete = "20m" }`, and `depends_on` on `aws_eks_addon.vpc_cni` and the node policy attachments.
  - `aws_eks_addon.eks_pod_identity`: `addon_name = "eks-pod-identity-agent"`, depends on `aws_eks_node_group.studio`.
  - `aws_eks_addon.ebs_csi`: `addon_name = "aws-ebs-csi-driver"`, `service_account_role_arn = aws_iam_role.volume_driver.arn`, depends on `aws_eks_node_group.studio` and the volume-driver Pod Identity association.
- `infra/terraform/outputs.tf`: every output has a non-empty `description`; exact outputs: `cluster_name` -> `aws_eks_cluster.studio.name`; `aws_region` -> `var.aws_region`; `ecr_repository_urls` -> `{ for name, repo in aws_ecr_repository.studio : name => repo.repository_url }`; `s3_bucket_name` -> `aws_s3_bucket.artifacts.bucket`; `app_namespace` -> `var.app_namespace`; `app_service_account_name` -> `var.app_service_account`; `app_service_account_role_arn` -> `aws_iam_role.app.arn`; `kubeconfig_command` -> `"aws eks update-kubeconfig --region ${var.aws_region} --name ${aws_eks_cluster.studio.name}"`; `ecr_login_command` -> `"aws ecr get-login-password --region ${var.aws_region} | docker login --username AWS --password-stdin ${split("/", aws_ecr_repository.studio["api"].repository_url)[0]}"`.
- `infra/terraform/tests/studio.tftest.hcl`: add `mock_provider "aws"` with `mock_data "aws_availability_zones" { defaults = { names = ["eu-west-1a", "eu-west-1b", "eu-west-1c"] } }`; add `run "applies_with_mocked_provider"` with `command = apply`, required variables `public_access_cidrs = ["203.0.113.0/24"]`, `app_namespace = "studio"`, `app_service_account = "studio"`, and assertions for: default `force_destroy` false; all four public-access-block flags true; bucket encryption `AES256`; bucket versioning `Disabled`; app policy object actions and unconditional `ListBucket`; launch template `http_tokens = "required"` and `http_put_response_hop_limit = 1`; one node-group subnet; EKS log types `api` and `audit`; log group retention 7. Add `run "force_destroy_toggle"` with `force_destroy_artifacts = true` and assert `aws_s3_bucket.artifacts.force_destroy == true`. Add `run "refuses_empty_public_access"` with `public_access_cidrs = []` and `expect_failures = [var.public_access_cidrs]`.
- `tests/infra/test_terraform.py`: set `ROOT = Path(__file__).resolve().parents[2]` and `TF_DIR = ROOT / "infra" / "terraform"`. Add helper `_hcl_files() -> list[Path]` returning sorted `TF_DIR.glob("*.tf")`. Add helper `_blocks(source: str, keyword: str) -> dict[str, str]` that finds `keyword "name" {` blocks and balances braces, returning each body. Add tests:
  - `test_no_forbidden_resources_or_access_keys`: join all `.tf` contents and assert absence of `aws_nat_gateway`, `aws_db_instance`, `aws_rds_cluster`, `aws_rds_cluster_instance`, `aws_elasticache_cluster`, `aws_elasticache_replication_group`, and `aws_iam_access_key`.
  - `test_every_variable_and_output_has_description`: for every `variable` and `output` block in every `.tf` file, assert `re.search(r'description\s*=\s*"[^"]+"', body)`.
  - `test_no_helm_release_or_kubernetes_provider`: assert `helm_release` is absent, `provider "kubernetes"` is absent, and `kubernetes = {` is absent from all `.tf` files.
  - `test_guard_runs_before_bucket_on_destroy`: read `artifact-storage.tf`; assert the guard resource, `when = destroy`, and `depends_on = [aws_s3_bucket.artifacts]`.
  - `test_vpc_cni_precedes_nodes_and_other_addons_follow`: read `kubernetes-cluster.tf`; assert the node group body contains `depends_on` with `aws_eks_addon.vpc_cni`; assert `eks_pod_identity` and `ebs_csi` bodies contain `depends_on` with `aws_eks_node_group.studio`.
  - `test_outputs_are_the_named_ones`: parse `outputs.tf` and assert the set is exactly the nine names from the spec.
  - `test_studio_tftest_has_mocked_provider_and_required_assertions`: read `infra/terraform/tests/studio.tftest.hcl`; assert `mock_provider "aws"`, `command = apply`, `expect_failures = [var.public_access_cidrs]`, `aws_launch_template.nodes.metadata_options`, and `aws_s3_bucket.artifacts.force_destroy`.
- `.github/workflows/ci.yml`: add job `terraform` on `ubuntu-latest`, with `defaults.run.working-directory: infra/terraform`, steps `actions/checkout@v4`, `hashicorp/setup-terraform@v3` with `terraform_version: "1.10.5"`, then `terraform fmt -check -recursive .`, `terraform init -backend=false -lockfile=readonly`, `terraform validate`, and `terraform test`. No AWS credentials.
- `tests/test_ci.py`: add `test_terraform_job_runs_format_init_validate_test()` that loads `.github/workflows/ci.yml` with `yaml.safe_load`, reads `jobs["terraform"]["steps"]`, joins each `run` value, and asserts all four command substrings are present.

**Definition of done:**
- [ ] `tests/infra/test_terraform.py`, test `test_no_forbidden_resources_or_access_keys`: proves spec behaviour 25 and the no-NAT/no-RDS/no-ElastiCache/no-access-key rule.
- [ ] `tests/infra/test_terraform.py`, test `test_every_variable_and_output_has_description`: proves the described variable/output rule.
- [ ] `tests/infra/test_terraform.py`, test `test_no_helm_release_or_kubernetes_provider`: proves spec behaviour 23.
- [ ] `tests/infra/test_terraform.py`, test `test_guard_runs_before_bucket_on_destroy`: proves the guard is destroyed before the bucket.
- [ ] `tests/infra/test_terraform.py`, test `test_vpc_cni_precedes_nodes_and_other_addons_follow`: proves the add-on ordering rules statically.
- [ ] `tests/infra/test_terraform.py`, test `test_outputs_are_the_named_ones`: proves all nine outputs exist with no extra output.
- [ ] `tests/infra/test_terraform.py`, test `test_studio_tftest_has_mocked_provider_and_required_assertions`: proves the mocked-provider test file contains the required apply, refused-variable, S3, hop-limit, zone, and bucket-toggle assertions.
- [ ] `tests/test_ci.py`, test `test_terraform_job_runs_format_init_validate_test`: loads the workflow YAML and proves the `terraform` job runs `terraform fmt -check -recursive`, `terraform init -backend=false -lockfile=readonly`, `terraform validate`, and `terraform test`.
- [ ] Any other observable check: the CI `terraform` job defined in `.github/workflows/ci.yml` will run the real Terraform commands after this phase; this phase's Verify only runs the Python checks because pipeline machines have no Terraform.

**Verify:**
```bash
python -m pytest tests/infra/test_terraform.py tests/test_ci.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Helm values from Terraform outputs
<!-- phase: 3 -->
<!-- targets: scripts/helm_values.py, tests/infra/test_helm_values.py, pyproject.toml, Makefile, README.md -->
<!-- frozen: infra/terraform/**, .github/workflows/ci.yml, tests/infra/test_bucket_guard.py, tests/infra/test_terraform.py, tests/test_ci.py, tests/test_readme.py, tests/test_compose.py, src/studio/**, frontend/**, package.json, package-lock.json, uv.lock -->

**Goal:** A reviewer can run the Helm-values generator offline against fake Terraform JSON and see that it writes the exact chart values or names missing outputs without overwriting a file.

**Changes:**
- `scripts/helm_values.py`: typed command-line script. Use `from __future__ import annotations`, `import json`, `import sys`, `from pathlib import Path`, `from typing import Any, Mapping, Sequence`, `import yaml  # type: ignore[import-untyped]  # PyYAML has no typed package`.
  - Define `REQUIRED_OUTPUTS = ("ecr_repository_urls", "app_service_account_name", "s3_bucket_name", "aws_region")` and `IMAGE_NAMES = ("api", "worker", "frontend")`.
  - Define `class MissingOutputs(Exception): def __init__(self, names: Sequence[str]) -> None` storing `self.names = tuple(names)`.
  - Define `def build_values(outputs: Mapping[str, Any]) -> dict[str, Any]:`. It collects missing names: absent or non-dict `ecr_repository_urls`; absent/empty `ecr_repository_urls[image]` for each image in `IMAGE_NAMES` as `"ecr_repository_urls.<image>"`; absent/empty `app_service_account_name`, `s3_bucket_name`, `aws_region`. If any missing, raise `MissingOutputs(missing)`. Return exactly `{"images": {name: {"repository": outputs["ecr_repository_urls"][name]} for name in IMAGE_NAMES}, "serviceAccount": {"name": outputs["app_service_account_name"]}, "storage": {"bucket": outputs["s3_bucket_name"], "region": outputs["aws_region"]}}`.
  - Define `def main(argv: Sequence[str] | None = None) -> int:`. Use `argv = list(sys.argv[1:] if argv is None else argv)`. If `len(argv) != 1`, print usage to stderr and return 2. Read `json.load(sys.stdin)`; call `build_values`; on `MissingOutputs` print `"missing Terraform outputs: " + ", ".join(error.names)` to stderr and return 1. Only after success, `path = Path(argv[0]); path.parent.mkdir(parents=True, exist_ok=True); path.write_text(yaml.safe_dump(values, sort_keys=False), encoding="utf-8"); return 0`.
  - End with `if __name__ == "__main__": raise SystemExit(main())`.
- `Makefile`: add target `helm-values:` with the exact tab-indented command `terraform -chdir=infra/terraform output -json | python scripts/helm_values.py deploy/helm/values-eks.yaml`; add `helm-values` to `.PHONY`.
- `README.md`: add a short section documenting the three Terraform phases in `infra/terraform`, the need for `public_access_cidrs`, the mocked-provider tests, and `make helm-values` writing `deploy/helm/values-eks.yaml`.
- `pyproject.toml`: in `[tool.mypy]`, include `scripts/helm_values.py` in `files` alongside `src/studio` (or add it if `files` already exists). Do not add a blanket ignore.
- `tests/infra/test_helm_values.py`: use `subprocess.run([sys.executable, "scripts/helm_values.py", str(path)], input=json.dumps(outputs), text=True, capture_output=True, check=False)`. Add helper `_full_outputs() -> dict[str, object]` returning `{"ecr_repository_urls": {"api": "111.dkr.ecr.eu-west-1.amazonaws.com/api", "worker": "111.dkr.ecr.eu-west-1.amazonaws.com/worker", "frontend": "111.dkr.ecr.eu-west-1.amazonaws.com/frontend"}, "app_service_account_name": "studio", "s3_bucket_name": "studio-artifacts", "aws_region": "eu-west-1"}`.

**Definition of done:**
- [ ] `tests/infra/test_helm_values.py`, test `test_cli_writes_expected_yaml`: run the CLI with `_full_outputs()` and `tmp_path / "values.yaml"`; assert returncode 0; load the YAML with `yaml.safe_load`; assert exactly `images.api.repository`, `images.worker.repository`, `images.frontend.repository`, `serviceAccount.name == "studio"`, `storage.bucket == "studio-artifacts"`, `storage.region == "eu-west-1"`, and no other top-level keys.
- [ ] `tests/infra/test_helm_values.py`, test `test_cli_names_missing_outputs_and_does_not_write`: write `"sentinel\n"` to an existing values path; remove `s3_bucket_name` from the input; run the CLI; assert returncode != 0, combined stdout/stderr contains `s3_bucket_name`, and the existing file still contains `"sentinel\n"`.
- [ ] `tests/infra/test_helm_values.py`, test `test_cli_names_missing_image_key`: remove `worker` from `ecr_repository_urls`; run the CLI with a path that does not exist; assert returncode != 0, output contains `ecr_repository_urls.worker`, and the path was not created.
- [ ] `tests/infra/test_helm_values.py`, test `test_make_helm_values_uses_fake_terraform`: create `tmp_path / "bin" / "terraform"` executable that prints `json.dumps(_full_outputs())` and exits 0; prepend `tmp_path / "bin"` to `PATH`; run `make helm-values` from the repository root via `subprocess.run`; assert returncode 0 and `deploy/helm/values-eks.yaml` exists with the expected values; in a `finally` block call `Path(...).unlink(missing_ok=True)` so the generated file is removed.
- [ ] `tests/infra/test_helm_values.py`, test `test_gitignore_ignores_generated_values`: run `git check-ignore -q deploy/helm/values-eks.yaml` from the repository root and assert returncode 0.
- [ ] `tests/infra/test_helm_values.py`, test `test_mypy_configuration_includes_script`: read `pyproject.toml` and assert `scripts/helm_values.py` appears under the mypy `files` setting.
- [ ] Any other observable check: the phase type-check runs mypy with `scripts/helm_values.py` included; the final verification runs `python -m pytest -q && npm test` to prove the existing suites still pass.

**Verify:**
```bash
python -m pytest tests/infra/test_helm_values.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- The committed `.terraform.lock.hcl` may lack provider checksums; CI `terraform init -backend=false -lockfile=readonly` would catch this in the Phase 2 `terraform` job. Open questions records the assumption.
- The guessed excluded zone IDs and `vpc_cidr` default may not match the approved design exactly; Phase 2 `studio.tftest.hcl` and the Phase 1 static network test catch the shape, and review must confirm the constants.
- The bucket-guard environment contract could drift from Terraform; Phase 1 bucket-guard tests and Phase 2 `test_guard_runs_before_bucket_on_destroy` catch a missing variable, wrong order, or wrong `when = destroy`.
- The app S3 policy statement order or `ListBucket` condition could be wrong; `studio.tftest.hcl` checks the four object actions and the absence of a condition.
- The `make helm-values` test writes `deploy/helm/values-eks.yaml`; the test's `finally` cleanup removes it, and `.gitignore` prevents accidental commits.
- README or Makefile edits could break existing documentation tests; `tests/test_readme.py` is frozen in Phase 3, so the README must be adjusted to satisfy it rather than changing the test.

## Open questions
- The exact default `vpc_cidr` and the three excluded zone IDs are not printed in the supplied facts. Assumption: `vpc_cidr` defaults to `"10.0.0.0/16"` and excluded IDs are `["euw1-az3", "euw1-az4", "euw1-az5"]`; replace with the approved constants if they differ before coding.
- The `bucket-guard.sh` input contract is not printed. Assumption: it receives `ARTIFACTS_BUCKET` and `FORCE_DESTROY_ARTIFACTS` from `terraform_data.artifacts_guard` and is invoked with `bash`.
- `app_namespace` and `app_service_account` have no printed defaults. Assumption: both are required variables, as reflected in `variables.tf`.
- Exact validation bounds for size and name variables are not printed. Assumption: the bounds in Phase 1 above are the intended obvious constraints.
- `.terraform.lock.hcl` checksums are not printed. Assumption: the plan commits version/constraints with an empty hash list; if CI rejects it, regenerate the lock file with Terraform 1.10 and commit the checksums without changing the provider version.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/015-agentos-piece-15-terraform/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/015-agentos-piece-15-terraform`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

