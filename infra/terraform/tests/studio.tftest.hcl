# What must hold for every change of the infrastructure. AWS is a stand-in: `terraform test` needs
# no account and makes nothing.

mock_provider "aws" {
  mock_data "aws_availability_zones" {
    defaults = { names = ["eu-west-1a", "eu-west-1b", "eu-west-1c"] }
  }
  mock_data "aws_caller_identity" {
    defaults = { account_id = "123456789012" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/studio" }
  }
  mock_resource "aws_s3_bucket" {
    defaults = { arn = "arn:aws:s3:::studio-files" }
  }
  mock_resource "aws_launch_template" {
    defaults = { id = "lt-0123456789abcdef0", latest_version = 1 }
  }
  mock_resource "aws_ecr_repository" {
    defaults = { repository_url = "123456789012.dkr.ecr.eu-west-1.amazonaws.com/ai-video-studio/api" }
  }
}

variables {
  public_access_cidrs = ["203.0.113.7/32"]
}

run "the_app_reaches_its_files_and_nothing_else" {
  assert {
    condition = toset(flatten([
      for statement in jsondecode(aws_iam_role_policy.app.policy).Statement :
      [for pair in setproduct(flatten([statement.Action]), flatten([statement.Resource])) : join(" ", pair)]
      ])) == toset(concat(
      ["s3:ListBucket ${aws_s3_bucket.artifacts.arn}"],
      [for pair in setproduct(["Get", "Put", "Delete"], ["runs", "tmp"]) : "s3:${pair[0]}Object ${aws_s3_bucket.artifacts.arn}/${pair[1]}/*"],
      [for folder in ["runs", "tmp"] : "s3:AbortMultipartUpload ${aws_s3_bucket.artifacts.arn}/${folder}/*"],
    ))
    error_message = "The app's role may only do named things, and only in its own bucket."
  }

  assert {
    condition = alltrue([
      for statement in jsondecode(aws_iam_role_policy.app.policy).Statement :
      !contains(flatten([statement.Action]), "s3:ListBucket") || !can(statement.Condition)
    ])
    error_message = "With a condition on ListBucket, S3 answers 403 for a missing file, and the studio takes it for a refusal."
  }

  assert {
    condition     = jsondecode(aws_iam_role.app.assume_role_policy).Statement[0].Principal == { Service = "pods.eks.amazonaws.com" }
    error_message = "Only EKS Pod Identity may give out the app's role."
  }
}

run "nobody_else_reaches_the_files" {
  assert {
    condition = alltrue([
      aws_s3_bucket_public_access_block.artifacts.block_public_acls,
      aws_s3_bucket_public_access_block.artifacts.block_public_policy,
      aws_s3_bucket_public_access_block.artifacts.ignore_public_acls,
      aws_s3_bucket_public_access_block.artifacts.restrict_public_buckets,
    ])
    error_message = "The bucket must stay closed to the public."
  }
}

run "a_pod_cannot_take_the_role_of_its_node" {
  assert {
    condition = (aws_launch_template.nodes.metadata_options[0].http_tokens == "required"
    && aws_launch_template.nodes.metadata_options[0].http_put_response_hop_limit == 1)
    error_message = "Nodes must answer only IMDSv2, and only themselves."
  }
}

run "one_zone_for_the_nodes_and_two_for_the_control_plane" {
  assert {
    condition     = length(aws_eks_node_group.default.subnet_ids) == 1 && length(aws_eks_cluster.cluster.vpc_config[0].subnet_ids) == 2
    error_message = "A volume can't follow a node into another zone, and EKS asks for two."
  }

  assert {
    condition     = aws_eks_node_group.default.version == var.kubernetes_version
    error_message = "The nodes must get a new version together with the control plane."
  }
}

run "films_are_kept_unless_the_lab_says_otherwise" {
  assert {
    condition     = !aws_s3_bucket.artifacts.force_destroy
    error_message = "By default, `terraform destroy` must stop at a bucket with films in it."
  }
}

run "a_lab_can_be_taken_away_whole" {
  variables {
    force_destroy_artifacts = true
  }

  assert {
    condition     = aws_s3_bucket.artifacts.force_destroy && alltrue([for repository in aws_ecr_repository.app : repository.force_delete])
    error_message = "With force_destroy_artifacts, nothing may hold up `terraform destroy`."
  }
}

run "a_tag_always_means_the_same_image" {
  command = plan

  assert {
    condition     = alltrue([for repository in aws_ecr_repository.app : repository.image_tag_mutability == "IMMUTABLE"])
    error_message = "Nobody may put other code behind a tag that is there."
  }
}

run "the_kubernetes_api_is_opened_to_somebody_by_name" {
  command = plan

  variables {
    public_access_cidrs = []
  }

  expect_failures = [var.public_access_cidrs]
}

run "the_whole_world_is_allowed_when_nobody_has_a_fixed_address" {
  command = plan

  variables {
    public_access_cidrs = ["203.0.113.7/32", "0.0.0.0/0"]
  }

  # A runner's address is not the same twice, so the destroy job cannot name it. What is left is IAM: the API
  # answers an unsigned request with a refusal, not with a cluster.
  assert {
    condition     = aws_eks_cluster.cluster.vpc_config[0].public_access_cidrs == toset(["203.0.113.7/32", "0.0.0.0/0"])
    error_message = "0.0.0.0/0 must be accepted, so that a runner can reach the API."
  }
}

run "something_that_is_not_a_network_is_refused" {
  command = plan

  variables {
    public_access_cidrs = ["203.0.113.7"]
  }

  expect_failures = [var.public_access_cidrs]
}

run "the_nodes_are_counted_in_order" {
  command = plan

  variables {
    node_count = 5
  }

  expect_failures = [var.node_max_count]
}
