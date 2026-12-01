resource "aws_security_group" "app" {
  name   = "${local.name}-app"
  vpc_id = module.network.vpc_id
}
resource "aws_vpc_security_group_ingress_rule" "app" {
  security_group_id            = aws_security_group.app.id
  referenced_security_group_id = aws_security_group.alb.id
  from_port                    = 8000
  to_port                      = 8000
  ip_protocol                  = "tcp"
}
resource "aws_vpc_security_group_egress_rule" "app_db" {
  security_group_id            = aws_security_group.app.id
  referenced_security_group_id = aws_security_group.db.id
  from_port                    = 5432
  to_port                      = 5432
  ip_protocol                  = "tcp"
}
resource "aws_vpc_security_group_egress_rule" "app_https" {
  security_group_id = aws_security_group.app.id
  cidr_ipv4         = "0.0.0.0/0"
  from_port         = 443
  to_port           = 443
  ip_protocol       = "tcp"
}
locals {
  ecs_trust = jsonencode({ Version = "2012-10-17", Statement = [{ Effect = "Allow",
    Principal = { Service = "ecs-tasks.amazonaws.com" }, Action = "sts:AssumeRole",
  Condition = { StringEquals = { "aws:SourceAccount" = data.aws_caller_identity.current.account_id } } }] })
  environment = [
    { name = "DB_HOST", value = aws_db_instance.db.address },
    { name = "DB_NAME", value = "orders" },
    { name = "DB_POOL_SIZE", value = "5" }
  ]
  secrets = [
    { name = "DB_USER", valueFrom = "${aws_secretsmanager_secret.app.arn}:username::" },
    { name = "DB_PASSWORD", valueFrom = "${aws_secretsmanager_secret.app.arn}:password::" },
    { name = "API_KEY", valueFrom = "${aws_secretsmanager_secret.app.arn}:api_key::" }
  ]
  logs = { logDriver = "awslogs", options = {
    awslogs-group = aws_cloudwatch_log_group.app.name, awslogs-region = var.region, awslogs-stream-prefix = "ecs"
  } }
}
resource "aws_iam_role" "execution" {
  for_each           = toset(["app", "migration"])
  name               = "${local.name}-${each.key}-execution"
  assume_role_policy = local.ecs_trust
}
resource "aws_iam_role_policy" "execution" {
  for_each = aws_iam_role.execution
  role     = each.value.id
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Action = ["ecr:GetAuthorizationToken"], Resource = "*" },
    { Effect = "Allow", Action = ["ecr:BatchCheckLayerAvailability", "ecr:GetDownloadUrlForLayer", "ecr:BatchGetImage"], Resource = aws_ecr_repository.app.arn },
    { Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = "${aws_cloudwatch_log_group.app.arn}:*" },
    { Effect = "Allow", Action = ["secretsmanager:GetSecretValue"], Resource = concat([aws_secretsmanager_secret.app.arn], each.key == "migration" ? [aws_db_instance.db.master_user_secret[0].secret_arn] : []) }
  ] })
}
resource "aws_iam_role" "task" {
  name               = "${local.name}-task"
  assume_role_policy = local.ecs_trust
  # Application needs no AWS API permissions; credentials are injected by execution role.
}
resource "aws_cloudwatch_log_group" "app" {
  name              = "/ecs/${local.name}"
  retention_in_days = var.environment == "prod" ? 30 : 7
}
resource "aws_ecs_cluster" "app" {
  name = local.name
  setting {
    name  = "containerInsights"
    value = "enabled"
  }
}
resource "aws_ecs_task_definition" "app" {
  family                   = local.name
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = "512"
  memory                   = "1024"
  execution_role_arn       = aws_iam_role.execution["app"].arn
  task_role_arn            = aws_iam_role.task.arn
  container_definitions = jsonencode([{
    name            = "api", image = "${aws_ecr_repository.app.repository_url}:bootstrap", essential = true,
    user            = "10001", readonlyRootFilesystem = true,
    portMappings    = [{ containerPort = 8000, protocol = "tcp" }],
    environment     = local.environment, secrets = local.secrets, logConfiguration = local.logs,
    stopTimeout     = 60,
    healthCheck     = { command = ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=3)"], interval = 30, timeout = 5, retries = 3, startPeriod = 30 },
    linuxParameters = { capabilities = { drop = ["ALL"] } }
  }])
}
resource "aws_ecs_task_definition" "migration" {
  family                   = "${local.name}-migration"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = "256"
  memory                   = "512"
  execution_role_arn       = aws_iam_role.execution["migration"].arn
  task_role_arn            = aws_iam_role.task.arn
  container_definitions = jsonencode([{
    name        = "migration", image = "${aws_ecr_repository.app.repository_url}:bootstrap", essential = true,
    command     = ["python", "-m", "app.bootstrap_db"], user = "10001", readonlyRootFilesystem = true,
    environment = local.environment,
    secrets = concat(local.secrets, [
      { name = "ADMIN_USER", valueFrom = "${aws_db_instance.db.master_user_secret[0].secret_arn}:username::" },
      { name = "ADMIN_PASSWORD", valueFrom = "${aws_db_instance.db.master_user_secret[0].secret_arn}:password::" }
    ]), logConfiguration = local.logs
  }])
}
resource "aws_ecs_service" "app" {
  name                               = local.name
  cluster                            = aws_ecs_cluster.app.id
  task_definition                    = aws_ecs_task_definition.app.arn
  desired_count                      = var.enable_service ? 2 : 0
  launch_type                        = "FARGATE"
  platform_version                   = "1.4.0"
  health_check_grace_period_seconds  = 60
  deployment_minimum_healthy_percent = 100
  deployment_maximum_percent         = 200
  availability_zone_rebalancing      = "ENABLED"
  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }
  network_configuration {
    subnets          = var.ecs_use_public_subnets ? module.network.public_subnets : module.network.app_subnets
    security_groups  = [aws_security_group.app.id]
    assign_public_ip = var.ecs_use_public_subnets
  }
  load_balancer {
    target_group_arn = aws_lb_target_group.api.arn
    container_name   = "api"
    container_port   = 8000
  }
  lifecycle { ignore_changes = [desired_count, task_definition] }
  depends_on = [
    aws_lb_listener.http,
    aws_lb_listener.http_forward,
    aws_lb_listener.https,
    aws_iam_role_policy.execution
  ]
}
resource "aws_appautoscaling_target" "app" {
  count              = var.enable_service ? 1 : 0
  min_capacity       = 2
  max_capacity       = var.max_tasks
  resource_id        = "service/${aws_ecs_cluster.app.name}/${aws_ecs_service.app.name}"
  scalable_dimension = "ecs:service:DesiredCount"
  service_namespace  = "ecs"
}
resource "aws_appautoscaling_policy" "cpu" {
  count              = var.enable_service ? 1 : 0
  name               = "${local.name}-cpu"
  policy_type        = "TargetTrackingScaling"
  resource_id        = aws_appautoscaling_target.app[0].resource_id
  scalable_dimension = aws_appautoscaling_target.app[0].scalable_dimension
  service_namespace  = "ecs"
  target_tracking_scaling_policy_configuration {
    target_value       = 60
    scale_in_cooldown  = 300
    scale_out_cooldown = 60
    predefined_metric_specification { predefined_metric_type = "ECSServiceAverageCPUUtilization" }
  }
}
