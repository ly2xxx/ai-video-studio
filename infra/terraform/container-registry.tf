# Creates one repository for each image that the studio is made of.

resource "aws_ecr_repository" "app" {
  for_each = toset(["api", "worker", "frontend"])

  name         = "${var.app_name}/${each.value}"
  force_delete = true

  # A tag is a commit. Once it is there, nobody can put other code behind it.
  image_tag_mutability = "IMMUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_ecr_lifecycle_policy" "app" {
  for_each = aws_ecr_repository.app

  repository = each.value.name

  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Keep only the newest 10 images"
      selection = {
        tagStatus   = "any"
        countType   = "imageCountMoreThan"
        countNumber = 10
      }
      action = { type = "expire" }
    }]
  })
}
