# Private metrics and local observability · Sprint 5

[Triage runbook](runbooks/triage.md) · [Prometheus config](../observability/prometheus.yml) · [Alert rules](../observability/alerts.yml) · [Dashboard](../observability/grafana/dashboards/pulseops-overview.json)

## Private `/metrics` contract

The Prometheus exposition endpoint at `GET /metrics` is **opt-in and private**. Leaving `PULSEOPS_METRICS_TOKEN` unset disables the route (`404`), keeping Vercel and public deployments free of internal metrics.

When `PULSEOPS_METRICS_TOKEN` is set (must be distinct from `LAB_API_TOKEN`, `LAB_SECONDARY_TOKEN` and `PULSEOPS_READ_TOKEN`), `/metrics` requires `Authorization: Bearer <token>`, returns `401` otherwise and sets `Cache-Control: no-store`.

All labels use strictly bounded allowlists (no monitor IDs, target URLs, request IDs, IPs or PIDs):

| Metric | Type | Labels | What it distinguishes |
| --- | --- | --- | --- |
| `pulseops_database_ready` | gauge | none | MongoDB reachability (`1` ready, `0` down); still served during DB outages |
| `pulseops_api_processes` | gauge | none | Number of Gunicorn/API processes contributing merged HTTP metrics |
| `pulseops_http_requests_total` | counter | `method`, `route`, `status_class` | API traffic and 5xx ratio by route template (`unmatched` for unknown paths) |
| `pulseops_http_request_duration_seconds` | histogram | `le` | API latency distribution across all worker processes |
| `pulseops_worker_registered_total` / `pulseops_worker_stale_total` | gauge | none | Registered collector workers vs workers with stale heartbeats (> 125 s) |
| `pulseops_worker_heartbeat_age_seconds` / `pulseops_worker_max_heartbeat_age_seconds` | gauge | none | Freshest vs oldest worker heartbeat age (spikes when 1 of N workers stops) |
| `pulseops_probes_total` | counter | `reason` | Outbound probe results (`ok`, `http`, `timeout`, `dns`, `tls`, `connection`, `redirect`, `oversize`) |
| `pulseops_probe_duration_seconds` | histogram | `le` | Outbound target latency distribution |
| `pulseops_monitors_total` / `pulseops_incidents_open` | gauge | `state` / none | Active/paused/archived monitors and open outages |
| `pulseops_notifications_queued` / `pulseops_notifications_total` | gauge | none / `status` | Outbox depth and delivery states (`pending`, `sent`, `uncertain`, `dead`) |
| `pulseops_notification_delivery_failures_total` | counter | `outcome` | Delivery failure counts (`retry`, `permanent`, `uncertain`) |

## Multi-process aggregation

Gunicorn runs two worker processes (`--workers 2 --threads 2`). Setting `PULSEOPS_METRICS_DIR=/tmp/pulseops-metrics` causes each API worker to write atomic per-PID snapshots that `/metrics` merges on every scrape, so counters and histograms stay monotonic across processes even while MongoDB is offline. Worker heartbeats, probe timings and notification failure counters are aggregated across all collector containers in MongoDB.

## Optional local Compose stack

Generate local credentials (creates private `.env`, `secrets/metrics.token` and `secrets/grafana.password`), then start the stack with the optional `observability` profile:

```bash
python scripts/local_env.py
docker compose --profile collect --profile observability up -d --build --wait --scale worker=2
```

Open local loopback dashboards only:

- Prometheus: `http://127.0.0.1:9090` (scrapes `api:5000/metrics` using `/etc/prometheus/metrics.token`)
- Grafana: `http://127.0.0.1:3000` (user `admin`, password from `secrets/grafana.password`; auto-provisions the **PulseOps · API, Worker & Target Diagnostics** dashboard)

### Diagnostic drill: stop one worker vs database outage

1. **Worker delay:** Stop one scaled worker (`docker compose --profile collect stop worker` or stop one container). `pulseops_worker_stale_total` rises and `pulseops_worker_max_heartbeat_age_seconds` climbs while `pulseops_database_ready` remains `1` and API 2xx panels remain healthy.
2. **Database outage:** Stop MongoDB (`docker compose stop mongodb`). `pulseops_database_ready` drops to `0` and `pulseops_http_requests_total{status_class="5xx"}` rises on `/health/ready` while `/metrics` stays `200`, distinguishing storage loss from target downtime.

## Hosted logging (Vercel and AWS)

Serverless hosts like Vercel do not run a persistent Prometheus scraper or collector process. Keep `PULSEOPS_METRICS_TOKEN` unset on Vercel and rely on the sanitized JSON request logs emitted to stdout ([application/telemetry.py](../application/telemetry.py)) via Vercel Log Drains or CloudWatch Logs Insights queries in [docs/runbooks/triage.md](runbooks/triage.md). On ECS Fargate, restrict `/metrics` to internal VPC security groups and a dedicated secret in Secrets Manager.

## Rollback

Disable the optional Compose profile (`docker compose --profile observability stop` or omit `--profile observability`) and unset `PULSEOPS_METRICS_TOKEN`. Structured JSON request logs remain active.
