<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-4.md#conventions-from-microservices-lab,docs/phase-4.md#piece-15@5c8f7b7 -->
## Approach
Add a flat `infra/terraform` stack in three reviewable phases: network/ECR/S3 plus the bucket guard; EKS/IAM/outputs plus mocked-provider tests and CI; then the Helm values generator and repository wiring. Keep every promise testable offline by parsing the Terraform files and by using a stub `aws` for the destroy guard.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| Phase 1's named files exist; the configuration has the required Terraform and AWS provider versions, partial S3 backend plus example, default tags, and described/validated variables; it builds a VPC with two public subnets tagged for the load balancer, an internet gateway, one route table, an S3 gateway endpoint, no NAT gateway and no security group of its own, leaving out the three zones where AWS cannot put a control plane by their ids; three ECR repositories with scan-on-push, newest-ten retention and force delete; a private encrypted TLS-only S3 bucket without versions and with one-day `tmp/` and unfinished-upload expiry; and `bucket-guard.sh`, tested with its own `aws`, refuses bucket destruction while the bucket has files unless `force_destroy_artifacts` was applied. | 1–14 | Phase 1 |
| Phase 2's named files exist; EKS logs `api` and `audit` to Terraform's own seven-day log group, uses API access with a private endpoint for nodes, installs `vpc-cni` with network policies before nodes and `eks-pod-identity-agent` and `aws-ebs-csi-driver` after them; one node group sits in one zone, follows the control plane version, uses encrypted gp3 disks, IMDSv2 with hop limit 1, and 15-to-20-minute timeouts; IAM roles cover cluster, nodes, volume driver and app through Pod Identity, with app S3 rights limited to the bucket's `runs/*` and `tmp/*` and unconditional `ListBucket`; the named outputs exist and there is no `helm_release` or Kubernetes provider. | 15–23 | Phase 2 |
| `studio.tftest.hcl` applies everything against a mocked provider and checks the S3 rights, private bucket, hop limit, zones, bucket toggle and refused variables; `tests/infra/test_terraform.py` checks that there is no NAT gateway, RDS, ElastiCache or access key, and that every variable and output is described; CI's `terraform` job runs `terraform fmt -check -recursive`, `init -backend=false -lockfile=readonly`, `validate` and `test`. | 24–26 | Phase 2 |
| Phase 3's named files and edits exist; `make helm-values` calls `terraform -chdir=infra/terraform output -json` into `scripts/helm_values.py`, writes git-ignored `deploy/helm/values-eks.yaml` with `images.<name>.repository`, `serviceAccount.name`, `storage.bucket` and `storage.region`, and names missing outputs instead of writing gaps; `tests/infra/test_helm_values.py` covers it, and mypy checks `scripts` too. | 27–31 | Phase 3 |
| `terraform destroy` uses the bucket guard as the first destroy step, and no resource from the configuration is left behind when it succeeds. | 13–14 | Phase 1, Phase 2 |
| The existing tests still pass. | 32 | Phase 1–3 |

## Phase 1: Network, registries, bucket and guard
<!-- phase: 1 -->
<!-- targets: infra/terraform/backend.tf, infra/terraform/backend.hcl.example, infra/terraform/providers.tf, infra/terraform/.terraform.lock.hcl, infra/terraform/variables.tf, infra/terraform/network.tf, infra/terraform/container-registry.tf, infra/terraform/artifact-storage.tf, infra/terraform/bucket-guard.sh, .gitignore, tests/infra/__init__.py, tests/infra/test_bucket_guard.py -->
<!-- frozen: tests/test_ci.py, tests/test_readme.py, tests/test_compose.py, pyproject.toml, package.json, package-lock.json, uv.lock, Makefile, README.md, .github/workflows/ci.yml -->

**Goal:** Terraform accepts the Phase 1 configuration, and the bucket-guard tests prove the guard refuses a non-empty bucket without force and allows it with force or when empty.

