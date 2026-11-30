resource "aws_sns_topic" "alerts" { name = "${local.name}-alerts" }
resource "aws_sns_topic_subscription" "email" {
  count     = var.alert_email == null ? 0 : 1
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email
}
locals {
  alarms = {
    alb_5xx        = { namespace = "AWS/ApplicationELB", metric = "HTTPCode_ELB_5XX_Count", statistic = "Sum", threshold = 5, operator = "GreaterThanThreshold", dimensions = { LoadBalancer = aws_lb.api.arn_suffix } }
    target_5xx     = { namespace = "AWS/ApplicationELB", metric = "HTTPCode_Target_5XX_Count", statistic = "Sum", threshold = 5, operator = "GreaterThanThreshold", dimensions = { LoadBalancer = aws_lb.api.arn_suffix } }
    unhealthy      = { namespace = "AWS/ApplicationELB", metric = "UnHealthyHostCount", statistic = "Maximum", threshold = 0, operator = "GreaterThanThreshold", dimensions = { LoadBalancer = aws_lb.api.arn_suffix, TargetGroup = aws_lb_target_group.api.arn_suffix } }
    db_connections = { namespace = "AWS/RDS", metric = "DatabaseConnections", statistic = "Maximum", threshold = 80, operator = "GreaterThanThreshold", dimensions = { DBInstanceIdentifier = aws_db_instance.db.identifier } }
    db_cpu         = { namespace = "AWS/RDS", metric = "CPUUtilization", statistic = "Average", threshold = 80, operator = "GreaterThanThreshold", dimensions = { DBInstanceIdentifier = aws_db_instance.db.identifier } }
    db_storage     = { namespace = "AWS/RDS", metric = "FreeStorageSpace", statistic = "Minimum", threshold = 5368709120, operator = "LessThanThreshold", dimensions = { DBInstanceIdentifier = aws_db_instance.db.identifier } }
    ecs_memory     = { namespace = "AWS/ECS", metric = "MemoryUtilization", statistic = "Average", threshold = 80, operator = "GreaterThanThreshold", dimensions = { ClusterName = aws_ecs_cluster.app.name, ServiceName = aws_ecs_service.app.name } }
  }
}
resource "aws_cloudwatch_metric_alarm" "baseline" {
  for_each            = local.alarms
  alarm_name          = "${local.name}-${each.key}"
  namespace           = each.value.namespace
  metric_name         = each.value.metric
  statistic           = each.value.statistic
  threshold           = each.value.threshold
  comparison_operator = each.value.operator
  dimensions          = each.value.dimensions
  period              = 60
  evaluation_periods  = 3
  datapoints_to_alarm = 2
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]
}
resource "aws_cloudwatch_metric_alarm" "latency" {
  alarm_name          = "${local.name}-p95-latency"
  namespace           = "AWS/ApplicationELB"
  metric_name         = "TargetResponseTime"
  extended_statistic  = "p95"
  threshold           = 0.5
  comparison_operator = "GreaterThanThreshold"
  dimensions          = { LoadBalancer = aws_lb.api.arn_suffix }
  period              = 60
  evaluation_periods  = 3
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
}
