import json
import re
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest
import yaml
from mongoengine.connection import get_db
from pymongo.errors import ServerSelectionTimeoutError

from application import create_app, metrics, monitors, worker
from conftest import MockConfig


class MetricsConfig(MockConfig):
    METRICS_TOKEN = "metrics-secret-token"
    MONITOR_READ_TOKEN = "read-only-token"


def test_metrics_private_access_and_token_isolation(client):
    # Disabled by default when METRICS_TOKEN is absent.
    assert client.get("/metrics").status_code == 404

    for reused in (MockConfig.LAB_API_TOKEN, MockConfig.LAB_SECONDARY_TOKEN):

        class BadReuse(MockConfig):
            METRICS_TOKEN = reused

        with pytest.raises(ValueError, match="dedicated metrics token"):
            create_app(BadReuse)

    app = create_app(MetricsConfig)
    c = app.test_client()
    assert c.get("/metrics").status_code == 401
    assert (
        c.get(
            "/metrics", headers={"Authorization": "Bearer wrong"}
        ).status_code
        == 401
    )
    assert (
        c.get(
            "/metrics",
            headers={"Authorization": f"Bearer {MockConfig.LAB_API_TOKEN}"},
        ).status_code
        == 401
    )
    assert (
        c.get(
            "/metrics",
            headers={"Authorization": "Bearer read-only-token"},
        ).status_code
        == 401
    )
    assert c.post("/metrics").status_code == 405

    auth = {"Authorization": "Bearer metrics-secret-token"}
    res = c.get("/metrics", headers=auth)
    assert res.status_code == 200
    assert res.headers["Cache-Control"] == "no-store"
    assert res.content_type.startswith("text/plain")


def test_bounded_labels_and_redaction():
    app = create_app(MetricsConfig)
    c = app.test_client()
    sentinel = "sensitive-token-999"
    c.get(f"/unknown/{sentinel}?secret={sentinel}")
    c.get("/health/live")

    res = c.get(
        "/metrics", headers={"Authorization": "Bearer metrics-secret-token"}
    )
    text = res.get_data(as_text=True)
    assert sentinel not in text
    assert 'route="unmatched",status_class="4xx"' in text
    assert 'method="GET",route="/health/live",status_class="2xx"' in text
    assert "pulseops_database_ready 1" in text


def test_worker_stop_vs_api_and_target_panels(monkeypatch):
    app = create_app(MetricsConfig)
    c = app.test_client()
    db = get_db()
    monitors.migrate(db)

    base = datetime(2026, 1, 1, 12, 0, 0)
    db.monitors.insert_one(
        dict(
            id="mon1",
            name="Checkout",
            target="web",
            state="active",
            version=1,
            created=base,
            updated=base,
            next_run=base,
            interval=60,
            timeout=5,
            epoch=0,
            public=True,
        )
    )
    entries = {"web": ("fixture.example", "8.8.8.8", "/health/live")}

    # Both workers tick at t=0.
    worker.tick(
        db,
        entries,
        run=lambda *_: ("ok", 200, 120.0),
        now=lambda: base,
        worker_id="worker-1",
    )
    worker.tick(
        db,
        entries,
        run=lambda *_: ("ok", 200, 110.0),
        now=lambda: base + timedelta(seconds=1),
        worker_id="worker-2",
    )

    # Trigger 3 failures on worker-1 so an incident + queued notification exist
    # and a failing sender increments delivery failure metrics.
    def failing_sender(_body):
        return "retry", "http_500"

    for i in range(1, 4):
        stamp = base + timedelta(minutes=i)
        worker.tick(
            db,
            entries,
            run=lambda *_: ("timeout", None, 5000.0),
            now=lambda s=stamp: s,
            notify=failing_sender,
            dispatch_enabled=True,
            worker_id="worker-1",
        )

    # Now worker-2 has been stopped for > 125s while worker-1 is fresh.
    observe_at = base + timedelta(minutes=3, seconds=5)
    monkeypatch.setattr(metrics, "_clock", lambda: observe_at)

    c.get("/health/live")
    res = c.get(
        "/metrics", headers={"Authorization": "Bearer metrics-secret-token"}
    )
    text = res.get_data(as_text=True)

    assert "pulseops_database_ready 1" in text
    assert "pulseops_worker_registered_total 2" in text
    assert "pulseops_worker_stale_total 1" in text
    assert "pulseops_worker_heartbeat_age_seconds 5.0" in text
    assert "pulseops_worker_max_heartbeat_age_seconds 184.0" in text
    assert 'pulseops_probes_total{reason="ok"} 1' in text
    assert 'pulseops_probes_total{reason="timeout"} 3' in text
    assert "pulseops_probe_duration_seconds_count 4" in text
    assert "pulseops_incidents_open 1" in text
    assert "pulseops_notifications_queued 1" in text
    assert (
        'pulseops_notification_delivery_failures_total{outcome="retry"} 1'
        in text
    )
    assert "mon1" not in text and "worker-1" not in text