**Changes:**
- `infra/terraform/backend.tf`: add `terraform { backend "s3" {} }`.
- `infra/terraform/backend.hcl.example`: add an example backend file with keys `bucket`, `key = "ai-video-studio/terraform.tfstate"`, `region = "eu-west-1"`, and `encrypt = true`.
- `infra/terraform/providers.tf`: add `terraform { required_version = ">= 1.10"; required_providers { aws = { source = "hashicorp/aws", version = "~> 5.70" } } }`; add `provider "aws" { region = var.aws_region; default_tags { tags = { Application = var.app_name, ManagedBy = "Terraform" } } }`.
- `infra/terraform/.terraform.lock.hcl`: commit the lock file produced by `terraform -chdir=infra/terraform init -backend=false`; do not ignore it.
- `infra/terraform/variables.tf`: declare every variable below with an explicit type, a non-empty `description`, and the stated default or required status. Add validations exactly as named:
  - `app_name` string default `"ai-video-studio"`, validation `can(regex("^[a-z0-9][a-z0-9-]{1,30}[a-z0-9]$", var.app_name))`.
  - `aws_region` string default `"eu-west-1"`, validation `can(regex("^[a-z]{2}-[a-z]+-[0-9]$", var.aws_region))`.
  - `vpc_cidr` string default `"10.0.0.0/16"`, validation `can(cidrhost(var.vpc_cidr, 0)) && tonumber(split("/", var.vpc_cidr)[1]) == 16`.
  - `kubernetes_version` string default `"1.37"`, validation `can(regex("^1\\.[0-9]+$", var.kubernetes_version))`.
  - `public_access_cidrs` `list(string)`, no default, validation `length(var.public_access_cidrs) > 0 && alltrue([for cidr in var.public_access_cidrs : can(cidrhost(cidr, 0))])`.
  - `node_instance_type` string default `"t3.large"`, validation `can(regex("^[a-z0-9]+\\.[a-z0-9]+$", var.node_instance_type))`.
  - `node_count` number default `1`, validation `var.node_count >= var.node_min_count && var.node_count <= var.node_max_count`.
  - `node_min_count` number default `1`, validation `var.node_min_count >= 1`.
  - `node_max_count` number default `3`, validation `var.node_max_count >= var.node_min_count`.
  - `node_disk_gb` number default `40`, validation `var.node_disk_gb >= 20`.
  - `app_namespace` string, required with no default, validation `can(regex("^[a-z0-9][a-z0-9-]{0,62}$", var.app_namespace))`.
  - `app_service_account` string, required with no default, validation `can(regex("^[a-z0-9][a-z0-9-]{0,62}$", var.app_service_account))`.
  - `force_destroy_artifacts` bool default `false`.
- `infra/terraform/network.tf`: add `data "aws_availability_zones" "available" { state = "available" }`. Add locals `excluded_zone_suffixes = ["c", "d", "e"]`, `excluded_zone_ids = [for suffix in local.excluded_zone_suffixes : "${var.aws_region}${suffix}"]`, `available_zone_ids = [for id in data.aws_availability_zones.available.names : id if !contains(local.excluded_zone_ids, id)]`, and `subnet_zone_ids = slice(local.available_zone_ids, 0, 2)`. Add:
  - `aws_vpc.main` with `cidr_block = var.vpc_cidr`, DNS support and hostnames enabled.
  - `aws_subnet.public` with `count = 2`, `vpc_id = aws_vpc.main.id`, `cidr_block = cidrsubnet(var.vpc_cidr, 8, count.index)`, `availability_zone = local.subnet_zone_ids[count.index]`, `map_public_ip_on_launch = true`, and tags `Name`, `"kubernetes.io/role/elb" = "1"`, `"kubernetes.io/cluster/${var.app_name}" = "shared"`.
  - `aws_internet_gateway.main` attached to `aws_vpc.main.id`.
  - `aws_route_table.public` with a `0.0.0.0/0` route to `aws_internet_gateway.main.id`.
  - `aws_route_table_association.public` with `count = 2`, using `aws_route_table.public.id` and `aws_subnet.public[count.index].id`.
  - `aws_vpc_endpoint.s3` with `vpc_id = aws_vpc.main.id`, `service_name = "com.amazonaws.${var.aws_region}.s3"`, `vpc_endpoint_type = "Gateway"`, and `route_table_ids = [aws_route_table.public.id]`.
  - Do not add `aws_nat_gateway` or `aws_security_group`.
