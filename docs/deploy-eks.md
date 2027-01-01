# On AWS, and away again

From nothing to a film on a cluster of your own, and back to nothing. Terraform makes the infrastructure, Helm installs the studio, and neither knows
the other: you can take the studio away and keep the cluster. Nothing here runs by itself. Steps 2 to 5 are also one manual workflow,
[Studio (Helm)](../.github/workflows/studio.yml), for a cluster that the workflow Infrastructure (EKS) made.

It takes about half an hour, most of it waiting. **From the first step on it costs money, about $0.20 per hour**, also when nobody makes films:

| In Ireland (`eu-west-1`), December 2026 | US dollars per hour |
| :-- | --: |
| The Kubernetes control plane | 0.100 |
| One `t3.large` node | 0.091 |
| Its public IPv4 address | 0.005 |
| 49 GB of disks | 0.006 |

That is about $150 for a month. Films in S3, traffic, a load balancer and the models come on top.

You need an AWS account with a profile that may create these things, and on your computer `aws`, `terraform` 1.10 or newer, `docker`, `kubectl`, `helm`, `jq`, and `make install` done.

## 1. The infrastructure

The state is kept in a bucket that isn't the studio's, because that one is destroyed at the end. If you have none, make one:

```bash
aws s3api create-bucket --bucket <your state bucket> --region eu-west-1 --create-bucket-configuration LocationConstraint=eu-west-1
aws s3api put-bucket-versioning --bucket <your state bucket> --versioning-configuration Status=Enabled
cp infra/terraform/backend.hcl.example infra/terraform/backend.hcl      # put its name in here
```

Say who may reach the Kubernetes API, which is you:

```bash
echo "public_access_cidrs = [\"$(curl -s https://checkip.amazonaws.com)/32\"]" > infra/terraform/terraform.tfvars

terraform -chdir=infra/terraform init -backend-config=backend.hcl
terraform -chdir=infra/terraform apply
```

When your address changes, `kubectl` gets no answer any more: write the new one and apply again.

## 2. The way to it

```bash
make helm-values      # writes deploy/helm/values-eks.yaml from Terraform's outputs
make connect          # writes deploy/kubeconfig, which only this cluster is in
export KUBECONFIG=$PWD/deploy/kubeconfig
kubectl get nodes
```

The `make` targets below use that file by themselves, so they never meet another cluster.

## 3. The images

```bash
make push
```

It builds the commit that you are on, for the nodes' processors, and names the images after it. That is why it wants your changes committed.

## 4. The secrets

The chart makes no secret and takes no password. It is told their names.

```bash
kubectl create namespace ai-video-studio
kubectl --namespace ai-video-studio create secret generic studio-postgres --from-literal=password="$(openssl rand -hex 24)"
```

That is all for a studio with offline models that only you reach. The rest is up to you, in a file that git ignores, `deploy/helm/values-mine.yaml`:

| To do this | Make a secret | Write into `values-mine.yaml` |
| :-- | :-- | :-- |
| Use OpenAI | `studio-models` with `OPENAI_API_KEY` | `models: { existingSecret: studio-models }` |
| Reach many providers through LiteLLM | `studio-providers` with the providers' keys and a `LITELLM_API_KEY` that you make up and that begins with `sk-`; the same `LITELLM_API_KEY` in `studio-models` | `litellmProxy: { enabled: true, existingSecret: studio-providers }` and the line above |
| Let others in | `studio-auth` with `api-token` | see [Let others in](#let-others-in) |

Put keys into a file and use `--from-env-file=<file>`, so that they don't stay in your shell's history, and delete the file afterwards.
[`values.yaml`](../deploy/helm/ai-video-studio/values.yaml) explains every value, and a misspelled one stops the installation.

## 5. The studio

```bash
make deploy
kubectl --namespace ai-video-studio port-forward service/studio-frontend 8090:80
```

Leave that running, and in another terminal order a film with the offline models. It goes through the whole studio, and its clips go to S3:

```bash
make smoke
```

With a token, put it before the command: `STUDIO_API_TOKEN=<token> make smoke`. Then open <http://localhost:8090>. The way leads through your own access to the cluster, so nobody else is in.

## Later

| | |
| :-- | :-- |
| A new version | commit, `make push`, `make deploy`. The tables are brought up to date first, and the new pods wait for that. If that fails, `make deploy` says so after ten minutes: the old API still answers, but the old worker is gone, and films wait in the queue until a version starts. |
| Back to the one before | `helm --namespace ai-video-studio rollback studio --wait --timeout 10m`, **only when the new version changed no table**. Otherwise the old version finds tables that it doesn't know, and waits for ever. The newer API goes on answering, but the newer worker has made room already, so no film is made. The way out is forward: `make deploy` from the newer commit, or from one that mends it. |
| A changed secret | `kubectl --namespace ai-video-studio rollout restart deployment`. The password of a database that exists isn't changed that way. |
| More films at once | `worker: { replicas: 2 }`. When a node is full, raise `node_count` in Terraform. |
| Something is wrong | `kubectl --namespace ai-video-studio get pods`, then `logs deployment/studio-worker` or `describe pod <name>` |
| RDS and ElastiCache | `inClusterPostgres.enabled: false` and `externalDatabase`, `inClusterRedis.enabled: false` and `externalRedis`. The database needs the extension `vector`. |

The database in the cluster is one pod with one disk, and nobody makes copies of it. That is right for a lab, and not for films that you would miss.

### Let others in

Whoever reaches the studio can spend your money, so the chart insists on a token as soon as there is a way in.

**For a lab**, AWS gives it an address. Make the secret `studio-auth` as below, and then:

```bash
PUBLIC=yes make deploy                                     # prints http://….elb.amazonaws.com
PUBLIC=yes ALLOWED_CIDRS=203.0.113.7/32 make deploy        # the same, for your address only
```

It is plain HTTP, and who listens on the way can read the token. The load balancer costs about $0.03 per hour. A `make deploy` without `PUBLIC=yes` takes the address away again.

**For more than a lab**, use a name of your own and HTTPS. Terraform installs no Ingress controller: with one in the cluster, for example
the AWS Load Balancer Controller, and a certificate for your name:

```bash
kubectl --namespace ai-video-studio create secret generic studio-auth --from-literal=api-token="$(openssl rand -hex 32)"
```

```yaml
auth: { existingSecret: studio-auth }
ingress:
  enabled: true
  className: alb
  host: films.example.com
  annotations:
    alb.ingress.kubernetes.io/scheme: internet-facing
    alb.ingress.kubernetes.io/target-type: ip
    alb.ingress.kubernetes.io/healthcheck-path: /healthz
    alb.ingress.kubernetes.io/certificate-arn: <the certificate's ARN>
    alb.ingress.kubernetes.io/listen-ports: '[{"HTTPS": 443}]'
```

Don't use plain HTTP for anything but a lab: the token would travel where others can read it.

## Away again

**In this order.** The disks and load balancers were made by programs in the cluster. Without the cluster, nobody deletes them, and they go on costing.

```bash
make undeploy                                                                 # the studio, its database and their disks

terraform -chdir=infra/terraform apply -var force_destroy_artifacts=true      # only if the films may go, too
terraform -chdir=infra/terraform destroy
```

Without the middle line, `destroy` stops at a bucket that still has files, and has changed nothing of it. To keep the films, copy them first:
`aws s3 sync s3://<bucket>/runs <folder>`.

Then look whether something is left:

```bash
aws resourcegroupstaggingapi get-resources --region eu-west-1 --tag-filters Key=Application,Values=ai-video-studio --query 'ResourceTagMappingList[].ResourceARN'
aws ec2 describe-volumes --region eu-west-1 --filters Name=tag-key,Values=kubernetes.io/created-for/pvc/name --query 'Volumes[].VolumeId'
aws elbv2 describe-load-balancers --region eu-west-1 --query 'LoadBalancers[].LoadBalancerName'
```

The first list may still name things that are gone, for up to an hour or so. Your state bucket stays. It costs next to nothing, and it is yours to delete.
