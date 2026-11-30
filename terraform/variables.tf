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
variable "domain_name" { type = string }
variable "hosted_zone_id" { type = string }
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
  default = "db.t4g.medium"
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
