variables {
  hours          = 720
  retention_days = 7
}
run "negative_time" {
  command = plan
  variables { hours = -1 }
  expect_failures = [var.hours]
}
run "unbounded_logs" {
  command = plan
  variables { retention_days = 0 }
  expect_failures = [var.retention_days]
}
run "stopped" {
  command = plan
  variables { hours = 0 }
  assert {
    condition     = output.design.simulated_usd.compute == 0 && output.design.simulated_total_usd == 1.65
    error_message = "Stored images and secrets can outlive compute."
  }
}
