output "aws_region" {
  description = "Region containing the infrastructure."
  value       = var.aws_region
}

output "cluster_name" {
  description = "Name of the EKS cluster."
  value       = aws_eks_cluster.cluster.name
}

output "ecr_repository_urls" {
  description = "Map of image name to full ECR repository URL."
  value       = { for name, repository in aws_ecr_repository.app : name => repository.repository_url }
}

output "s3_bucket_name" {
  description = "Bucket for the studio's files."
  value       = aws_s3_bucket.artifacts.bucket
}

output "app_namespace" {
  description = "Namespace in which the chart must be installed."
  value       = aws_eks_pod_identity_association.app.namespace
}

output "app_service_account_name" {
  description = "Service account that the API and the worker must use."
  value       = aws_eks_pod_identity_association.app.service_account
}

output "app_service_account_role_arn" {
  description = "Role that EKS Pod Identity gives to that service account. The chart doesn't need it: AWS keeps the link."
  value       = aws_iam_role.app.arn
}

output "kubeconfig_command" {
  description = "Command that configures kubectl for this cluster."
  value       = "aws eks update-kubeconfig --name ${aws_eks_cluster.cluster.name} --region ${var.aws_region}"
}

output "ecr_login_command" {
  description = "Command that authenticates Docker to ECR for the next 12 hours."
  value       = "aws ecr get-login-password --region ${var.aws_region} | docker login --username AWS --password-stdin ${split("/", aws_ecr_repository.app["api"].repository_url)[0]}"
}
