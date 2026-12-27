# Base da conta, aplicada uma vez no seu computador: estado, imagens, papéis e orçamento.
# Todas as permissões ficam aqui. Assim, o deploy pelo GitHub não pode criar nem ampliar papéis.

terraform {
  required_version = ">= 1.11"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.75"
    }
  }
}

variable "region" {
  type    = string
  default = "us-east-1"
}

variable "budget_email" {
  type        = string
  description = "Recebe os avisos do orçamento da AWS."
}

variable "github_subject" {
  type        = string
  description = "Prefixo da identidade do repositório no GitHub, com os números que não mudam."
  default     = "repo:Douglas-Felipe@71889220/second-brain@1512638203"
}

provider "aws" {
  region = var.region
  default_tags {
    tags = { project = "second-brain" }
  }
}

data "aws_caller_identity" "current" {}

locals {
  account      = data.aws_caller_identity.current.account_id
  environments = toset(["diary", "demo"])
  regional     = { for service in ["lambda", "sqs", "events", "logs", "sns", "cloudwatch"] : service => "arn:aws:${service}:${var.region}:${local.account}" }
}

# Estado do Terraform. Contém segredos.

resource "aws_s3_bucket" "state" {
  bucket = "second-brain-state-${local.account}"
  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_public_access_block" "state" {
  bucket                  = aws_s3_bucket.state.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "state" {
  bucket = aws_s3_bucket.state.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_versioning" "state" {
  bucket = aws_s3_bucket.state.id
  versioning_configuration {
    status = "Enabled"
  }
}

# Imagens. Uma etiqueta publicada não pode ser trocada por outra imagem.

resource "aws_ecr_repository" "app" {
  name                 = "second-brain"
  image_tag_mutability = "IMMUTABLE"
}

resource "aws_ecr_lifecycle_policy" "app" {
  repository = aws_ecr_repository.app.name
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Guarda as 10 imagens mais recentes"
      selection    = { tagStatus = "any", countType = "imageCountMoreThan", countNumber = 10 }
      action       = { type = "expire" }
    }]
  })
}

resource "aws_ecr_repository_policy" "app" {
  repository = aws_ecr_repository.app.name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = ["ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer"]
      Condition = { StringLike = { "aws:sourceArn" = "${local.regional.lambda}:function:second-brain-*" } }
    }]
  })
}

# Papéis das funções

data "aws_iam_policy_document" "lambda_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "api" {
  for_each           = local.environments
  name               = "second-brain-${each.key}-api"
  assume_role_policy = data.aws_iam_policy_document.lambda_trust.json
}

resource "aws_iam_role" "worker" {
  for_each           = local.environments
  name               = "second-brain-${each.key}-worker"
  assume_role_policy = data.aws_iam_policy_document.lambda_trust.json
}

resource "aws_iam_role_policy" "api" {
  for_each = local.environments
  name     = "api"
  role     = aws_iam_role.api[each.key].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${local.regional.logs}:log-group:/aws/lambda/second-brain-${each.key}-api:*"
      },
      {
        Effect   = "Allow"
        Action   = "sqs:SendMessage"
        Resource = "${local.regional.sqs}:second-brain-${each.key}-entries"
      },
    ]
  })
}

resource "aws_iam_role_policy" "worker" {
  for_each = local.environments
  name     = "worker"
  role     = aws_iam_role.worker[each.key].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${local.regional.logs}:log-group:/aws/lambda/second-brain-${each.key}-worker:*"
      },
      {
        Effect = "Allow"
        Action = [
          "sqs:SendMessage", "sqs:ReceiveMessage", "sqs:DeleteMessage",
          "sqs:ChangeMessageVisibility", "sqs:GetQueueAttributes",
        ]
        Resource = "${local.regional.sqs}:second-brain-${each.key}-entries"
      },
      {
        # Só grava: a função não lê nem apaga cópias antigas.
        Effect   = "Allow"
        Action   = "s3:PutObject"
        Resource = "arn:aws:s3:::second-brain-${each.key}-backups-${local.account}/*"
      },
    ]
  })
}

# Papel do deploy, um por ambiente. O GitHub entra sem chave fixa.

resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

resource "aws_iam_role" "deploy" {
  for_each = local.environments
  name     = "second-brain-${each.key}-deploy"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Federated = aws_iam_openid_connect_provider.github.arn }
      Action    = "sts:AssumeRoleWithWebIdentity"
      Condition = {
        StringEquals = {
          "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
          "token.actions.githubusercontent.com:sub" = "${var.github_subject}:environment:${each.key}"
        }
      }
    }]
  })
}