- `infra/terraform/container-registry.tf`: add `aws_ecr_repository.app` with `for_each = toset(["api", "worker", "frontend"])`, `name = each.key`, `image_scanning_configuration { scan_on_push = true }`, and `force_delete = true`. Add `aws_ecr_lifecycle_policy.app` with `repository = aws_ecr_repository.app[each.key].name` and a policy whose one rule has `rulePriority = 1`, `selection = { tagStatus = "any", countType = "imageCountMoreThan", countNumber = 10 }`, and `action = { type = "expire" }`.
- `infra/terraform/artifact-storage.tf`: add `aws_s3_bucket.artifacts` with `bucket_prefix = "${var.app_name}-artifacts-"` and `force_destroy = var.force_destroy_artifacts`. Add:
  - `aws_s3_bucket_public_access_block.artifacts` with all four block flags true.
  - `aws_s3_bucket_server_side_encryption_configuration.artifacts` with `sse_algorithm = "AES256"`.
  - `aws_s3_bucket_versioning.artifacts` with `status = "Disabled"`.
  - `aws_s3_bucket_policy.artifacts` denying requests where `aws:SecureTransport` is `"false"`.
  - `aws_s3_bucket_lifecycle_configuration.artifacts` with one rule filtering prefix `tmp/` and expiration `days = 1`, plus one rule with `abort_incomplete_multipart_upload { days_after_initiation = 1 }`.
  - `terraform_data.artifacts_guard` with `input = { bucket = aws_s3_bucket.artifacts.bucket, force = var.force_destroy_artifacts }`, `depends_on = [aws_s3_bucket.artifacts]`, and a destroy-time `local-exec` provisioner running `${path.module}/bucket-guard.sh` with environment `BUCKET_NAME = self.input.bucket` and `FORCE_DESTROY_ARTIFACTS = tostring(self.input.force)`. The `depends_on` makes the guard destroy before the bucket.
- `infra/terraform/bucket-guard.sh`: add an executable Bash script using `set -euo pipefail`; read `bucket="${BUCKET_NAME:?}"` and `force="${FORCE_DESTROY_ARTIFACTS:-false}"`; if `force` is `true`, exit 0; otherwise run `count=$(aws s3api list-objects-v2 --bucket "$bucket" --max-keys 1 --query 'KeyCount' --output text)`; if `count` is greater than 0, print a refusal naming the bucket and `force_destroy_artifacts=true` to stderr and exit 1; otherwise exit 0. Make it executable.
- `.gitignore`: add `.terraform/`, `*.tfstate`, `*.tfstate.*`, `*.tfplan`, `backend.hcl`, `crash.log`, and `crash.*.log`; do not ignore `.terraform.lock.hcl`.
- `tests/infra/__init__.py`: empty package marker.
- `tests/infra/test_bucket_guard.py`: add pytest tests using `tmp_path` and `monkeypatch.setenv`. The fixture creates an executable `aws` file in `tmp_path` that prints `STUB_KEY_COUNT` and exits 0 for `s3api list-objects-v2`, and exits 2 for any other command. Tests run `bash infra/terraform/bucket-guard.sh` with `PATH` prefixed by `tmp_path` and `BUCKET_NAME="studio-artifacts"`; `tmp_path` cleanup removes the stub.

**Definition of done:**
- [ ] `tests/infra/test_bucket_guard.py`, test `test_guard_refuses_non_empty_bucket_without_force`: sets `STUB_KEY_COUNT=1` and `FORCE_DESTROY_ARTIFACTS=false`; asserts return code is nonzero and stderr contains `Refusing`.
- [ ] `tests/infra/test_bucket_guard.py`, test `test_guard_allows_non_empty_bucket_with_force`: sets `STUB_KEY_COUNT=1` and `FORCE_DESTROY_ARTIFACTS=true`; asserts return code is zero.
- [ ] `tests/infra/test_bucket_guard.py`, test `test_guard_allows_empty_bucket`: sets `STUB_KEY_COUNT=0` and `FORCE_DESTROY_ARTIFACTS=false`; asserts return code is zero.
- [ ] `tests/infra/test_bucket_guard.py`, test `test_guard_refuses_when_aws_fails`: makes the stub print a failure and exit 2; asserts the guard returns nonzero.
- [ ] Observable Terraform check: `terraform -chdir=infra/terraform validate` accepts the configuration; `terraform -chdir=infra/terraform fmt -check -recursive` reports no formatting changes; `grep` finds no `aws_nat_gateway` or `aws_security_group` resource in `infra/terraform`.