def test_metrics_survives_database_outage(monkeypatch):
    import application

    app = create_app(MetricsConfig)
    c = app.test_client()

    def down():
        raise ServerSelectionTimeoutError("db-secret-host.internal")

    monkeypatch.setattr(application, "get_connection", down)
    assert c.get("/health/ready").status_code == 503
    res = c.get(
        "/metrics", headers={"Authorization": "Bearer metrics-secret-token"}
    )
    assert res.status_code == 200
    text = res.get_data(as_text=True)
    assert "db-secret-host.internal" not in text
    assert "pulseops_database_ready 0" in text
    assert 'method="GET",route="/health/ready",status_class="5xx"' in text


def test_multiprocess_aggregation(tmp_path):
    script = (
        "import sys; "
        "from application.metrics import ProcessStore; "
        "s = ProcessStore(sys.argv[1]); "
        "s.observe('GET', '/health/live', 200, 0.02); "
        "s.observe('GET', '/health/live', 200, 0.04)"
    )
    root = Path(__file__).resolve().parents[1]
    for _ in range(2):
        subprocess.run(
            [sys.executable, "-c", script, str(tmp_path)],
            cwd=root,
            check=True,
            timeout=15,
        )
    merged, processes = metrics.ProcessStore(tmp_path).snapshot()
    # Two child subprocesses plus this reader process snapshot file.
    assert processes >= 2
    assert merged["requests"]["GET\x1f/health/live\x1f2xx"] == 4
    assert merged["count"] == 4


def test_observability_configs_match_emitted_metrics():
    root = Path(__file__).resolve().parents[1]
    prom = yaml.safe_load((root / "observability/prometheus.yml").read_text())
    alerts = yaml.safe_load((root / "observability/alerts.yml").read_text())
    ds_path = (
        root
        / "observability/grafana/provisioning/datasources/prometheus.yml"
    )
    ds = yaml.safe_load(ds_path.read_text())
    prov_path = (
        root
        / "observability/grafana/provisioning/dashboards/dashboards.yml"
    )
    dash_prov = yaml.safe_load(prov_path.read_text())
    dash = json.loads(
        (
            root / "observability/grafana/dashboards/pulseops-overview.json"
        ).read_text()
    )
    compose = yaml.safe_load((root / "docker-compose.yml").read_text())

    scrape = prom["scrape_configs"][0]
    assert scrape["metrics_path"] == "/metrics"
    assert "credentials_file" in scrape["authorization"]
    assert ds["datasources"][0]["uid"] == "pulseops-prometheus"
    assert dash_prov["providers"][0]["options"]["path"]

    # Optional observability profile & loopback-only ports.
    for svc in ("prometheus", "grafana"):
        assert compose["services"][svc]["profiles"] == ["observability"]
        assert all(
            p.startswith("127.0.0.1:")
            for p in compose["services"][svc]["ports"]
        )

    # Verify every pulseops_* metric referenced in alerts/dashboard is emitted.
    app = create_app(MetricsConfig)
    app.test_client().get("/health/live")
    db = get_db()
    metrics.record_heartbeat(db, "worker-a", datetime(2026, 1, 1))
    text = metrics.render_prometheus(
        app.extensions["metrics_store"], lambda: None
    )
    emitted = set(re.findall(r"^(pulseops_[a-z0-9_]+)", text, re.MULTILINE))
    referenced = set(
        re.findall(
            r"pulseops_[a-z0-9_]+",
            json.dumps(alerts) + json.dumps(dash),
        )
    )
    assert referenced <= emitted
