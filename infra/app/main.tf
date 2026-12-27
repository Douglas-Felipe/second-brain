# Um ambiente completo: `diary` ou `demo`. Publicado pelo fluxo deploy.yml.

terraform {
  required_version = ">= 1.11"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.75"
    }
  }
  # Bucket e chave do estado chegam por -backend-config.
  backend "s3" {
    use_lockfile = true
  }
}

provider "aws" {
  region = var.region
  default_tags {
    tags = { project = "second-brain", environment = var.environment }
  }
}

data "aws_caller_identity" "current" {}

locals {
  account = data.aws_caller_identity.current.account_id
  name    = "second-brain-${var.environment}"
  image   = "${local.account}.dkr.ecr.${var.region}.amazonaws.com/second-brain:${var.image_tag}"

  # Lidas pelas duas funções. Só o que tem valor é enviado.
  settings = { for name, value in merge(var.settings, var.secrets) : name => value if value != "" }
  # O worker não atende pessoas, então não recebe a senha nem o segredo das sessões.
  api_only = ["APP_PASSWORD_HASH", "SESSION_SECRET"]
  common = {
    QUEUE_URL                    = aws_sqs_queue.entries.url
    OTEL_SERVICE_NAME            = local.name
    AWS_LWA_READINESS_CHECK_PATH = "/healthz"
  }
}

# Fila

resource "aws_sqs_queue" "failed" {
  name                      = "${local.name}-failed"
  message_retention_seconds = 14 * 24 * 3600
}

resource "aws_sqs_queue" "entries" {
  name                       = "${local.name}-entries"
  visibility_timeout_seconds = 360
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.failed.arn
    maxReceiveCount     = 5
  })
}

# Funções

resource "aws_cloudwatch_log_group" "function" {
  for_each          = toset(["api", "worker"])
  name              = "/aws/lambda/${local.name}-${each.key}"
  retention_in_days = 14
}

resource "aws_lambda_function" "api" {
  function_name                  = "${local.name}-api"
  role                           = "arn:aws:iam::${local.account}:role/${local.name}-api"
  package_type                   = "Image"
  image_uri                      = local.image
  memory_size                    = 1024
  timeout                        = 120
  reserved_concurrent_executions = var.api_concurrency
  environment {
    variables = merge(local.settings, local.common, {
      APP_ROLE            = "api"
      AWS_LWA_INVOKE_MODE = "response_stream"
    })
  }
  depends_on = [aws_cloudwatch_log_group.function]
}

resource "aws_lambda_function" "worker" {
  function_name = "${local.name}-worker"
  role          = "arn:aws:iam::${local.account}:role/${local.name}-worker"
  package_type  = "Image"
  image_uri     = local.image
  memory_size   = 1024
  timeout       = 60
  environment {
    variables = merge({ for name, value in local.settings : name => value if !contains(local.api_only, name) }, local.common, {
      APP_ROLE           = "worker"
      BACKUP_DESTINATION = "s3://${aws_s3_bucket.backups.id}/weekly"
      # Um erro 500 marca a execução como falha, em vez de passar despercebido.
      AWS_LWA_ERROR_STATUS_CODES = "500-599"
    })
  }
  depends_on = [aws_cloudwatch_log_group.function]
}

resource "aws_lambda_event_source_mapping" "entries" {
  event_source_arn        = aws_sqs_queue.entries.arn
  function_name           = aws_lambda_function.worker.arn
  function_response_types = ["ReportBatchItemFailures"]
  # Uma anotação por vez: um lote inteiro poderia passar dos 60 s da função.
  batch_size = 1
  scaling_config {
    maximum_concurrency = 2
  }
}

# Endereço público, só da função `api`. O login é feito pela aplicação.

resource "aws_lambda_function_url" "api" {
  function_name      = aws_lambda_function.api.function_name
  authorization_type = "NONE"
  invoke_mode        = "RESPONSE_STREAM"
}

resource "aws_lambda_permission" "url" {
  statement_id           = "PublicUrl"
  function_name          = aws_lambda_function.api.function_name
  action                 = "lambda:InvokeFunctionUrl"
  principal              = "*"
  function_url_auth_type = "NONE"
}

resource "aws_lambda_permission" "invoke_by_url" {
  statement_id             = "PublicInvokeByUrl"
  function_name            = aws_lambda_function.api.function_name
  action                   = "lambda:InvokeFunction"
  principal                = "*"
  invoked_via_function_url = true
}

# Tarefas agendadas, em horário UTC

locals {
  schedules = {
    sweep  = "cron(0 7 * * ? *)"
    backup = "cron(0 8 ? * SUN *)"
  }
}

resource "aws_cloudwatch_event_rule" "task" {
  for_each            = local.schedules
  name                = "${local.name}-${each.key}"
  schedule_expression = each.value
}

resource "aws_cloudwatch_event_target" "task" {
  for_each = local.schedules
  rule     = aws_cloudwatch_event_rule.task[each.key].name
  arn      = aws_lambda_function.worker.arn
  input    = jsonencode({ task = each.key })
}

resource "aws_lambda_permission" "task" {
  for_each      = local.schedules
  statement_id  = "Schedule-${each.key}"
  function_name = aws_lambda_function.worker.function_name
  action        = "lambda:InvokeFunction"
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.task[each.key].arn
}

# Cópias de segurança

resource "aws_s3_bucket" "backups" {
  bucket = "${local.name}-backups-${local.account}"
  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_public_access_block" "backups" {
  bucket                  = aws_s3_bucket.backups.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "backups" {
  bucket = aws_s3_bucket.backups.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_versioning" "backups" {
  bucket = aws_s3_bucket.backups.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "backups" {
  bucket     = aws_s3_bucket.backups.id
  depends_on = [aws_s3_bucket_versioning.backups]
  rule {
    id     = "retention"
    status = "Enabled"
    filter {}
    expiration {
      days = 180
    }
    noncurrent_version_expiration {
      noncurrent_days = 1
    }
  }
}

# Avisos por e-mail: mensagens que falharam e tarefas agendadas com erro

resource "aws_sns_topic" "alerts" {
  name = "${local.name}-alerts"
}

resource "aws_sns_topic_subscription" "email" {
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

resource "aws_cloudwatch_metric_alarm" "failed_messages" {
  alarm_name          = "${local.name}-failed-messages"
  alarm_description   = "Há anotações que não foram processadas após 5 tentativas."
  namespace           = "AWS/SQS"
  metric_name         = "ApproximateNumberOfMessagesVisible"
  dimensions          = { QueueName = aws_sqs_queue.failed.name }
  statistic           = "Maximum"
  period              = 300
  evaluation_periods  = 1
  comparison_operator = "GreaterThanThreshold"
  threshold           = 0
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
}

resource "aws_cloudwatch_metric_alarm" "worker_errors" {
  alarm_name          = "${local.name}-worker-errors"
  alarm_description   = "O processamento, a varredura ou a cópia de segurança falhou."
  namespace           = "AWS/Lambda"
  metric_name         = "Errors"
  dimensions          = { FunctionName = aws_lambda_function.worker.function_name }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  comparison_operator = "GreaterThanThreshold"
  threshold           = 0
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
}
