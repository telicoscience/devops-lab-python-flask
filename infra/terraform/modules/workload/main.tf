terraform {
  required_version = "= 1.10.5"
}

variable "profile" {
  type = string
  validation {
    condition     = contains(["lab", "comparison"], var.profile)
    error_message = "Only synthetic profiles are supported."
  }
}

variable "interval_seconds" {
  type = number
  validation {
    condition     = var.interval_seconds >= 30 && var.interval_seconds <= 3600 && floor(var.interval_seconds) == var.interval_seconds
    error_message = "Use whole seconds between 30 and 3600."
  }
}

locals {
  paths = { flask = "/health/live", storage = "/health/ready" }
}

output "contract" {
  value = {
    namespace         = "pulseops-${var.profile}"
    paths             = local.paths
    scheduler         = var.profile == "lab" ? "manual-fixture" : "hypothetical-worker"
    interval_seconds  = var.interval_seconds
    checks_per_day    = length(local.paths) * ceil(86400 / var.interval_seconds)
    hosted_collectors = 0
    aws_budget_usd    = 0
  }
}
