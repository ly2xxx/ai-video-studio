# EKS would make this log group by itself, keep it for ever, and leave it behind.
resource "aws_cloudwatch_log_group" "cluster" {
  name              = "/aws/eks/${var.app_name}/cluster"
  retention_in_days = 7
}

# Creates the EKS control plane.
# EKS encrypts everything that Kubernetes stores, Secrets too, with a key of AWS. One of our own costs extra.
#trivy:ignore:AWS-0039
resource "aws_eks_cluster" "cluster" {
  name     = var.app_name
  version  = var.kubernetes_version
  role_arn = aws_iam_role.cluster.arn

  enabled_cluster_log_types = ["api", "audit"]

  access_config {
    authentication_mode                         = "API"
    bootstrap_cluster_creator_admin_permissions = true
  }

  vpc_config {
    subnet_ids = aws_subnet.public[*].id

    # Without a VPN there is no other way in. Only the networks in public_access_cidrs get an answer.
    #trivy:ignore:AWS-0040
    endpoint_public_access = true
    public_access_cidrs    = var.public_access_cidrs

    # Nodes use this one: their own addresses aren't in public_access_cidrs.
    endpoint_private_access = true
  }

  depends_on = [
    aws_cloudwatch_log_group.cluster,
    aws_iam_role_policy_attachment.cluster_policy,
  ]
}

resource "aws_launch_template" "nodes" {
  name_prefix = "${var.app_name}-nodes-"

  # A pod is one hop further away than its node, so it can't borrow the node's role.
  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
  }

  block_device_mappings {
    device_name = "/dev/xvda"

    ebs {
      volume_size           = var.node_disk_gb
      volume_type           = "gp3"
      encrypted             = true
      delete_on_termination = true
    }
  }

  # The provider's default tags don't reach what a node group launches.
  dynamic "tag_specifications" {
    for_each = ["instance", "volume"]

    content {
      resource_type = tag_specifications.value
      tags = {
        Name        = "${var.app_name}-node"
        Application = var.app_name
        ManagedBy   = "Terraform"
      }
    }
  }
}

resource "aws_eks_node_group" "default" {
  cluster_name    = aws_eks_cluster.cluster.name
  node_group_name = "default"
  node_role_arn   = aws_iam_role.nodes.arn

  # Follows the control plane. Without this, a new kubernetes_version would leave the nodes behind.
  version = aws_eks_cluster.cluster.version

  # One zone only: a volume can't leave the zone it was made in, and the database's has to find a node.
  subnet_ids = [aws_subnet.public[0].id]

  ami_type       = "AL2023_x86_64_STANDARD"
  instance_types = [var.node_instance_type]
  capacity_type  = "ON_DEMAND"

  launch_template {
    id      = aws_launch_template.nodes.id
    version = aws_launch_template.nodes.latest_version
  }

  scaling_config {
    desired_size = var.node_count
    min_size     = var.node_min_count
    max_size     = var.node_max_count
  }

  update_config {
    max_unavailable = 1
  }

  # Nodes that can't launch make Terraform fail, and write it into the state, in good time.
  # A first node takes longer than a replacement: it pulls the VPC CNI image and waits for the add-ons' start
  # taints to lift. 15 minutes was enough to plan and not enough to wait.
  timeouts {
    create = "30m"
    update = "30m"
    delete = "20m"
  }

  # What nodes need before they can join, and until the last one is gone: their way out, and the
  # addon that gives pods their addresses and takes them back.
  depends_on = [
    aws_eks_addon.vpc_cni,
    aws_iam_role_policy_attachment.nodes,
    aws_route_table_association.public,
  ]
}

# Gives pods their addresses, and keeps to the chart's NetworkPolicies.
resource "aws_eks_addon" "vpc_cni" {
  cluster_name                = aws_eks_cluster.cluster.name
  addon_name                  = "vpc-cni"
  configuration_values        = jsonencode({ enableNetworkPolicy = "true" })
  resolve_conflicts_on_create = "OVERWRITE"
  resolve_conflicts_on_update = "OVERWRITE"
}

# Gives pods the credentials of their role.
resource "aws_eks_addon" "pod_identity" {
  cluster_name                = aws_eks_cluster.cluster.name
  addon_name                  = "eks-pod-identity-agent"
  resolve_conflicts_on_create = "OVERWRITE"
  resolve_conflicts_on_update = "OVERWRITE"
}

# Makes the volumes that pods ask for. It is ready only when its pods run, so it waits for a node.
resource "aws_eks_addon" "ebs_csi" {
  cluster_name                = aws_eks_cluster.cluster.name
  addon_name                  = "aws-ebs-csi-driver"
  resolve_conflicts_on_create = "OVERWRITE"
  resolve_conflicts_on_update = "OVERWRITE"

  # Its rights go last, because it still has volumes to delete.
  depends_on = [
    aws_eks_node_group.default,
    aws_eks_pod_identity_association.ebs_csi,
    aws_iam_role_policy_attachment.ebs_csi,
  ]
}
