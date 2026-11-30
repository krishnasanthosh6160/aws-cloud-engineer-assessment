mock_provider "aws" {
  mock_data "aws_availability_zones" {
    defaults = { names = ["ap-south-1a", "ap-south-1b", "ap-south-1c"] }
  }
  mock_data "aws_caller_identity" {
    defaults = { account_id = "123456789012" }
  }
  mock_data "aws_region" {
    defaults = { region = "ap-south-1" }
  }
}

variables {
  domain_name    = "orders.example.com"
  hosted_zone_id = "ZTEST"
}

run "production_private_and_ha" {
  command = plan
  variables {
    environment    = "prod"
    enable_service = true
  }
  assert {
    condition     = aws_db_instance.db.multi_az && !aws_db_instance.db.publicly_accessible && aws_db_instance.db.storage_encrypted
    error_message = "Production RDS must be Multi-AZ, private and encrypted."
  }
  assert {
    condition     = aws_db_instance.db.deletion_protection && aws_lb.api.enable_deletion_protection
    error_message = "Production database and ALB must resist accidental deletion."
  }
  assert {
    condition     = aws_ecs_service.app.desired_count == 2 && aws_appautoscaling_target.app[0].min_capacity == 2
    error_message = "Production needs at least two API tasks."
  }
  assert {
    condition     = aws_ecs_service.app.network_configuration[0].assign_public_ip == false
    error_message = "Application tasks must not have public IPs."
  }
  assert {
    condition     = aws_lb_target_group.api.target_type == "ip" && aws_lb_target_group.api.health_check[0].path == "/health"
    error_message = "Fargate target type and health path must match the API."
  }
}

run "bootstrap_does_not_start_uninitialized_tasks" {
  command = plan
  variables {
    environment    = "dev"
    enable_service = false
  }
  assert {
    condition     = aws_ecs_service.app.desired_count == 0 && length(aws_appautoscaling_target.app) == 0
    error_message = "Bootstrap must wait for image, secrets and migrations."
  }
  assert {
    condition     = !aws_db_instance.db.multi_az && !aws_db_instance.db.publicly_accessible
    error_message = "Development cost reduction must not make RDS public."
  }
}
