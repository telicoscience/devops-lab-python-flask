run "reference" {
  command = plan
  assert {
    condition     = output.workload.checks_per_day == 2880 && output.workload.hosted_collectors == 0 && output.workload.aws_budget_usd == 0 && output.workload.scheduler == "manual-fixture"
    error_message = "The reference workload must stay local."
  }
}
run "slower" {
  command = plan
  variables { interval_seconds = 300 }
  assert {
    condition     = output.workload.checks_per_day == 576
    error_message = "Two checks per five-minute window."
  }
}
