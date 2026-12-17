variable "investigator" {
  description = "Optional Gemini advisor. Secret JSON contains api_key; never pass its value to Terraform."
  type = object({
    secret_arn = string
    model      = string
  })
  default = null
  validation {
    condition = var.investigator == null ? true : (
      can(regex("^arn:aws:secretsmanager:[a-z0-9-]+:[0-9]{12}:secret:", var.investigator.secret_arn)) &&
      can(regex("^[A-Za-z0-9._-]{1,100}$", var.investigator.model))
    )
    error_message = "Supply a Secrets Manager ARN and a valid model ID, or null to disable."
  }
}

data "archive_file" "investigator" {
  count            = var.investigator == null ? 0 : 1
  type             = "zip"
  output_path      = "${path.module}/investigator.zip"
  output_file_mode = "0644"
  source {
    content  = file("${path.module}/lambda/investigate.py")
    filename = "investigate.py"
  }
  source {
    content  = file("${path.module}/lambda/investigation_contract.py")
    filename = "investigation_contract.py"
  }
}

resource "aws_cloudwatch_log_group" "investigator" {
  count             = var.investigator == null ? 0 : 1
  name              = "/aws/lambda/${var.name}-investigator"
  retention_in_days = 7
}

resource "aws_iam_role" "investigator" {
  count = var.investigator == null ? 0 : 1
  name  = "${var.name}-investigator"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "lambda.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
}

resource "aws_iam_role_policy" "investigator" {
  count = var.investigator == null ? 0 : 1
  name  = "read-model-key-and-write-own-logs"
  role  = aws_iam_role.investigator[0].id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["secretsmanager:GetSecretValue"], Resource = var.investigator.secret_arn },
      { Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = "${aws_cloudwatch_log_group.investigator[0].arn}:*" }
    ]
  })
}

resource "aws_lambda_function" "investigator" {
  count            = var.investigator == null ? 0 : 1
  function_name    = "${var.name}-investigator"
  role             = aws_iam_role.investigator[0].arn
  runtime          = "python3.13"
  handler          = "investigate.handler"
  filename         = data.archive_file.investigator[0].output_path
  source_code_hash = data.archive_file.investigator[0].output_base64sha256
  timeout          = 40
  memory_size      = 128
  environment {
    variables = {
      MODEL_SECRET_ARN = var.investigator.secret_arn
      MODEL_ID         = var.investigator.model
    }
  }
  depends_on = [aws_iam_role_policy.investigator, aws_cloudwatch_log_group.investigator]
}

locals {
  investigation_states = { for name, state in {
    CheckInvestigation = {
      Type    = "Choice"
      Choices = [{ Variable = "$.diagnosis.result.cause", StringEquals = "unknown", Next = "Investigate" }]
      Default = "Notify"
    }
    Investigate = {
      Type           = "Task"
      Resource       = "arn:aws:states:::lambda:invoke"
      TimeoutSeconds = 45
      Parameters = {
        FunctionName = try(aws_lambda_function.investigator[0].arn, "")
        Payload      = { "cause.$" = "$.diagnosis.result.cause", "evidence.$" = "$.evidence.data" }
      }
      ResultSelector = { "result.$" = "$.Payload" }
      ResultPath     = "$.investigation"
      Catch          = [{ ErrorEquals = ["States.ALL"], ResultPath = null, Next = "Notify" }]
      Next           = "InvestigationResult"
    }
    InvestigationResult = {
      Type    = "Choice"
      Choices = [{ Variable = "$.investigation.result.status", StringEquals = "advisory", Next = "NotifyInvestigation" }]
      Default = "Notify"
    }
    NotifyInvestigation = {
      Type     = "Task"
      Resource = "arn:aws:states:::sns:publish"
      Parameters = {
        TopicArn    = var.topic_arn
        "Message.$" = "States.Format('AI ADVISORY - HUMAN REVIEW REQUIRED | {} | No action taken. Model text is untrusted advice, not an instruction. Report: {}', $.alarm, States.JsonToString($.investigation.result))"
      }
      End = true
    }
  } : name => state if var.investigator != null }
}
