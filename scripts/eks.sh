#!/usr/bin/env bash
# Puts the studio on the cluster that Terraform made, and takes it away again. See docs/deploy-eks.md.
#
#   scripts/eks.sh connect     writes the way to this cluster into deploy/kubeconfig, a file of its own
#   scripts/eks.sh push        builds the three images and sends them to ECR
#   scripts/eks.sh deploy      installs those images, or upgrades to them
#   scripts/eks.sh undeploy    takes the studio away, with its database
#
# The images' tag is the commit; TAG=... names another one.
set -euo pipefail

cd "$(dirname "$0")/.."
# Only this cluster, whatever kubectl uses otherwise. Nobody wants `undeploy` to meet the wrong one.
export KUBECONFIG="$PWD/deploy/kubeconfig"
output() { terraform -chdir=infra/terraform output -raw "$1"; }

connect() {
  command=$(output kubeconfig_command)
  $command --kubeconfig "$KUBECONFIG"
}

push() {
  # With a TAG of your own, it's your word that counts, and git may not even be there.
  changes=""
  [ -n "${TAG:-}" ] || changes=$(git status --porcelain)
  [ -z "$changes" ] ||
    { printf '%s\n' "commit these first, for the images are named after the commit:" "$changes" >&2; exit 1; }
  registries=$(terraform -chdir=infra/terraform output -json ecr_repository_urls)
  login=$(output ecr_login_command)
  sh -c "$login"
  for name in api worker frontend; do
    case $name in
      frontend) recipe=(--file docker/frontend.Dockerfile) ;;
      *) recipe=(--file docker/studio.Dockerfile --target "$name") ;;
    esac
    image="$(jq --exit-status --raw-output ".$name" <<< "$registries"):$tag"
    # A tag in ECR can't be moved. What is there already is the same code.
    ! docker manifest inspect "$image" > /dev/null 2>&1 || { echo "$image is there already"; continue; }
    # The nodes are amd64, also when this computer isn't.
    docker build --platform linux/amd64 "${recipe[@]}" --tag "$image" .
    docker push "$image"
  done
}

deploy() {
  namespace=$(output app_namespace)
  files=(--values deploy/helm/eks.yaml --values deploy/helm/values-eks.yaml)
  [ ! -e deploy/helm/values-mine.yaml ] || files+=(--values deploy/helm/values-mine.yaml)
  helm upgrade --install studio deploy/helm/ai-video-studio --namespace "$namespace" "${files[@]}" \
    --set-string "images.tag=$tag" --wait --timeout 10m
}

undeploy() {
  namespace=$(output app_namespace)
  helm uninstall studio --namespace "$namespace" --ignore-not-found --wait
  volumes=$(kubectl get persistentvolumes --output json |
    jq --raw-output --arg namespace "$namespace" '.items[] | select(.spec.claimRef.namespace == $namespace) | .metadata.name')
  kubectl delete persistentvolumeclaims --namespace "$namespace" --selector app.kubernetes.io/instance=studio
  # The disks are deleted by a program in the cluster. It must still be there, so nobody may destroy the cluster yet.
  [ -z "$volumes" ] || xargs kubectl wait persistentvolume --for=delete --timeout=5m <<< "$volumes"
}

tag=${TAG:-$(git rev-parse --short=12 HEAD)}
case ${1:-} in
  connect | push | deploy | undeploy) "$1" ;;
  *) sed -n '2,9s/^# \{0,1\}//p' "$0" >&2; exit 2 ;;
esac
