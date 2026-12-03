resource "aws_iam_role" "sfn" {
  name = "${var.name}-sfn"

  # who may use this role: Step Functions
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "states.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "sfn" {
  name = "workflow-permissions"
  role = aws_iam_role.sfn.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = "sns:Publish"
        Resource = var.topic_arn
      },
      {
        Effect = "Allow"
        Action = "lambda:InvokeFunction"
      Resource = [aws_lambda_function.collect.arn, aws_lambda_function.diagnose.arn] }
    ]
  })
}

resource "aws_sfn_state_machine" "incident" {
  name     = "${var.name}-incident"
  role_arn = aws_iam_role.sfn.arn

  definition = jsonencode({
    Comment = "Incident workflow"
    StartAt = "Collect"
    States = {
      Collect = {
        Type = "Pass"
        Parameters = {
          "alarm.$"  = "$.detail.alarmName"
          "reason.$" = "$.detail.state.reason"
        }
        Next = "Gather"
      }
      Gather = {
        Type     = "Task"
        Resource = "arn:aws:states:::lambda:invoke"
        Parameters = {
          FunctionName = aws_lambda_function.collect.arn
          Payload      = { "alarm.$" = "$.alarm" }
        }
        ResultSelector = { "data.$" = "$.Payload" }
        ResultPath     = "$.evidence"
        Next           = "Diagnose"
      }
      Diagnose = {
        Type     = "Task"
        Resource = "arn:aws:states:::lambda:invoke"
        Parameters = {
          FunctionName = aws_lambda_function.diagnose.arn
          Payload = {
            "alarm.$"    = "$.alarm"
            "evidence.$" = "$.evidence.data"
          }
        }
        ResultSelector = { "result.$" = "$.Payload" }
        ResultPath     = "$.diagnosis"
        Next           = "Notify"
      }
      Notify = {
        Type     = "Task"
        Resource = "arn:aws:states:::sns:publish"
        Parameters = {
          TopicArn = var.topic_arn
        "Message.$" = "States.Format('Incident: {} | Cause: {} ({}) | Action: {} | {}', $.alarm, $.diagnosis.result.cause, $.diagnosis.result.confidence, $.diagnosis.result.action, $.diagnosis.result.explanation)" }
        End = true
      }
    }
  })
}

resource "aws_cloudwatch_event_rule" "alarm" {
  name = "${var.name}-alarm-fired"

  event_pattern = jsonencode({
    source        = ["aws.cloudwatch"]
    "detail-type" = ["CloudWatch Alarm State Change"]
    detail = {
      alarmName = [{ prefix = "${var.name}-" }]
      state     = { value = ["ALARM"] }
    }
  })
}

resource "aws_iam_role" "events" {
  name = "${var.name}-events"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "events.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "events" {
  name = "start-incident-workflow"
  role = aws_iam_role.events.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "states:StartExecution"
      Resource = aws_sfn_state_machine.incident.arn
    }]
  })
}

resource "aws_cloudwatch_event_target" "workflow" {
  rule     = aws_cloudwatch_event_rule.alarm.name
  arn      = aws_sfn_state_machine.incident.arn
  role_arn = aws_iam_role.events.arn
}