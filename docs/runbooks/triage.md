# Request triage · Sprint 5

Reproduce with `python -m scripts.workload` after installing the development pins. A local x86_64 AMD EPYC 9V74 runner with Python 3.12.16 executed 200 sequential Flask test-client calls to readiness, concurrency one, using mongomock. Every twentieth call injected server selection failure. The run measured 2016.6 requests/s overall, 10/200 HTTP 5xx (5%) and 0.094 ms p95 handler time by nearest rank. This excludes network latency and real MongoDB I/O. Do not extrapolate to production.

## From symptom to cause

A local 503 carried X-Request-ID 2053220579fb4b42966a21850ff91764. The matching JSON event recorded GET /health/ready, 0.257 ms and ServerSelectionTimeoutError. This was the injected failure. A server selection timeout alone cannot identify a network root cause. Compare readiness with liveness and database health before intervening.

**Proposed CloudWatch Logs Insights queries** for the JSON stdout stream:

```text
fields @timestamp, request_id, execution_id, revision, route, status, latency_ms, cause
| filter request_id = "2053220579fb4b42966a21850ff91764"
| sort @timestamp asc
```

```text
filter event = "request"
| stats count(*) as requests, sum(if(status >= 500, 1, 0)) as failures, pct(latency_ms,95) as p95 by route, bin(1m)
```

Use route templates and status classes as labels. Keep request IDs in logs only. Divide failures by requests and counts by 60 for per-second rates. Do not log bodies, tokens, URLs or query strings. Disable raw access logs on upstream proxies.

## Operational decisions

Proposed objectives for a healthy five-minute lab window are under 1% HTTP 5xx and p95 below 500 ms for the web API. Fault injection intentionally violates the error budget. Private Prometheus metrics, alert rules and local Grafana dashboards are documented in [docs/observability.md](../observability.md) (enabled via the optional `observability` Compose profile). No external paging service is configured.

| Trigger | Diagnose and act | Verify and reverse |
| --- | --- | --- |
| Three consecutive failed pings | Compare live with ready. Check the database health status and scoped account. Restore the database or revert the last credential change. | Require ready 200 and a successful synthetic read. Undo a failed credential rotation with the previous secret version. |
| Heartbeat older than two intervals plus 5 s | Check collector process and last successful write. Pause duplicate schedulers and resume one healthy worker. Keep the target status stale. | Verify advancing timestamps. Restore the prior scheduler configuration if the gap persists. |
| DNS or configuration errors | From the affected runtime inspect resolver health and compare the approved hostname with the previous configuration. Restore the known-good DNS configuration. | Retry readiness and verify no connection details leaked. Revert resolver changes if other services regress. |
| Elevated 5xx | Group errors by revision and route. Correlate a request ID and check dependency health before rolling back a web regression. | Verify both probes and the previous success rate. Keep the previous digest until stable. |
| At least 100 queued notifications | Check receiver health, retry delays and delivery failures. Pause dispatch if necessary. | Resume gradually, watch the queue drain and revert retry changes if duplicates appear. |
