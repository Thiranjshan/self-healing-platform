data "archive_file" "approval" {
  type             = "zip"
  source_file      = "${path.module}/lambda/approval.py"
  output_path      = "${path.module}/approval.zip"
  output_file_mode = "0644"
}

resource "aws_cloudwatch_log_group" "approval" {
  name              = "/aws/lambda/${var.name}-approval"
  retention_in_days = 7
}

resource "aws_iam_role" "approval" {
  name = "${var.name}-approval"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

# pure logic: it may only write its own logs
resource "aws_iam_role_policy" "approval" {
  name = "write-own-logs"
  role = aws_iam_role.approval.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
      Resource = "${aws_cloudwatch_log_group.approval.arn}:*"
      },
      {
        Effect   = "Allow"
        Action   = ["dynamodb:PutItem", "dynamodb:GetItem", "dynamodb:DeleteItem"]
        Resource = aws_dynamodb_table.approval.arn
      },
      {
        Effect   = "Allow"
        Action   = "sns:Publish"
        Resource = var.topic_arn
      },
      {
        Effect   = "Allow"
        Action   = "states:SendTaskSuccess"
        Resource = "*"
      }

    ]
  })
}

resource "aws_lambda_function" "approval" {
  function_name    = "${var.name}-approval"
  role             = aws_iam_role.approval.arn
  runtime          = "python3.13"
  handler          = "approval.handler"
  filename         = data.archive_file.approval.output_path
  source_code_hash = data.archive_file.approval.output_base64sha256
  timeout          = 30
  memory_size      = 128
  environment {
    variables = {
      TABLE_NAME = aws_dynamodb_table.approval.name
      TOPIC_ARN  = var.topic_arn
    }
  }
  depends_on = [aws_cloudwatch_log_group.approval, aws_iam_role_policy.approval]
}

resource "aws_dynamodb_table" "approval" {
  name         = "${var.name}-approvals"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "id"

  attribute {
    name = "id"
    type = "S"
  }

  ttl {
    attribute_name = "expires_at"
    enabled        = true
  }
}

resource "aws_lambda_function_url" "approval" {
  function_name      = aws_lambda_function.approval.function_name
  authorization_type = "NONE"
}

resource "aws_lambda_permission" "approval_url" {
  statement_id           = "AllowPublicFunctionUrl"
  action                 = "lambda:InvokeFunctionUrl"
  function_name          = aws_lambda_function.approval.function_name
  principal              = "*"
  function_url_auth_type = "NONE"
}

resource "aws_lambda_permission" "approval_via_url" {
  statement_id             = "AllowInvokeOnlyViaFunctionUrl"
  action                   = "lambda:InvokeFunction"
  function_name            = aws_lambda_function.approval.function_name
  principal                = "*"
  invoked_via_function_url = true
}