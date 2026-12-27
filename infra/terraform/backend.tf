# Keeps the state in S3, so that every run and every person works on the same one. The bucket and
# the key are given with `terraform init -backend-config=backend.hcl` (see backend.hcl.example).

terraform {
  backend "s3" {}
}
