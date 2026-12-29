run "portfolio" {
  command = plan
  assert {
    condition     = output.workload.namespace == output.hypothetical.cluster && output.workload.aws_budget_usd == 0 && output.hypothetical.simulated_total_usd > 0
    error_message = "Keep budget and example costs separate."
  }
  assert {
    condition     = !output.hypothetical.services.web.schedules && output.hypothetical.services.worker.schedules && output.hypothetical.services.worker.port == null && output.hypothetical.network.alb.target_port == 5000
    error_message = "Only the web process receives traffic."
  }
  assert {
    condition     = !output.hypothetical.network.public_task_ips && output.hypothetical.network.egress_default == "deny" && output.hypothetical.network.alb.tls_port == 443
    error_message = "No public task IP or unrestricted egress."
  }
  assert {
    condition     = length(output.hypothetical.identity.runtime.worker.aws_permissions) == 0 && !contains(output.hypothetical.identity.execution.worker.read_refs, "/pulseops-comparison/record-token") && endswith(output.hypothetical.identity.publisher.subject, ":environment:PortfolioModel")
    error_message = "Do not share the records credential or cloud privileges."
  }
  assert {
    condition     = format("%.2f", output.hypothetical.simulated_total_usd) == "95.62"
    error_message = "Reconcile the fixture with the worked example."
  }
}
