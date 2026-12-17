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
        Resource = concat([aws_lambda_function.collect.arn, aws_lambda_function.diagnose.arn, aws_lambda_function.approval.arn], aws_lambda_function.investigator[*].arn)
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
    Comment        = "Incident workflow"
    StartAt        = "Collect"
    TimeoutSeconds = 2400
    States = merge({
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
        Default = var.investigator == null ? "Notify" : "CheckInvestigation"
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
        Next       = "InitializeRecovery"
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
        Next           = "CheckRecovery"
      }
      CheckRecovery = {
        Type     = "Task"
        Resource = "arn:aws:states:::lambda:invoke"
        Parameters = {
          FunctionName = aws_lambda_function.diagnose.arn
          Payload = {
            mode         = "verify"
            "evidence.$" = "$.after.data"
            "action.$"   = "$.diagnosis.result.action"
            "previous.$" = "$.recovery"
          }
        }
        ResultSelector = {
          "status.$"      = "$.Payload.status"
          "attempts.$"    = "$.Payload.attempts"
          "consecutive.$" = "$.Payload.consecutive"
        }
        ResultPath = "$.recovery"
        Next       = "RecoveryDecision"
      }
      RecoveryDecision = {
        Type = "Choice"
        Choices = [
          { Variable = "$.recovery.status", StringEquals = "recovered", Next = "Report" },
          { Variable = "$.recovery.status", StringEquals = "exhausted", Next = "RecoveryNotConfirmed" }
        ]
        Default = "WaitForRecovery"
      }
      InitializeRecovery = {
        Type       = "Pass"
        Result     = { attempts = 0, consecutive = 0 }
        ResultPath = "$.recovery"
        Next       = "WaitForRecovery"
      }
      RecoveryNotConfirmed = {
        Type     = "Task"
        Resource = "arn:aws:states:::sns:publish"
        Parameters = {
          TopicArn    = var.topic_arn
          "Message.$" = "States.Format('RECOVERY NOT CONFIRMED | {} | Action: {} | Manual review required. Evidence: {}', $.alarm, $.diagnosis.result.action, States.JsonToString($.after.data))"
        }
        End = true
      }
      Report = {
        Type     = "Task"
        Resource = "arn:aws:states:::sns:publish"
        Parameters = {
          TopicArn = var.topic_arn
        "Message.$" = "States.Format('RECOVERY CHECK PASSED | {} | Action: {} | Worker at approved count and queues empty for two consecutive checks. Evidence: {}', $.alarm, $.diagnosis.result.action, States.JsonToString($.after.data))" }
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
      }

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
        Next       = "InitializeRecovery"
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
      Notify = {
        Type     = "Task"
        Resource = "arn:aws:states:::sns:publish"
        Parameters = {
          TopicArn    = var.topic_arn
          "Message.$" = "States.Format('Incident: {} | Cause: {} ({}) | Action: {} | {}', $.alarm, $.diagnosis.result.cause, $.diagnosis.result.confidence, $.diagnosis.result.action, $.diagnosis.result.explanation)"
        }
        End = true
      }
    }, local.investigation_states)
  })
}

resource "aws_cloudwatch_event_rule" "alarm" {
  name = "${var.name}-alarm-fired"

  event_pattern = jsonencode({
    source        = ["aws.cloudwatch"]
    "detail-type" = ["CloudWatch Alarm State Change"]
    detail = {
      alarmName = [for suffix in ["queue-backlog", "queue-age", "dlq-messages", "api-5xx", "database-connections"] : "${var.name}-${suffix}"]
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
