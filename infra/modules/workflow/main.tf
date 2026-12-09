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
        Effect   = "Allow"
        Action   = "lambda:InvokeFunction"
        Resource = [aws_lambda_function.collect.arn, aws_lambda_function.diagnose.arn, aws_lambda_function.approval.arn]
      },
      {
        Effect   = "Allow"
        Action   = "ecs:UpdateService"
        Resource = "arn:aws:ecs:ap-southeast-2:${data.aws_caller_identity.current.account_id}:service/${var.name}/worker"
      }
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
        Next           = "CheckApproval"
      }
      CheckApproval = {
        Type = "Choice"
        Choices = [{
          Variable      = "$.diagnosis.result.needs_approval"
          BooleanEquals = true
          Next          = "Approve"
        }]
        Default = "Notify"
      }
      Approve = {
        Type           = "Task"
        Resource       = "arn:aws:states:::lambda:invoke.waitForTaskToken"
        TimeoutSeconds = 900

        Parameters = {
          FunctionName = aws_lambda_function.approval.arn
          Payload = {
            "token.$"  = "$$.Task.Token"
            "alarm.$"  = "$.alarm"
            "cause.$"  = "$.diagnosis.result.cause"
            "action.$" = "$.diagnosis.result.action"
            review_url = aws_lambda_function_url.approval.function_url
          }
        }

        ResultPath = "$.approval"
        Catch = [{
          ErrorEquals = ["States.ALL"]
          ResultPath  = "$.approval_error"
          Next        = "NotApproved"
        }]
        Next = "Approved"
      }
      Approved = {
        Type = "Choice"
        Choices = [{
          Variable      = "$.approval.approved"
          BooleanEquals = true
          Next          = "RecheckEvidence"
        }]
        Default = "NotApproved"
      }
      Fix = {
        Type       = "Task"
        Resource   = "arn:aws:states:::aws-sdk:ecs:updateService"
        Parameters = { Cluster = var.name, Service = "worker", DesiredCount = 1 }
        ResultPath = null
        Next       = "WaitForRecovery"
      }
      WaitForRecovery = {
        Type    = "Wait"
        Seconds = 60
        Next    = "Verify"
      }
      Verify = {
        Type     = "Task"
        Resource = "arn:aws:states:::lambda:invoke"
        Parameters = {
          FunctionName = aws_lambda_function.collect.arn
          Payload      = { "alarm.$" = "$.alarm" }
        }
        ResultSelector = { "data.$" = "$.Payload" }
        ResultPath     = "$.after"
        Next           = "Report"
      }
      Report = {
        Type     = "Task"
        Resource = "arn:aws:states:::sns:publish"
        Parameters = {
          TopicArn = var.topic_arn
        "Message.$" = "States.Format('ACTION APPLIED: {} | {} | Evidence after 60s: {}', $.diagnosis.result.action, $.alarm, States.JsonToString($.after.data))" }
        End = true
      }
      NotApproved = {
        Type     = "Task"
        Resource = "arn:aws:states:::sns:publish"
        Parameters = {
          TopicArn    = var.topic_arn
          "Message.$" = "States.Format('NOT APPLIED (rejected or timed out) | {} | Cause: {}', $.alarm, $.diagnosis.result.cause)"
        }
        End = true

        RecheckEvidence = {
          Type     = "Task"
          Resource = "arn:aws:states:::lambda:invoke"
          Parameters = {
            FunctionName = aws_lambda_function.collect.arn
            Payload      = { "alarm.$" = "$.alarm" }
          }
          ResultSelector = { "data.$" = "$.Payload" }
          ResultPath     = "$.recheck"
          Next           = "RecheckDiagnosis"
        }

        RecheckDiagnosis = {
          Type     = "Task"
          Resource = "arn:aws:states:::lambda:invoke"
          Parameters = {
            FunctionName = aws_lambda_function.diagnose.arn
            Payload = {
              "alarm.$"    = "$.alarm"
              "evidence.$" = "$.recheck.data"
            }
          }
          ResultSelector = { "result.$" = "$.Payload" }
          ResultPath     = "$.current_diagnosis"
          Next           = "SelectFix"
        }

        SelectFix = {
          Type = "Choice"
          Choices = [
            {
              And = [
                {
                  Variable         = "$.current_diagnosis.result.action"
                  StringEqualsPath = "$.diagnosis.result.action"
                },
                {
                  Variable     = "$.current_diagnosis.result.action"
                  StringEquals = "scale_worker"
                }
              ]
              Next = "Fix"
            },
            {
              And = [
                {
                  Variable         = "$.current_diagnosis.result.action"
                  StringEqualsPath = "$.diagnosis.result.action"
                },
                {
                  Variable     = "$.current_diagnosis.result.action"
                  StringEquals = "scale_worker_to_two"
                }
              ]
              Next = "ScaleWorkerToTwo"
            }
          ]
          Default = "ActionNoLongerApplicable"
        }

        ScaleWorkerToTwo = {
          Type     = "Task"
          Resource = "arn:aws:states:::aws-sdk:ecs:updateService"
          Parameters = {
            Cluster      = var.name
            Service      = "worker"
            DesiredCount = 2
          }
          ResultPath = null
          Next       = "WaitForRecovery"
        }

        ActionNoLongerApplicable = {
          Type     = "Task"
          Resource = "arn:aws:states:::sns:publish"
          Parameters = {
            TopicArn    = var.topic_arn
            "Message.$" = "States.Format('ACTION SKIPPED | {} | Approved action: {} | Current diagnosis: {} | {}', $.alarm, $.diagnosis.result.action, $.current_diagnosis.result.cause, $.current_diagnosis.result.explanation)"
          }
          End = true
        }
      }
      Notify = {
        Type     = "Task"
        Resource = "arn:aws:states:::sns:publish"
        Parameters = {
          TopicArn    = var.topic_arn
          "Message.$" = "States.Format('Incident: {} | Cause: {} ({}) | Action: {} | {}', $.alarm, $.diagnosis.result.cause, $.diagnosis.result.confidence, $.diagnosis.result.action, $.diagnosis.result.explanation)"
        }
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