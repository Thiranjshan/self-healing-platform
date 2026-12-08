data "archive_file" "diagnose" {
  type             = "zip"
  source_file      = "${path.module}/lambda/diagnose.py"
  output_path      = "${path.module}/diagnose.zip"
  output_file_mode = "0644"
}

resource "aws_cloudwatch_log_group" "diagnose" {
  name              = "/aws/lambda/${var.name}-diagnose"
  retention_in_days = 7
}

resource "aws_iam_role" "diagnose" {
  name = "${var.name}-diagnose"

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
resource "aws_iam_role_policy" "diagnose" {
  name = "write-own-logs"
  role = aws_iam_role.diagnose.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
      Resource = "${aws_cloudwatch_log_group.diagnose.arn}:*"
    }]
  })
}

resource "aws_lambda_function" "diagnose" {
  function_name    = "${var.name}-diagnose"
  role             = aws_iam_role.diagnose.arn
  runtime          = "python3.13"
  handler          = "diagnose.handler"
  filename         = data.archive_file.diagnose.output_path
  source_code_hash = data.archive_file.diagnose.output_base64sha256
  timeout          = 30
  memory_size      = 128

  depends_on = [aws_cloudwatch_log_group.diagnose, aws_iam_role_policy.diagnose]
}