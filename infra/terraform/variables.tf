# Sets global variables for this Terraform project.

variable "app_name" {
  description = "Name of the cluster, and the beginning of every other name. In lowercase, because ECR and S3 want it so."
  type        = string
  default     = "ai-video-studio"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,30}[a-z0-9]$", var.app_name))
    error_message = "app_name must have 3 to 32 lowercase letters, digits and hyphens, and begin with a letter."
  }
}

variable "aws_region" {
  description = "AWS region in which to create the infrastructure."
  type        = string
  default     = "eu-west-1"
}

variable "vpc_cidr" {
  description = "Addresses of the studio's own network. The two subnets take the first two /20 of it."
  type        = string
  default     = "10.42.0.0/16"

  validation {
    condition     = can(cidrsubnet(var.vpc_cidr, 4, 1)) && can(regex("/16$", var.vpc_cidr))
    error_message = "vpc_cidr must be a /16 network, for example 10.42.0.0/16."
  }
}

variable "kubernetes_version" {
  description = "A supported EKS minor version. `aws eks describe-cluster-versions` lists them."
  type        = string
  default     = "1.37"
}

variable "public_access_cidrs" {
  description = "Who may reach the Kubernetes API from outside, for example [\"203.0.113.7/32\"]. There is no default, so that nobody opens it to the world by accident. [\"0.0.0.0/0\"] is allowed for an address that changes, such as a runner's, and then IAM alone refuses strangers."
  type        = list(string)

  validation {
    condition     = length(var.public_access_cidrs) > 0 && alltrue([for cidr in var.public_access_cidrs : can(cidrnetmask(cidr))])
    error_message = "public_access_cidrs needs at least one IPv4 network, for example [\"203.0.113.7/32\"]. [\"0.0.0.0/0\"] opens the API to every address."
  }
}

variable "node_instance_type" {
  description = "EC2 instance type of the nodes. FFmpeg and Postgres need the 8 GB of the default."
  type        = string
  default     = "c7i-flex.large"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]*\\.[a-z0-9]+$", var.node_instance_type))
    error_message = "node_instance_type must be a valid EC2 instance type name, for example c7i-flex.large"
  }
}

variable "node_count" {
  description = "How many nodes there are at the beginning."
  type        = number
  default     = 1
}

variable "node_min_count" {
  description = "The fewest nodes there may be."
  type        = number
  default     = 1
}

variable "node_max_count" {
  description = "The most nodes there may be. It caps what the cluster can cost."
  type        = number
  default     = 3

  validation {
    condition     = var.node_min_count <= var.node_count && var.node_count <= var.node_max_count
    error_message = "node_min_count, node_count and node_max_count must be in this order."
  }
}

variable "node_disk_gb" {
  description = "Size of a node's disk. Images and FFmpeg's scratch space share it."
  type        = number
  default     = 40
}

variable "app_namespace" {
  description = "Kubernetes namespace of the studio. The chart must be installed there, or its pods get no access to S3."
  type        = string
  default     = "ai-video-studio"
}

variable "app_service_account" {
  description = "Kubernetes service account of the studio's API and worker."
  type        = string
  default     = "ai-video-studio"
}

variable "force_destroy_artifacts" {
  description = "Lets `terraform destroy` delete the bucket with every film in it. For a lab only."
  type        = bool
  default     = false
}
