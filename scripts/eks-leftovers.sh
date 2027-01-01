#!/usr/bin/env bash
# Deletes what Terraform made and never wrote down, because its run was cancelled half way: node groups, the
# cluster, and subnets. `terraform destroy` doesn't know of them, and fails at the network that they are in.
#
# It touches only what has this studio's tags and is not in the state. Needs AWS_REGION and APP_NAME.
set -euo pipefail

cd "$(dirname "$0")/.."
: "${AWS_REGION:?set AWS_REGION}" "${APP_NAME:?set APP_NAME}"
export AWS_REGION AWS_DEFAULT_REGION=$AWS_REGION AWS_PAGER=""

state=$(terraform -chdir=infra/terraform show -json)
# The identities that Terraform knows of one type.
known() { jq --raw-output --arg type "$1" '.values.root_module.resources[]? | select(.type == $type) | .values.id' <<< "$state"; }
# Whether a line of the first text is the second one.
has() { grep --quiet --line-regexp --fixed-strings -- "$2" <<< "$1"; }

if cluster=$(aws eks describe-cluster --name "$APP_NAME" --query cluster --output json 2>&1); then
  ours=$(jq --raw-output --arg app "$APP_NAME" '.tags.ManagedBy == "Terraform" and .tags.Application == $app' <<< "$cluster")
  [ "$ours" = true ] || { echo "the cluster $APP_NAME has not this studio's tags, so it is left alone" >&2; exit 1; }

  clusters=$(known aws_eks_cluster)
  if ! has "$clusters" "$APP_NAME" && [ "$(jq --raw-output .status <<< "$cluster")" = CREATING ]; then
    echo "the cluster $APP_NAME is still being made, and can't be deleted before it is"
    aws eks wait cluster-active --name "$APP_NAME" || true # one that failed can be deleted, too
  fi

  groups=$(known aws_eks_node_group)
  for group in $(aws eks list-nodegroups --cluster-name "$APP_NAME" --query 'nodegroups[]' --output text); do
    if [ "$group" != None ] && ! has "$groups" "$APP_NAME:$group"; then
      echo "deleting the forgotten node group $group"
      aws eks delete-nodegroup --cluster-name "$APP_NAME" --nodegroup-name "$group" > /dev/null
      aws eks wait nodegroup-deleted --cluster-name "$APP_NAME" --nodegroup-name "$group"
    fi
  done

  if ! has "$clusters" "$APP_NAME"; then
    echo "deleting the forgotten cluster $APP_NAME"
    [ "$(jq --raw-output .status <<< "$cluster")" = DELETING ] || aws eks delete-cluster --name "$APP_NAME" > /dev/null
    aws eks wait cluster-deleted --name "$APP_NAME"
  fi
elif [[ "$cluster" != *ResourceNotFoundException* ]]; then
  echo "$cluster" >&2
  exit 1
fi

subnets=$(known aws_subnet)
for subnet in $(aws ec2 describe-subnets --filters "Name=tag:Application,Values=$APP_NAME" Name=tag:ManagedBy,Values=Terraform \
  --query 'Subnets[].SubnetId' --output text); do
  if [ "$subnet" != None ] && ! has "$subnets" "$subnet"; then
    echo "deleting the forgotten subnet $subnet"
    aws ec2 delete-subnet --subnet-id "$subnet"
  fi
done
