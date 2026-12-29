terraform {
  required_version = "= 1.10.5"
}

variable "hours" {
  type = number
  validation {
    condition     = var.hours >= 0 && var.hours <= 744 && floor(var.hours) == var.hours
    error_message = "Choose 0 through 744 whole hours."
  }
}

variable "retention_days" {
  type = number
  validation {
    condition     = contains([1, 3, 7, 14, 30], var.retention_days)
    error_message = "Use a short supported retention period."
  }
}

locals {
  # Fictional USD unit rates exercise arithmetic only. No pricing API.
  tasks = {
    web    = { port = 5000, command = "gunicorn --bind 0.0.0.0:5000 wsgi:app", schedules = false, secrets = ["atlas-web", "record-token"] }
    worker = { port = null, command = "python -m application.worker", schedules = true, secrets = ["atlas-worker", "catalog"] }
  }
  prefix = "pulseops-comparison"
  roles = {
    publisher = {
      audience    = "sts.amazonaws.com"
      subject     = "repo:telicoscience/devops-lab-python-flask:environment:PortfolioModel"
      permissions = ["ecr:GetAuthorizationToken", "ecr:PutImage", "ecr:InitiateLayerUpload", "ecr:CompleteLayerUpload", "ecr:UploadLayerPart", "ecr:BatchCheckLayerAvailability"]
      repository  = local.prefix
    }
    execution = { for key, task in local.tasks : key => {
      image     = local.prefix
      log_group = "/ecs/${local.prefix}/${key}"
      read_refs = [for name in task.secrets : "/${local.prefix}/${name}"]
    } }
    runtime = { for key in keys(local.tasks) : key => { aws_permissions = [] } }
  }
  # Full-month fixed storage assumptions stay visible at zero running hours.
  log_gb = var.hours * 0.002
  costs = {
    compute           = length(local.tasks) * var.hours * 0.015
    alb_with_capacity = var.hours * (0.025 + 0.008)
    nat_hourly        = var.hours * 0.05
    nat_processing    = var.hours * 0.01 * 0.05
    public_ipv4       = 3 * var.hours * 0.005
    egress            = var.hours * 0.01 * 0.10
    log_ingest        = local.log_gb * 0.50
    log_storage       = local.log_gb * var.retention_days / 30 * 0.03
    registry          = 0.5 * 0.10
    secret_references = 4 * 0.40
  }
}

output "design" {
  value = {
    region   = "us-east-1"
    cluster  = local.prefix
    registry = { name = local.prefix, immutable = true, retain_digests = 2 }
    services = local.tasks
    identity = local.roles
    network = {
      public_subnets  = ["10.60.0.0/24", "10.60.1.0/24"]
      private_subnets = ["10.60.10.0/24", "10.60.11.0/24"]
      public_task_ips = false
      alb             = { tls_port = 443, cert_ref = "approved-acm-certificate", target = "web", target_port = local.tasks.web.port, health = "/health/ready" }
      nat_gateways    = 1
      egress_default  = "deny"
      exceptions      = ["trusted DNS", "approved HTTPS pins", "registry and logs", "secret retrieval", "existing Atlas TLS via fixed NAT address"]
    }
    log_retention_days  = var.retention_days
    simulated_usd       = local.costs
    simulated_total_usd = sum(values(local.costs))
  }
}
