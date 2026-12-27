# Creates the bucket for everything the studio keeps as a file: sources, clips, films and captions.

data "aws_caller_identity" "current" {}

resource "aws_s3_bucket" "artifacts" {
  # A bucket's name is taken for the whole world, so it has the account's number.
  bucket        = "${var.app_name}-artifacts-${data.aws_caller_identity.current.account_id}"
  force_destroy = var.force_destroy_artifacts
}

resource "aws_s3_bucket_public_access_block" "artifacts" {
  bucket = aws_s3_bucket.artifacts.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "artifacts" {
  bucket = aws_s3_bucket.artifacts.id

  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

# S3's own keys encrypt the files. A key of one's own costs extra, and guards nothing here that the role doesn't.
#trivy:ignore:AWS-0132
resource "aws_s3_bucket_server_side_encryption_configuration" "artifacts" {
  bucket = aws_s3_bucket.artifacts.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_policy" "artifacts" {
  bucket = aws_s3_bucket.artifacts.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "OnlyOverTls"
      Effect    = "Deny"
      Principal = "*"
      Action    = "s3:*"
      Resource  = [aws_s3_bucket.artifacts.arn, "${aws_s3_bucket.artifacts.arn}/*"]
      Condition = { Bool = { "aws:SecureTransport" = "false" } }
    }]
  })

  # S3 refuses two changes to a bucket's access at the same moment.
  depends_on = [aws_s3_bucket_public_access_block.artifacts]
}

# `terraform destroy` takes a bucket's settings away before the bucket, and only then finds out that
# it isn't empty. This goes first, and stops there while the films are still protected.
resource "terraform_data" "artifacts_guard" {
  input = {
    bucket = aws_s3_bucket.artifacts.bucket
    region = var.aws_region
    force  = var.force_destroy_artifacts
  }

  depends_on = [
    aws_s3_bucket_lifecycle_configuration.artifacts,
    aws_s3_bucket_ownership_controls.artifacts,
    aws_s3_bucket_policy.artifacts,
    aws_s3_bucket_public_access_block.artifacts,
    aws_s3_bucket_server_side_encryption_configuration.artifacts,
  ]

  provisioner "local-exec" {
    when    = destroy
    command = "${path.module}/bucket-guard.sh"
    environment = {
      BUCKET = self.output.bucket
      REGION = self.output.region
      FORCE  = self.output.force
    }
  }
}

# What a worker left behind when it was stopped in the middle of something.
resource "aws_s3_bucket_lifecycle_configuration" "artifacts" {
  bucket = aws_s3_bucket.artifacts.id

  rule {
    id     = "temporary-files"
    status = "Enabled"

    filter {
      prefix = "tmp/"
    }

    expiration {
      days = 1
    }
  }

  rule {
    id     = "unfinished-uploads"
    status = "Enabled"

    filter {}

    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}