**Verify:**
```bash
python -m pytest tests/infra/test_bucket_guard.py -v
terraform -chdir=infra/terraform init -backend=false
terraform -chdir=infra/terraform init -backend=false -lockfile=readonly
terraform -chdir=infra/terraform validate
terraform -chdir=infra/terraform fmt -check -recursive
test -z "$(grep -R -E 'resource "aws_(nat_gateway|security_group)"' infra/terraform || true)"
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Cluster, permissions, outputs and mocked-provider tests
<!-- phase: 2 -->
<!-- targets: infra/terraform/iam.tf, infra/terraform/kubernetes-cluster.tf, infra/terraform/outputs.tf, infra/terraform/tests/studio.tftest.hcl, tests/infra/test_terraform.py, .github/workflows/ci.yml, tests/test_ci.py -->
<!-- frozen: infra/terraform/backend.tf, infra/terraform/backend.hcl.example, infra/terraform/providers.tf, infra/terraform/.terraform.lock.hcl, infra/terraform/variables.tf, infra/terraform/network.tf, infra/terraform/container-registry.tf, infra/terraform/artifact-storage.tf, infra/terraform/bucket-guard.sh, tests/infra/test_bucket_guard.py, tests/infra/__init__.py, tests/test_readme.py, tests/test_compose.py, pyproject.toml, Makefile, README.md -->

**Goal:** `terraform test` applies the whole stack against a mocked AWS provider and proves EKS, node, IAM, S3-right, output and CI promises without an AWS account.

**Changes:**
- `infra/terraform/iam.tf`: add the following, each with a comment saying why it exists:
  - `data "aws_iam_policy_document" "cluster_assume_role"` with `sts:AssumeRole` trusted by `eks.amazonaws.com`; `aws_iam_role.cluster` named `"${var.app_name}-cluster"`; attach `AmazonEKSClusterPolicy`.
  - `data "aws_iam_policy_document" "ec2_assume_role"` with `sts:AssumeRole` trusted by `ec2.amazonaws.com`; `aws_iam_role.node` named `"${var.app_name}-node"`; attach `AmazonEKSWorkerNodePolicy`, `AmazonEC2ContainerRegistryReadOnly`, and `AmazonEKS_CNI_Policy`.
  - `data "aws_iam_policy_document" "pod_identity_assume_role"` with actions `["sts:AssumeRole", "sts:TagSession"]` trusted by `pods.eks.amazonaws.com`.
  - `aws_iam_role.ebs_csi` named `"${var.app_name}-ebs-csi"` using the Pod Identity trust document; attach `AmazonEBSCSIDriverPolicy`; add `aws_eks_pod_identity_association.ebs_csi` with `cluster_name = aws_eks_cluster.main.name`, `namespace = "kube-system"`, `service_account = "ebs-csi-controller-sa"`, and `role_arn = aws_iam_role.ebs_csi.arn`.
  - `aws_iam_role.app` named `"${var.app_name}-app"` using the Pod Identity trust document; `aws_eks_pod_identity_association.app` with `cluster_name = aws_eks_cluster.main.name`, `namespace = var.app_namespace`, `service_account = var.app_service_account`, and `role_arn = aws_iam_role.app.arn`.
  - `data "aws_iam_policy_document" "app_s3"` with exactly two statements: `s3:ListBucket` on `[aws_s3_bucket.artifacts.arn]` with no `condition`; `s3:GetObject`, `s3:PutObject`, `s3:DeleteObject`, `s3:AbortMultipartUpload` on `["${aws_s3_bucket.artifacts.arn}/runs/*", "${aws_s3_bucket.artifacts.arn}/tmp/*"]`. Add `aws_iam_role_policy.app_s3` named `"${var.app_name}-app-s3"` with `role = aws_iam_role.app.id` and `policy = data.aws_iam_policy_document.app_s3.json`.
- `infra/terraform/kubernetes-cluster.tf`: add:
  - `aws_cloudwatch_log_group.eks` named `"/aws/eks/${var.app_name}/cluster"` with `retention_in_days = 7`.
  - `aws_eks_cluster.main` with `name = var.app_name`, `role_arn = aws_iam_role.cluster.arn`, `version = var.kubernetes_version`, `enabled_cluster_log_types = ["api", "audit"]`, `vpc_config { subnet_ids = aws_subnet.public[*].id; endpoint_private_access = true; endpoint_public_access = true; public_access_cidrs = var.public_access_cidrs }`, and `depends_on = [aws_cloudwatch_log_group.eks]`.
  - `aws_eks_addon.vpc_cni` with `cluster_name = aws_eks_cluster.main.name`, `addon_name = "vpc-cni"`, `resolve_conflicts_on_create = "OVERWRITE"`, `resolve_conflicts_on_update = "OVERWRITE"`, and `configuration_values = jsonencode({ env = { ENABLE_NETWORK_POLICY = "true" } })`.
  - `aws_launch_template.nodes` with `name_prefix = "${var.app_name}-node-"`, `instance_type = var.node_instance_type`, `metadata_options { http_endpoint = "enabled"; http_tokens = "required"; http_put_response_hop_limit = 1 }`, and `block_device_mappings { device_name = "/dev/xvda"; ebs { volume_size = var.node_disk_gb; volume_type = "gp3"; encrypted = true } }`.
  - `aws_eks_node_group.main` with `cluster_name = aws_eks_cluster.main.name`, `node_group_name = "${var.app_name}-nodes"`, `node_role_arn = aws_iam_role.node.arn`, `subnet_ids = [aws_subnet.public[0].id]`, `version = aws_eks_cluster.main.version`, `scaling_config { desired_size = var.node_count; min_size = var.node_min_count; max_size = var.node_max_count }`, `launch_template { id = aws_launch_template.nodes.id; version = aws_launch_template.nodes.latest_version }`, `update_config { max_unavailable = 1 }`, and `timeouts { create = "15m"; update = "15m"; delete = "15m" }`; `depends_on = [aws_eks_addon.vpc_cni, aws_iam_role_policy_attachment.node]`.
  - `aws_eks_addon.pod_identity_agent` with `addon_name = "eks-pod-identity-agent"` and `depends_on = [aws_eks_node_group.main]`.
  - `aws_eks_addon.ebs_csi` with `addon_name = "aws-ebs-csi-driver"` and `depends_on = [aws_eks_node_group.main, aws_eks_pod_identity_association.ebs_csi]`.
  - Do not add `helm_release` or a Kubernetes provider.
- `infra/terraform/outputs.tf`: add every output with a non-empty `description`: `cluster_name`, `aws_region`, `ecr_repository_urls`, `s3_bucket_name`, `app_namespace`, `app_service_account_name`, `app_service_account_role_arn`, `kubeconfig_command`, `ecr_login_command`. Set `ecr_repository_urls = { for name, repo in aws_ecr_repository.app : name => repo.repository_url }`; set the app values from `var.app_namespace`, `var.app_service_account`, and `aws_iam_role.app.arn`; set the commands from `aws_eks_cluster.main.name`, `var.aws_region`, and an ECR repository URL.
- `infra/terraform/tests/studio.tftest.hcl`: start with `mock_provider "aws" {}`. Add:
  - `run "applies_with_mocked_provider" { command = apply; variables = { public_access_cidrs = ["10.0.0.0/8"]; app_namespace = "studio"; app_service_account = "studio-app"; force_destroy_artifacts = true } }` with assertions for the S3 app policy, private bucket, TLS-only policy, disabled versioning, lifecycle rules, encryption, IMDSv2 hop limit 1, node group zone not in `local.excluded_zone_ids`, and exactly one node group. Use `force_destroy_artifacts = true` so the destroy-time guard exits before calling `aws`.
  - `run "bucket_toggle_off" { command = plan; variables = { public_access_cidrs = ["10.0.0.0/8"]; app_namespace = "studio"; app_service_account = "studio-app"; force_destroy_artifacts = false } }` with `assert { condition = aws_s3_bucket.artifacts.force_destroy == false }`.
  - `run "refuses_empty_public_access_cidrs" { command = plan; variables = { public_access_cidrs = []; app_namespace = "studio"; app_service_account = "studio-app" } }` with `expect_failures = [var.public_access_cidrs]`.
  - Policy assertions use `jsondecode(aws_iam_role_policy.app_s3.policy).Statement`: one statement has `toset(Action) == toset(["s3:ListBucket"])` and `try(Condition, null) == null`; the other has exactly `toset(["s3:GetObject", "s3:PutObject", "s3:DeleteObject", "s3:AbortMultipartUpload"])` and resources ending in `runs/*` and `tmp/*`. Private-bucket assertions read `aws_s3_bucket_public_access_block.artifacts`; encryption reads `aws_s3_bucket_server_side_encryption_configuration.artifacts`; TLS reads `aws_s3_bucket_policy.artifacts.policy` for `aws:SecureTransport`; lifecycle reads `aws_s3_bucket_lifecycle_configuration.artifacts.rule`.
- `tests/infra/test_terraform.py`: add pytest tests using `pathlib.Path` and a brace-counting helper `_top_level_blocks(text: str, keyword: str) -> dict[str, str]` that returns the body of each top-level `variable "name" { ... }` or `output "name" { ... }`. Test `test_every_variable_and_output_has_description` asserts every block contains `description =`; test `test_public_access_cidrs_has_no_default` asserts the variable block has no `default =`; test `test_no_forbidden_resources_or_access_keys` scans `infra/terraform/**/*.tf` and asserts no `aws_nat_gateway`, `aws_db_instance`, `aws_rds_cluster`, `aws_elasticache_cluster`, `aws_elasticache_replication_group`, `aws_iam_access_key`, or `aws_security_group` resource appears. No fixtures or teardown needed.
- `.github/workflows/ci.yml`: add a `terraform` job with `actions/checkout`, `hashicorp/setup-terraform` pinned to Terraform `1.10.5`, and steps running `terraform fmt -check -recursive` at the repository root, then `terraform init -backend=false -lockfile=readonly`, `terraform validate`, and `terraform test` with `working-directory: infra/terraform`.
- `tests/test_ci.py`: add `test_ci_terraform_job_runs_the_four_commands` using `yaml.safe_load` on `.github/workflows/ci.yml`; collect `step.get("run", "")` strings from `jobs["terraform"]["steps"]`; assert one contains `terraform fmt -check -recursive`, one contains `terraform init -backend=false -lockfile=readonly`, one contains `terraform validate`, and one contains `terraform test`.

**Definition of done:**
- [ ] `tests/infra/test_terraform.py`, test `test_every_variable_and_output_has_description`: parses `infra/terraform/variables.tf` and `infra/terraform/outputs.tf`; asserts every variable and output block has a non-empty `description`; no fixtures.
- [ ] `tests/infra/test_terraform.py`, test `test_public_access_cidrs_has_no_default`: asserts `variable "public_access_cidrs"` contains no `default =`; no fixtures.
- [ ] `tests/infra/test_terraform.py`, test `test_no_forbidden_resources_or_access_keys`: scans all `*.tf` files; asserts forbidden resource types and `aws_iam_access_key` are absent; no fixtures.
- [ ] `tests/test_ci.py`, test `test_ci_terraform_job_runs_the_four_commands`: loads the workflow YAML; asserts the `terraform` job has the four required `run` commands; no teardown.
- [ ] `infra/terraform/tests/studio.tftest.hcl`, run `applies_with_mocked_provider`: applies with mocked AWS provider and `force_destroy_artifacts = true`; asserts S3 rights, private bucket, TLS-only policy, disabled versioning, one-day `tmp/` and upload expiry, hop limit 1, and no subnet in `local.excluded_zone_ids`. Terraform test automatically destroys the run; the guard exits 0 because force is true.
- [ ] `infra/terraform/tests/studio.tftest.hcl`, run `bucket_toggle_off`: plans with `force_destroy_artifacts = false`; asserts `aws_s3_bucket.artifacts.force_destroy == false`.
- [ ] `infra/terraform/tests/studio.tftest.hcl`, run `refuses_empty_public_access_cidrs`: plans with `public_access_cidrs = []`; expects failure on `var.public_access_cidrs`.
- [ ] Observable check: `terraform -chdir=infra/terraform test` passes; `terraform -chdir=infra/terraform validate` passes; CI YAML inspection passes.

**Verify:**
```bash
python -m pytest tests/infra/test_terraform.py tests/test_ci.py -v
terraform -chdir=infra/terraform init -backend=false -lockfile=readonly
terraform -chdir=infra/terraform validate
terraform -chdir=infra/terraform test
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Helm values generator and wiring
<!-- phase: 3 -->
<!-- targets: scripts/helm_values.py, tests/infra/test_helm_values.py, pyproject.toml, Makefile, README.md, .gitignore -->
<!-- frozen: infra/terraform/backend.tf, infra/terraform/backend.hcl.example, infra/terraform/providers.tf, infra/terraform/.terraform.lock.hcl, infra/terraform/variables.tf, infra/terraform/network.tf, infra/terraform/container-registry.tf, infra/terraform/artifact-storage.tf, infra/terraform/bucket-guard.sh, infra/terraform/iam.tf, infra/terraform/kubernetes-cluster.tf, infra/terraform/outputs.tf, infra/terraform/tests/studio.tftest.hcl, tests/infra/test_bucket_guard.py, tests/infra/test_terraform.py, tests/infra/__init__.py, tests/test_ci.py, tests/test_readme.py, tests/test_compose.py -->

