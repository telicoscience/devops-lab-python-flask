terraform {
  required_version = "= 1.10.5"
}

variable "interval_seconds" {
  type    = number
  default = 60
}

module "workload" {
  source           = "../modules/workload"
  profile          = "lab"
  interval_seconds = var.interval_seconds
}

output "workload" {
  value = module.workload.contract
}
