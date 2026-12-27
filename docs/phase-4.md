# Phase 4: to AWS, and away again

Two pieces put the studio on the smallest sensible EKS cluster and take it down without leftovers. Read [`design.md`](design.md) first. These sections are
checked against the merged code, and corrected, before each piece starts.

## Conventions from microservices-lab

Read from `ly2xxx/microservices-lab` at `bc96064`, `terraform/`:

- One flat folder, a file per subject: `backend.tf`, `providers.tf`, `variables.tf`, `network.tf`, `container-registry.tf`, `iam.tf`, `kubernetes-cluster.tf`, `outputs.tf`. A short comment says why each resource exists.
- `required_version >= 1.5.6`, provider `hashicorp/aws ~> 5.70`, `default_tags` with `Application` and `ManagedBy = "Terraform"`, names built from `var.app_name`, region `eu-west-1`.
- Partial `backend "s3" {}` with `backend.hcl`. Every variable has a description; sizes and names have validations.
- Access from pods is EKS Pod Identity: a role trusted by `pods.eks.amazonaws.com` (`sts:AssumeRole`, `sts:TagSession`) and an `aws_eks_pod_identity_association`; add-ons `vpc-cni`, `eks-pod-identity-agent` and `aws-ebs-csi-driver`.
- One on-demand node group, `c7i-flex.large`, 1 node, 1 to 3, with 15-minute timeouts so a failed launch is recorded.
- The lab uses the **default VPC** and makes no network. This project makes a small one of its own (decided with the owner): the same cost, apart from everything else, and destroyed with the rest.

## Piece 15: Terraform

The least AWS that can run the studio, with nothing left behind after `terraform destroy`. **Three phases, with exactly these files.** Nobody has to have an AWS account to test it.
**The pipeline's machines have no `terraform`.** A phase's Verify command is only its `python -m pytest`, with that phase's test files, and none of these tests starts Terraform. CI's job `terraform` installs it and runs the rest.

**Phase 1, the network, the registries and the bucket**: `infra/terraform/backend.tf`, `infra/terraform/backend.hcl.example`, `infra/terraform/providers.tf`, `infra/terraform/.terraform.lock.hcl`, `infra/terraform/variables.tf`, `infra/terraform/network.tf`, `infra/terraform/container-registry.tf`, `infra/terraform/artifact-storage.tf`, `infra/terraform/bucket-guard.sh`, `.gitignore`, `tests/infra/__init__.py`, `tests/infra/test_bucket_guard.py`.