**Goal:** `make helm-values` converts Terraform output JSON into the ignored Helm values file, and missing outputs fail loudly without writing a partial file.

**Changes:**
- `scripts/helm_values.py`: add a Python 3.12 script with `main(argv: list[str] | None = None) -> int`, `_read_outputs(stream: TextIO) -> dict[str, object]`, `_value(outputs: dict[str, object], name: str, missing: list[str]) -> object`, `_write_values(path: Path, values: dict[str, object]) -> None`. `main` accepts exactly one positional argument `<values-path>`. Read all stdin, parse JSON. Terraform `output -json` maps each output name to an object with a `value` key; extract that. Required outputs are `ecr_repository_urls`, `s3_bucket_name`, `aws_region`, and `app_service_account_name`; `ecr_repository_urls` must contain non-empty `api`, `worker`, and `frontend`. If any required output or key is missing or empty, print `missing outputs: ...` to stderr, return `1`, and do not create or overwrite the target file. On success, build exactly:
  ```python
  {
      "images": {
          "api": {"repository": urls["api"]},
          "worker": {"repository": urls["worker"]},
          "frontend": {"repository": urls["frontend"]},
      },
      "serviceAccount": {"name": service_account_name},
      "storage": {"bucket": bucket_name, "region": region},
  }
  ```
  Create parent directories with `path.parent.mkdir(parents=True, exist_ok=True)`, write with `yaml.safe_dump(values, sort_keys=False)`, and return `0`. Use `if __name__ == "__main__": raise SystemExit(main())`.
