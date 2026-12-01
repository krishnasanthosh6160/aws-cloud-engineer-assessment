variable "region" {
  type    = string
  default = "ap-south-1"
}
variable "environment" {
  type = string
  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "Use dev, staging or prod."
  }
}
variable "vpc_cidr" {
  type    = string
  default = "10.42.0.0/16"
}
variable "domain_name" {
  type     = string
  default  = null
  nullable = true
}

variable "hosted_zone_id" {
  type     = string
  default  = null
  nullable = true
}
variable "enable_service" {
  description = "Keep false during bootstrap; enable after image, secret and schema setup."
  type        = bool
  default     = false
}
variable "max_tasks" {
  type    = number
  default = 10
  validation {
    condition     = var.max_tasks >= 2 && var.max_tasks <= 20
    error_message = "Use 2–20 tasks; review database connection budget before raising this guardrail."
  }
}
variable "db_instance_class" {
  type    = string
  default = "db.t4g.micro"
}
variable "alert_email" {
  type    = string
  default = null
}
variable "github_oidc_provider_arn" {
  description = "Existing account GitHub OIDC provider ARN; null disables deployment role."
  type        = string
  default     = null
}
variable "github_oidc_subject" {
  description = "Exact verified sub claim for this repository's protected GitHub environment."
  type        = string
  default     = null
}
variable "enable_https" {
  description = "Enable HTTPS and custom domain."
  type        = bool
  default     = true

  validation {
    condition = !var.enable_https || (
      var.domain_name != null &&
      var.hosted_zone_id != null
    )
    error_message = "HTTPS requires both domain_name and hosted_zone_id."
  }
}
variable "ecs_use_public_subnets" {
  description = "Use public subnets and public IPs for ECS tasks; staging cost-saving option."
  type        = bool
  default     = false

  validation {
    condition     = !var.ecs_use_public_subnets || var.environment != "prod"
    error_message = "Public ECS subnets are not permitted in production."
  }
}