- `required_version >= 1.10` (the state's lock file came with it), provider `hashicorp/aws ~> 5.70`. The conventions above hold for the rest.
- Variables, each described: `app_name` (`ai-video-studio`), `aws_region` (`eu-west-1`), `vpc_cidr` (a /16), `kubernetes_version` (`1.37`), `public_access_cidrs` (**no default**, so that nobody opens the Kubernetes API to the world by accident), `node_instance_type` (`t3.large`: FFmpeg and Postgres need its 8 GB), `node_count`, `node_min_count`, `node_max_count` (1, 1, 3, in this order), `node_disk_gb` (40), `app_namespace`, `app_service_account`, `force_destroy_artifacts` (false).
- **Network**: a VPC, two public subnets with the load balancer's tags, an internet gateway, one route table, S3's gateway endpoint (free), **no NAT gateway**. No security group of its own: EKS makes one that lets in only the cluster. Three zones where AWS can't put a control plane are left out by their ids.
- **ECR**: `api`, `worker`, `frontend`, scanned on push, the newest 10 images kept, `force_delete`.
- **S3**: private, encrypted, TLS only, no versions; `tmp/` expires after 1 day and unfinished uploads after 1.
- `terraform destroy` takes a bucket's settings away before it finds out that the bucket isn't empty. So `terraform_data.artifacts_guard` is destroyed first, and its `bucket-guard.sh` stops there while the bucket has files and `force_destroy_artifacts` wasn't applied. The test runs the script with an `aws` of its own.

**Phase 2, the cluster and who may do what**: `infra/terraform/iam.tf`, `infra/terraform/kubernetes-cluster.tf`, `infra/terraform/outputs.tf`, `infra/terraform/tests/studio.tftest.hcl`, `tests/infra/test_terraform.py`, `.github/workflows/ci.yml`, `tests/test_ci.py`.

- **EKS**: logs `api` and `audit` in a log group of Terraform's own, kept 7 days (EKS's own would stay for ever); access by API; the private endpoint is on, for the nodes. Add-ons `vpc-cni` (with network policies, before the nodes), `eks-pod-identity-agent`, `aws-ebs-csi-driver` (after them).
- **Nodes**: one group in **one zone**, because a volume can't follow a node into another; it follows the control plane's version; encrypted gp3 disks; IMDSv2 only with hop limit 1, so that a pod can't take the node's role; timeouts of 15 to 20 minutes.
- **IAM**: roles for the cluster, the nodes, the volumes' driver and the app, the last two through Pod Identity. The app may `s3:GetObject`, `s3:PutObject`, `s3:DeleteObject` and `s3:AbortMultipartUpload` on the bucket's `runs/*` and `tmp/*`, and `s3:ListBucket` on the bucket, without a condition: with one, S3 answers 403 for a missing file.
- **Outputs**: `cluster_name`, `aws_region`, `ecr_repository_urls`, `s3_bucket_name`, `app_namespace`, `app_service_account_name`, `app_service_account_role_arn`, `kubeconfig_command`, `ecr_login_command`. No `helm_release`, no Kubernetes provider.
- `studio.tftest.hcl` applies everything to a mocked provider and checks the promises: S3 rights, a private bucket, hop limit, zones, the bucket's toggle, and what the variables refuse. `test_terraform.py` reads the files: no NAT gateway, no RDS, no ElastiCache, no access key, every variable and output described. CI's job `terraform` runs `terraform fmt -check -recursive`, `init -backend=false -lockfile=readonly`, `validate` and `test`.

**Phase 3, from Terraform to the chart**: `scripts/helm_values.py`, `tests/infra/test_helm_values.py`, `pyproject.toml`, `Makefile`, `README.md`.

- `make helm-values` runs `terraform -chdir=infra/terraform output -json | python scripts/helm_values.py deploy/helm/values-eks.yaml` (git-ignored). It writes `images.<name>.repository`, `serviceAccount.name`, `storage.bucket` and `storage.region`, and names the outputs that are missing instead of a file with gaps. mypy checks `scripts`, too.

## Piece 16: Helm, CI and the runbook

The app ships by itself, with its own chart, and one page takes a person from nothing to a film on EKS and back to nothing.

- **`deploy/helm/ai-video-studio/`**: Deployments and Services for `api` and `frontend`, a `worker` Deployment (CPU and memory requests and limits, `emptyDir` scratch with a size limit, `terminationGracePeriodSeconds` 90 over the worker's 60 s grace), an Ingress, a ServiceAccount for Pod Identity, a migration Job before
  install and upgrade, and `litellmProxy.enabled`.
- **In the cluster by default**: `inClusterPostgres.enabled` (pgvector, a StatefulSet with a volume) and `inClusterRedis.enabled`. `externalDatabase` and `externalRedis` replace them; both on, or neither, stops the template with a clear message.
- **Secrets** only by `existingSecret`; the chart never makes one from values. `values.schema.json` refuses unknown keys. An enabled Ingress needs the API token's secret.
- **Pods**: not root, read-only root file system, no added capabilities, `seccompProfile: RuntimeDefault`, probes, a PodDisruptionBudget when there is more than one replica, NetworkPolicies so only the app reaches Postgres and Redis.
- **`ci.yml`**: `helm lint --strict`; `helm template` with the defaults and with `ci/external-values.yaml` (external database and Redis, LiteLLM on), both checked by `kubeconform` and by pytest on the rendered objects.
- **`docs/deploy-eks.md`**: `terraform apply` → build and push to ECR → secrets → `helm upgrade --install` → smoke test → what it costs per hour → `helm uninstall` and `terraform destroy`, with a check that nothing is left. `Makefile` targets for each step. Nothing here deploys by itself.
