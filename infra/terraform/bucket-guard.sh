#!/bin/sh
# Fails while the bucket has files in it, unless force_destroy_artifacts was applied. Changes nothing.
set -eu

[ "$FORCE" = "true" ] && exit 0

first=$(aws s3api list-objects-v2 --bucket "$BUCKET" --region "$REGION" --max-keys 1 --query 'Contents[0].Key' --output text)
[ "$first" = "None" ] && exit 0

echo "$BUCKET still has files. Nothing of it was changed. To delete them all, run" >&2
echo "terraform apply -var force_destroy_artifacts=true, and then terraform destroy again." >&2
exit 1
