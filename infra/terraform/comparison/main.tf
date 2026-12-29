terraform {
  required_version = "= 1.10.5"
}

variable "interval_seconds" {
  type    = number
  default = 60
}

module "workload" {
  source           = "../modules/workload"
  profile          = "comparison"
  interval_seconds = var.interval_seconds
}

output "workload" {
  value = module.workload.contract
}

module "scenario" {
  source         = "../modules/scenario"
  hours          = 720
  retention_days = 7
}

output "hypothetical" {
  value = module.scenario.design
}
