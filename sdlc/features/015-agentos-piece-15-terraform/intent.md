<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-4.md#conventions-from-microservices-lab,docs/phase-4.md#piece-15@3df4d64 -->
# Intent: Terraform for the Studio

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Running the AI Video Studio on AWS currently means assembling network, registry, storage, cluster, identity and deployment wiring by hand. That invites drift, accidental public exposure, paid leftovers after teardown, and tests that only people with an AWS account can run. The project needs a smallest-viable AWS definition that is reviewable, repeatable and safe to destroy, and that contributors can verify offline.

## Outcome
The studio has a Terraform configuration in `infra/terraform` that provisions the least AWS needed to run it, in the three phases named in the approved design: network, registries and bucket; cluster and permissions; then a generated Helm values file. The configuration follows the repository's Terraform conventions, destroys without leaving resources behind, and is exercised in CI and tests with a mocked provider so no AWS account is required.

## Done when
- Phase 1's named files exist; the configuration has the required Terraform and AWS provider versions, partial S3 backend plus example, default tags, and described/validated variables; it builds a VPC with two public subnets tagged for the load balancer, an internet gateway, one route table, an S3 gateway endpoint, no NAT gateway and no security group of its own, leaving out the three zones where AWS cannot put a control plane by their ids; three ECR repositories with scan-on-push, newest-ten retention and force delete; a private encrypted TLS-only S3 bucket without versions and with one-day `tmp/` and unfinished-upload expiry; and `bucket-guard.sh`, tested with its own `aws`, refuses bucket destruction while the bucket has files unless `force_destroy_artifacts` was applied.
- Phase 2's named files exist; EKS logs `api` and `audit` to Terraform's own seven-day log group, uses API access with a private endpoint for nodes, installs `vpc-cni` with network policies before nodes and `eks-pod-identity-agent` and `aws-ebs-csi-driver` after them; one node group sits in one zone, follows the control plane version, uses encrypted gp3 disks, IMDSv2 with hop limit 1, and 15-to-20-minute timeouts; IAM roles cover cluster, nodes, volume driver and app through Pod Identity, with app S3 rights limited to the bucket's `runs/*` and `tmp/*` and unconditional `ListBucket`; the named outputs exist and there is no `helm_release` or Kubernetes provider.
- `studio.tftest.hcl` applies everything against a mocked provider and checks the S3 rights, private bucket, hop limit, zones, bucket toggle and refused variables; `tests/infra/test_terraform.py` checks that there is no NAT gateway, RDS, ElastiCache or access key, and that every variable and output is described; CI's `terraform` job runs `terraform fmt -check -recursive`, `init -backend=false -lockfile=readonly`, `validate` and `test`.
- Phase 3's named files and edits exist; `make helm-values` calls `terraform -chdir=infra/terraform output -json` into `scripts/helm_values.py`, writes git-ignored `deploy/helm/values-eks.yaml` with `images.<name>.repository`, `serviceAccount.name`, `storage.bucket` and `storage.region`, and names missing outputs instead of writing gaps; `tests/infra/test_helm_values.py` covers it, and mypy checks `scripts` too.
- `terraform destroy` uses the bucket guard as the first destroy step, and no resource from the configuration is left behind when it succeeds.
- The existing tests still pass.

## Not in scope
- Terraform-managed RDS or ElastiCache, an OPA sidecar, a Temporal cluster, an MCP server, or user accounts.
- A NAT gateway, a default VPC, a Helm release, a Kubernetes provider, or access keys in the configuration.
- Applying the stack to a real AWS account in CI; the Terraform tests use a mocked provider and local script harness.
- Changes to the studio's application code or runtime behaviour; this piece adds infrastructure, scripts, tests, CI, Makefile and README wiring only.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/design.md#rules-for-every-piece`
- `docs/design.md#facts-the-plan-must-not-guess`
- `docs/design.md#done`
- `docs/phase-4.md#conventions-from-microservices-lab`
- `docs/phase-4.md#piece-15`