- `tests/infra/test_helm_values.py`: add pytest tests. The fixture `generated_values` yields `Path("deploy/helm/values-eks.yaml")` and deletes it after the test. The fixture `fake_terraform` creates an executable `terraform` in `tmp_path` that ignores its arguments and prints a full Terraform output JSON object with `value` keys for all required outputs. Tests use `monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")`.
- `pyproject.toml`: change the mypy file list to include `scripts` in addition to `src/studio` (for example `files = ["src/studio", "scripts"]`), preserving any existing strict/override settings and adding no blanket ignores.
- `Makefile`: add `.PHONY: helm-values` and:
  ```make
  helm-values:
  	terraform -chdir=infra/terraform output -json | python scripts/helm_values.py deploy/helm/values-eks.yaml
  ```
- `README.md`: add a short Terraform section naming the three phases and documenting `make helm-values` as the generated `deploy/helm/values-eks.yaml` step.
- `.gitignore`: add `deploy/helm/values-eks.yaml`.

**Definition of done:**
- [ ] `tests/infra/test_helm_values.py`, test `test_make_helm_values_writes_chart_values`: installs the fake `terraform` on `PATH`, runs `make helm-values` from the repository root, asserts exit code 0, loads `deploy/helm/values-eks.yaml` with `yaml.safe_load`, and asserts `images.api.repository`, `images.worker.repository`, `images.frontend.repository`, `serviceAccount.name`, `storage.bucket`, and `storage.region` match the fake JSON values. Teardown deletes `deploy/helm/values-eks.yaml`.
- [ ] `tests/infra/test_helm_values.py`, test `test_missing_output_names_output_and_does_not_write`: feeds JSON without `s3_bucket_name` to `python scripts/helm_values.py <tmp path>`; asserts nonzero exit, stderr contains `s3_bucket_name`, and the target file does not exist.
- [ ] `tests/infra/test_helm_values.py`, test `test_missing_output_does_not_overwrite_existing_file`: pre-writes `sentinel` to the target, feeds missing-output JSON, asserts nonzero exit and the file still contains `sentinel`.
- [ ] `tests/infra/test_helm_values.py`, test `test_generated_values_are_git_ignored`: runs `git check-ignore deploy/helm/values-eks.yaml` and asserts exit code 0.
- [ ] `tests/infra/test_helm_values.py`, test `test_mypy_configuration_includes_scripts`: loads `pyproject.toml` with `tomllib.loads`, reads `tool.mypy.files`, and asserts `scripts` or `scripts/helm_values.py` is present.
- [ ] Observable check: `mypy scripts/helm_values.py` passes; `make helm-values` with a real or fake Terraform output writes the expected YAML.

