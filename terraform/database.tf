resource "aws_security_group" "db" {
  name   = "${local.name}-db"
  vpc_id = module.network.vpc_id
}
resource "aws_vpc_security_group_ingress_rule" "db" {
  security_group_id            = aws_security_group.db.id
  referenced_security_group_id = aws_security_group.app.id
  from_port                    = 5432
  to_port                      = 5432
  ip_protocol                  = "tcp"
}
resource "aws_db_subnet_group" "db" {
  name       = local.name
  subnet_ids = module.network.db_subnets
}
resource "aws_db_parameter_group" "db" {
  name   = "${local.name}-pg16"
  family = "postgres16"
  parameter {
    name  = "rds.force_ssl"
    value = "1"
  }
  parameter {
    name  = "log_min_duration_statement"
    value = "1000"
  }
}
resource "aws_db_instance" "db" {
  identifier                      = local.name
  engine                          = "postgres"
  engine_version                  = "16"
  instance_class                  = var.db_instance_class
  allocated_storage               = 20
  max_allocated_storage           = 100
  storage_type                    = "gp3"
  storage_encrypted               = true
  db_name                         = "orders"
  username                        = "dbadmin"
  manage_master_user_password     = true
  multi_az                        = var.environment == "prod"
  publicly_accessible             = false
  db_subnet_group_name            = aws_db_subnet_group.db.name
  vpc_security_group_ids          = [aws_security_group.db.id]
  parameter_group_name            = aws_db_parameter_group.db.name
  backup_retention_period         = var.environment == "prod" ? 14 : 7
  backup_window                   = "18:00-19:00"
  maintenance_window              = "sun:20:00-sun:21:00"
  auto_minor_version_upgrade      = true
  deletion_protection             = var.environment == "prod"
  skip_final_snapshot             = false
  final_snapshot_identifier       = "${local.name}-final"
  enabled_cloudwatch_logs_exports = ["postgresql", "upgrade"]
  apply_immediately               = false
}
