data "aws_caller_identity" "current" {}

data "archive_file" "collect" {
  type             = "zip"
  source_file      = "${path.module}/lambda/collect.py"
  output_path      = "${path.module}/collect.zip"
  output_file_mode = "0644"
}

resource "aws_cloudwatch_log_group" "collect" {
  name              = "/aws/lambda/${var.name}-collect-evidence"
  retention_in_days = 7
}

resource "aws_iam_role" "collect" {
  name = "${var.name}-collect"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

# read-only: look, never change
resource "aws_iam_role_policy" "collect" {
  name = "read-evidence"
  role = aws_iam_role.collect.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = "ecs:DescribeServices"
        Resource = "arn:aws:ecs:ap-southeast-2:${data.aws_caller_identity.current.account_id}:service/${var.name}/*"
      },
      {
        Effect   = "Allow"
        Action   = "sqs:GetQueueAttributes"
        Resource = [var.queue_arn, var.dlq_arn]
      },
      {
        Effect   = "Allow"
        Action   = "logs:FilterLogEvents"
        Resource = "arn:aws:logs:ap-southeast-2:${data.aws_caller_identity.current.account_id}:log-group:/ecs/${var.name}-*:*"
      },
      {
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.collect.arn}:*"
      },
      {
        Effect   = "Allow"
        Action   = "cloudwatch:GetMetricStatistics"
        Resource = "*"
      }
    ]
  })
}

resource "aws_lambda_function" "collect" {
  function_name    = "${var.name}-collect-evidence"
  role             = aws_iam_role.collect.arn
  runtime          = "python3.13"
  handler          = "collect.handler"
  filename         = data.archive_file.collect.output_path
  source_code_hash = data.archive_file.collect.output_base64sha256
  timeout          = 30
  memory_size      = 128

  environment {
    variables = {
      CLUSTER          = var.name
      API_LOG_GROUP    = "/ecs/${var.name}-api"
      WORKER_LOG_GROUP = "/ecs/${var.name}-worker"
      QUEUE_URL        = var.queue_url
      DLQ_URL          = var.dlq_url
    }
  }

  depends_on = [aws_cloudwatch_log_group.collect, aws_iam_role_policy.collect]
}