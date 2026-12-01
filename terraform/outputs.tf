output "repository_url" { value = aws_ecr_repository.app.repository_url }
output "cluster" { value = aws_ecs_cluster.app.name }
output "service" { value = aws_ecs_service.app.name }
output "app_task_family" { value = aws_ecs_task_definition.app.family }
output "migration_task_family" { value = aws_ecs_task_definition.migration.family }
output "app_subnets" { value = module.network.app_subnets }
output "app_security_group" { value = aws_security_group.app.id }
output "application_secret_arn" { value = aws_secretsmanager_secret.app.arn }
output "api_url" {
  value = var.enable_https ? "https://${var.domain_name}" : "http://${aws_lb.api.dns_name}"
}
output "github_role_arn" { value = try(aws_iam_role.github[0].arn, null) }
output "alerts_topic_arn" { value = aws_sns_topic.alerts.arn }
