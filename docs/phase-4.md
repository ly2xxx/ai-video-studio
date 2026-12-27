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
- **ECR**: `api`, `worker`, `frontend`, scanned on push, tags that can't be moved, the newest 10 images kept, `force_delete`.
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

The app ships by itself, with its own chart, and one page takes a person from nothing to a film on EKS and back to nothing. **Three phases, with exactly these files.**
The pipeline's machines have `helm`, but no `kubeconform`, no `terraform` and no cluster. A phase's Verify command is only its `python -m pytest`, with that phase's test files.

**Phase 1, what Kubernetes needs from the studio**: `src/studio/migrate.py`, `src/studio/graph/checkpointer.py`, `src/studio/artifacts/s3.py`, `tests/graph/test_checkpointer.py`, `tests/artifacts/test_factory.py`.

- `python -m studio.migrate --wait` changes nothing and ends when the tables are up to date: Alembic's heads **and** LangGraph's `checkpoint_migrations`, which counts its own changes (`has_checkpoint_tables`). It waits for a database that doesn't answer yet, and logs what it waits for.
- `python -m studio.migrate` makes the tables as before. S3's links name the region in `us-east-1`, too (`us_east_1_regional_endpoint: regional`), because the page allows films from that address only.

**Phase 2, the chart**: everything in `deploy/helm/ai-video-studio/`: `Chart.yaml`, `.helmignore`, `values.yaml`, `values.schema.json`, `ci/default-values.yaml`, `ci/external-values.yaml`, `files/litellm.yaml` (moved from `deploy/litellm/config.yaml`, which goes away; Compose mounts it from here),
`templates/_helpers.tpl`, `templates/checks.yaml`, `templates/serviceaccount.yaml`, `templates/migrate.yaml`, `templates/api.yaml`, `templates/api-policy.yaml`, `templates/worker.yaml`, `templates/frontend.yaml`, `templates/postgres.yaml`, `templates/redis.yaml`, `templates/litellm.yaml`, `templates/disruption.yaml`, `templates/storageclass.yaml`, `templates/NOTES.txt`.
Also `docker-compose.yml`, `.env.example`, `tests/test_compose.py`, `tests/deploy/__init__.py`, `tests/deploy/conftest.py`, `tests/deploy/test_chart.py`, `pyproject.toml`, `.github/workflows/ci.yml`, `tests/test_ci.py`.

- **Values**: `images.tag`, `images.<api|worker|frontend>.repository`, `serviceAccount.name`, `storage`, `auth.existingSecret` (key `api-token`), `models`, `api`, `worker`, `frontend`, `ingress`, `inClusterPostgres` (`existingSecret` with the key `password`), `externalDatabase` and `externalRedis` (`existingSecret` with the key `url`), `inClusterRedis`, `litellmProxy`. The schema refuses unknown keys. Exactly one database and one Redis, or the template stops with a clear message.
- **Secrets** only by `existingSecret`; the chart never makes one from values. A way in from outside (an Ingress, or a Service that isn't `ClusterIP`) needs the token's secret.
- **The migration** is a Job for each revision, not a hook: a hook runs before the database in the same chart exists. The API and the worker wait for it with `--wait`. The pods of an old version that find newer tables don't start.
- **Updates**: a new API pod is ready before an old one goes. An old worker goes first (`maxSurge: 0`), for a small node has no room for one more; it has 90 seconds, over the worker's 60 s grace, and its jobs wait in the queue. The scratch disk is an `emptyDir` with a limit.
- **Pods**: not root, read-only root file system, no capabilities, `seccompProfile: RuntimeDefault`, probes, requests and limits, no Kubernetes token, a PodDisruptionBudget with more than one replica, and NetworkPolicies: only the app reaches Postgres and Redis, only the frontend reaches the API.
- One release for each namespace, and the proxy's Service is called `litellm`: the models' profiles name it so.
- CI's job `chart` runs `helm lint --strict`, `helm template` with both files of values through `kubeconform`, and `pytest -m helm` on the rendered objects.

**Phase 3, to EKS and back**: `scripts/eks.sh`, `deploy/helm/eks.yaml`, `Makefile`, `.gitignore`, `tests/deploy/test_eks.py`, `docs/deploy-eks.md`, `README.md`.

- `scripts/eks.sh connect | push | deploy | undeploy`, each with a `make` target. It uses `deploy/kubeconfig` and nothing else, so that it never meets another cluster. The images' tag is the commit; `push` refuses changes that are in no commit, new files too, and leaves a tag alone that is there. `undeploy` waits until the disks are gone.
- `deploy/helm/eks.yaml` has what is true for each EKS cluster of piece 15: a storage class for encrypted gp3 disks, and the names of the secrets. `deploy/helm/values-mine.yaml` (git-ignored) is for the owner.
- The runbook: `terraform apply`, the way to the cluster, images, secrets, `make deploy`, a smoke test, what it costs per hour, letting others in, later changes, and the way back in the right order, with a check that nothing is left. Nothing here deploys by itself.
