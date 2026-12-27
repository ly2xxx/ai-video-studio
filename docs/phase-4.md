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

The least AWS that can run the studio, with nothing left behind after `terraform destroy`.

- **`infra/terraform/`** follows the conventions above. `network.tf`: a VPC, two public subnets in two zones with the load-balancer tags, an internet gateway, one route table, and **no NAT gateway**; security groups keep nodes closed from outside.
- **EKS** with a node group of `t3.large` by default (2 vCPU, 8 GB: FFmpeg and Postgres need the memory); `public_access_cidrs` is a variable; control-plane logs for `api` and `audit`; encrypted node disks; IMDSv2 only, hop limit 1.
- **ECR**: `api`, `worker`, `frontend`, scanned on push, newest 10 images kept, `force_delete`.
- **S3**: private, encrypted, TLS only, versioning off; lifecycle rules expire `tmp/` after 1 day and unfinished multipart uploads after 1. `force_destroy_artifacts` is false unless the lab turns it on.
- **IAM**: one role for the app's service account through Pod Identity: `s3:GetObject`, `s3:PutObject` and `s3:DeleteObject` on the bucket's `runs/*` and `tmp/*`, and `s3:ListBucket` on the bucket, without a condition on the prefix: with one, S3 answers 403 for a missing file and for the readiness check. The bucket holds nothing but the studio's files. No `*`.
- **Outputs**: `cluster_name`, `aws_region`, `ecr_repository_urls`, `s3_bucket_name`, `app_service_account_role_arn`, `kubeconfig_command`. No `helm_release`, no Kubernetes provider.
- **`scripts/helm_values.py`** and `make helm-values` turn `terraform output -json` into `deploy/helm/values-eks.yaml` (git-ignored); it refuses missing outputs.
- **Tests**: pytest reads the files for the promises above (no NAT, no `helm_release`, no wildcard S3 action, every variable described) and tests the script with a sample output; `ci.yml` runs `terraform fmt -check`, `init -backend=false` and `validate`, and `terraform test` with a mocked provider.

## Piece 16: Helm, CI and the runbook

The app ships by itself, with its own chart, and one page takes a person from nothing to a film on EKS and back to nothing.

- **`deploy/helm/ai-video-studio/`**: Deployments and Services for `api` and `frontend`, a `worker` Deployment (CPU and memory requests and limits, `emptyDir` scratch with a size limit, `terminationGracePeriodSeconds` 90 over the worker's 60 s grace), an Ingress, a ServiceAccount for Pod Identity, a migration Job before
  install and upgrade, and `litellmProxy.enabled`.
- **In the cluster by default**: `inClusterPostgres.enabled` (pgvector, a StatefulSet with a volume) and `inClusterRedis.enabled`. `externalDatabase` and `externalRedis` replace them; both on, or neither, stops the template with a clear message.
- **Secrets** only by `existingSecret`; the chart never makes one from values. `values.schema.json` refuses unknown keys. An enabled Ingress needs the API token's secret.
- **Pods**: not root, read-only root file system, no added capabilities, `seccompProfile: RuntimeDefault`, probes, a PodDisruptionBudget when there is more than one replica, NetworkPolicies so only the app reaches Postgres and Redis.
- **`ci.yml`**: `helm lint --strict`; `helm template` with the defaults and with `ci/external-values.yaml` (external database and Redis, LiteLLM on), both checked by `kubeconform` and by pytest on the rendered objects.
- **`docs/deploy-eks.md`**: `terraform apply` → build and push to ECR → secrets → `helm upgrade --install` → smoke test → what it costs per hour → `helm uninstall` and `terraform destroy`, with a check that nothing is left. `Makefile` targets for each step. Nothing here deploys by itself.