**Verify:**
```bash
python -m pytest tests/infra/test_helm_values.py -v
mypy scripts/helm_values.py
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Terraform provider download during `terraform init` may need network or a pre-cached provider; Phase 1 and Phase 2 Verify blocks catch an unusable environment before any AWS call.
- The exact excluded zone ids and `vpc_cidr` are assumed in Phase 1; Phase 2’s `studio.tftest.hcl` zone assertion catches a wrong or ineffective exclusion list.
- `terraform_data.artifacts_guard` must store `force_destroy_artifacts` in `input`, not `triggers_replace`, so applying force does not replace the guard and run an old destroy with `false`; Phase 1’s guard tests and Phase 2’s `bucket_toggle_off` plan catch this.
- `terraform test` applies and destroys; if the guard were given `force_destroy_artifacts = false`, its destroy provisioner would call a real `aws`. Phase 2 uses `true` for the apply run and checks `false` with a plan run.
- The CI `terraform` job is text-checked by `tests/test_ci.py`; a workflow reordering that drops a step is caught in Phase 2.
- `make helm-values` can write into the repository; the Phase 3 fixture deletes the generated file, and `git check-ignore` catches a missing `.gitignore` entry.
- Existing README and CI tests may impose extra wording or structure; Phase 3 keeps edits additive and runs the existing tests in final verification.

## Open questions
- The exact default CIDR and excluded zone ids are not printed in the approved facts. Assumption: `vpc_cidr = "10.0.0.0/16"` and excluded zone suffixes `c`, `d`, `e` composed with `var.aws_region`; tests compare against `local.excluded_zone_ids`, so changing the list is a one-place edit.
- `app_namespace` and `app_service_account` have no stated defaults. Assumption: both are required strings with no default.
- `ecr_repository_urls` is assumed to be a map keyed by `api`, `worker`, and `frontend`, matching the ECR resources.
- `bucket-guard.sh` has no printed input contract. Assumption: it reads `BUCKET_NAME` and `FORCE_DESTROY_ARTIFACTS` from the environment, exits 0 to allow destruction, and exits nonzero to refuse; tests provide a stub `aws` on `PATH`.
- The verify environment’s Terraform/provider cache is not named in the supplied facts. Assumption: Terraform 1.10 and `hashicorp/aws ~> 5.70` can be initialized by `terraform init` in Phase 1 and Phase 2 Verify blocks.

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

