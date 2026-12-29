variables {
  profile          = "lab"
  interval_seconds = 60
}
run "reject_hosted" {
  command = plan
  variables { profile = "production" }
  expect_failures = [var.profile]
}
run "reject_fast" {
  command = plan
  variables { interval_seconds = 29 }
  expect_failures = [var.interval_seconds]
}
run "reject_fraction" {
  command = plan
  variables { interval_seconds = 30.5 }
  expect_failures = [var.interval_seconds]
}
run "reject_slow" {
  command = plan
  variables { interval_seconds = 3601 }
  expect_failures = [var.interval_seconds]
}
