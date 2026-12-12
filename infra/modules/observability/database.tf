# Error evidence is more reliable than guessing max_connections from DB size.
resource "aws_cloudwatch_log_metric_filter" "database_connections" {
  name           = "${var.name}-database-connections"
  log_group_name = "/ecs/${var.name}-worker"
  pattern        = "?\"too many connections\" ?\"remaining connection slots are reserved\" ?\"too many clients already\""
  metric_transformation {
    name          = "DatabaseConnectionErrors"
    namespace     = "SelfHealing/${var.name}"
    value         = "1"
    default_value = 0
  }
}

resource "aws_cloudwatch_metric_alarm" "database_connections" {
  alarm_name          = "${var.name}-database-connections"
  alarm_description   = "PostgreSQL refused worker connections; investigate pooling and sessions before scaling"
  namespace           = "SelfHealing/${var.name}"
  metric_name         = "DatabaseConnectionErrors"
  statistic           = "Sum"
  period              = 60
  evaluation_periods  = 1
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
}