resource "aws_iam_role_policy" "deploy" {
  for_each = local.environments
  name     = "deploy"
  role     = aws_iam_role.deploy[each.key].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect    = "Allow"
        Action    = "s3:ListBucket"
        Resource  = aws_s3_bucket.state.arn
        Condition = { StringLike = { "s3:prefix" = "${each.key}/*" } }
      },
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:PutObject"]
        Resource = "${aws_s3_bucket.state.arn}/${each.key}/*"
      },
      {
        Effect   = "Allow"
        Action   = "s3:DeleteObject"
        Resource = "${aws_s3_bucket.state.arn}/${each.key}/terraform.tfstate.tflock"
      },
      {
        Effect   = "Allow"
        Action   = "ecr:GetAuthorizationToken"
        Resource = "*"
      },
      {
        Effect = "Allow"
        Action = [
          "ecr:BatchCheckLayerAvailability", "ecr:BatchGetImage", "ecr:CompleteLayerUpload",
          "ecr:DescribeImages", "ecr:DescribeRepositories", "ecr:GetDownloadUrlForLayer",
          "ecr:GetRepositoryPolicy", "ecr:InitiateLayerUpload", "ecr:PutImage", "ecr:UploadLayerPart",
        ]
        Resource = aws_ecr_repository.app.arn
      },
      {
        Effect   = "Allow"
        Action   = "lambda:*"
        Resource = "${local.regional.lambda}:function:second-brain-${each.key}-*"
      },
      {
        # A ligação com a fila não tem nome próprio; a condição a limita às funções deste ambiente.
        Effect    = "Allow"
        Action    = ["lambda:CreateEventSourceMapping", "lambda:UpdateEventSourceMapping", "lambda:DeleteEventSourceMapping"]
        Resource  = "*"
        Condition = { ArnLike = { "lambda:FunctionArn" = "${local.regional.lambda}:function:second-brain-${each.key}-*" } }
      },
      {
        Effect = "Allow"
        Action = [
          "lambda:GetEventSourceMapping", "lambda:ListEventSourceMappings", "lambda:ListTags",
          "lambda:TagResource", "logs:DescribeLogGroups", "cloudwatch:DescribeAlarms", "sns:GetSubscriptionAttributes",
        ]
        Resource = "*"
      },
      {
        Effect = "Allow"
        Action = ["sqs:*", "events:*", "logs:*", "sns:*", "cloudwatch:*"]
        Resource = [
          "${local.regional.sqs}:second-brain-${each.key}-*",
          "${local.regional.events}:rule/second-brain-${each.key}-*",
          "${local.regional.logs}:log-group:/aws/lambda/second-brain-${each.key}-*",
          "${local.regional.sns}:second-brain-${each.key}-*",
          "${local.regional.cloudwatch}:alarm:second-brain-${each.key}-*",
        ]
      },
      {
        # Configura o bucket das cópias. Sem PutBucketPolicy, não pode liberar para si o conteúdo.
        Effect = "Allow"
        Action = [
          "s3:CreateBucket", "s3:ListBucket", "s3:GetBucket*", "s3:Get*Configuration",
          "s3:PutBucketPublicAccessBlock", "s3:PutBucketTagging", "s3:PutBucketVersioning",
          "s3:PutEncryptionConfiguration", "s3:PutLifecycleConfiguration",
        ]
        Resource = "arn:aws:s3:::second-brain-${each.key}-backups-${local.account}"
      },
      {
        Effect    = "Allow"
        Action    = "iam:PassRole"
        Resource  = [aws_iam_role.api[each.key].arn, aws_iam_role.worker[each.key].arn]
        Condition = { StringEquals = { "iam:PassedToService" = "lambda.amazonaws.com" } }
      },
    ]
  })
}

# Orçamento da conta inteira. Só avisa: a AWS não interrompe os serviços.

resource "aws_budgets_budget" "monthly" {
  name         = "second-brain"
  budget_type  = "COST"
  limit_amount = "5"
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  dynamic "notification" {
    for_each = [50, 100]
    content {
      comparison_operator        = "GREATER_THAN"
      threshold                  = notification.value
      threshold_type             = "PERCENTAGE"
      notification_type          = "ACTUAL"
      subscriber_email_addresses = [var.budget_email]
    }
  }
}

output "state_bucket" {
  value = aws_s3_bucket.state.id
}

output "deploy_roles" {
  value = { for name, role in aws_iam_role.deploy : name => role.arn }
}
