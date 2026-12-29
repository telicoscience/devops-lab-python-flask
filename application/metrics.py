"""Private Prometheus metrics with bounded labels and multi-process support."""

import json
import os
from datetime import datetime, timezone
from hmac import compare_digest
from pathlib import Path
from threading import Lock
from time import monotonic

from flask import Blueprint, Response, current_app, g, jsonify, request
from mongoengine.connection import ConnectionFailure, get_db
from pymongo.errors import PyMongoError

CONTENT_TYPE = "text/plain; version=0.0.4; charset=utf-8"
HTTP_METHODS = {"GET", "POST", "PATCH", "DELETE", "HEAD", "OPTIONS"}
HTTP_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0)
PROBE_BUCKETS = (0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)
PROBE_REASONS = {
    "ok",
    "http",
    "timeout",
    "dns",
    "tls",
    "connection",
    "redirect",
    "oversize",
}
MONITOR_STATES = ("active", "paused", "archived")
NOTIFICATION_STATUSES = ("pending", "sent", "uncertain", "dead")
FAILURE_OUTCOMES = ("retry", "permanent", "uncertain")
DEFAULT_STALE_SECONDS = 125


def _clock():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _bucket_key(value):
    return str(value).replace(".", "_")


def _escape(value):
    return str(value).replace("\\", "\\\\").replace('"', '\\"').replace(
        "\n", "\\n"
    )


def _labels(pairs):
    if not pairs:
        return ""
    body = ",".join(f'{k}="{_escape(v)}"' for k, v in pairs)
    return "{" + body + "}"


class ProcessStore:
    """Thread-safe HTTP metrics store with optional shared-directory merge."""

    def __init__(self, metrics_dir=None):
        self._lock = Lock()
        self._dir = Path(metrics_dir) if metrics_dir else None
        self._requests = {}
        self._buckets = {str(b): 0 for b in HTTP_BUCKETS}
        self._buckets["+Inf"] = 0
        self._sum = 0.0
        self._count = 0
        if self._dir:
            self._dir.mkdir(parents=True, exist_ok=True)
            self._flush()

    def observe(self, method, route, status, duration_s):
        norm_method = method if method in HTTP_METHODS else "OTHER"
        norm_route = route or "unmatched"
        code = int(status)
        status_class = (
            f"{code // 100}xx" if 100 <= code <= 599 else "other"
        )
        key = f"{norm_method}\x1f{norm_route}\x1f{status_class}"
        dur = max(0.0, float(duration_s))
        with self._lock:
            self._requests[key] = self._requests.get(key, 0) + 1
            for bound in HTTP_BUCKETS:
                if dur <= bound:
                    self._buckets[str(bound)] += 1
            self._buckets["+Inf"] += 1
            self._sum += dur
            self._count += 1
            if self._dir:
                self._flush()

    def _payload(self):
        return {
            "requests": dict(self._requests),
            "buckets": dict(self._buckets),
            "sum": self._sum,
            "count": self._count,
        }

    def _flush(self):
        target = self._dir / f"api-{os.getpid()}.json"
        temp = self._dir / f"api-{os.getpid()}.tmp"
        temp.write_text(json.dumps(self._payload()), encoding="utf-8")
        os.replace(temp, target)

    def snapshot(self):
        if not self._dir:
            with self._lock:
                data = self._payload()
            return data, 1
        requests = {}
        buckets = {str(b): 0 for b in HTTP_BUCKETS}
        buckets["+Inf"] = 0
        total_sum = 0.0
        total_count = 0
        processes = 0
        for path in sorted(self._dir.glob("api-*.json")):
            try:
                part = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            processes += 1
            for key, value in part.get("requests", {}).items():
                requests[key] = requests.get(key, 0) + int(value)
            for bound, value in part.get("buckets", {}).items():
                if bound in buckets:
                    buckets[bound] += int(value)
            total_sum += float(part.get("sum", 0.0))
            total_count += int(part.get("count", 0))
        if processes == 0:
            with self._lock:
                return self._payload(), 1
        return (
            {
                "requests": requests,
                "buckets": buckets,
                "sum": total_sum,
                "count": total_count,
            },
            processes,
        )


def record_heartbeat(db, worker_id, stamp=None):
    at = stamp or _clock()
    db.worker_heartbeats.update_one(
        {"_id": str(worker_id)},
        {"$set": {"updated_at": at}, "$inc": {"ticks": 1}},
        upsert=True,
    )


def record_probe(db, reason, duration_ms):
    norm_reason = reason if reason in PROBE_REASONS else "other"
    dur = max(0.0, float(duration_ms) / 1000.0)
    inc = {
        f"reasons.{norm_reason}": 1,
        "duration_count": 1,
        "duration_sum": dur,
        "buckets.inf": 1,
    }
    for bound in PROBE_BUCKETS:
        if dur <= bound:
            inc[f"buckets.{_bucket_key(bound)}"] = 1
    db.metric_counters.update_one(
        {"_id": "probes"}, {"$inc": inc}, upsert=True
    )


def record_notification_failure(db, outcome):
    if outcome not in FAILURE_OUTCOMES:
        return
    db.metric_counters.update_one(
        {"_id": "notifications"},
        {"$inc": {f"failures.{outcome}": 1}},
        upsert=True,
    )


def _append_family(lines, name, kind, help_text, samples):
    lines.append(f"# HELP {name} {help_text}")
    lines.append(f"# TYPE {name} {kind}")
    for metric_name, label_pairs, value in samples:
        lines.append(f"{metric_name}{_labels(label_pairs)} {value}")


def render_prometheus(store, ping, db_fn=get_db, now=None,
                      stale_after_s=DEFAULT_STALE_SECONDS):
    lines = []
    http_data, processes = store.snapshot()

    _append_family(
        lines,
        "pulseops_api_processes",
        "gauge",
        "Number of API worker processes contributing metrics.",
        [("pulseops_api_processes", (), processes)],
    )

    req_samples = []
    for raw_key in sorted(http_data["requests"]):
        method, route, status_class = raw_key.split("\x1f", 2)
        req_samples.append(
            (
                "pulseops_http_requests_total",
                (
                    ("method", method),
                    ("route", route),
                    ("status_class", status_class),
                ),
                http_data["requests"][raw_key],
            )
        )
    _append_family(
        lines,
        "pulseops_http_requests_total",
        "counter",
        "Total HTTP requests served by bounded route and status class.",
        req_samples,
    )

    http_hist = [
        (
            "pulseops_http_request_duration_seconds_bucket",
            (("le", str(b)),),
            http_data["buckets"][str(b)],
        )
        for b in HTTP_BUCKETS
    ]
    http_hist.extend(
        [
            (
                "pulseops_http_request_duration_seconds_bucket",
                (("le", "+Inf"),),
                http_data["buckets"]["+Inf"],
            ),
            (
                "pulseops_http_request_duration_seconds_sum",
                (),
                round(http_data["sum"], 6),
            ),
            (
                "pulseops_http_request_duration_seconds_count",
                (),
                http_data["count"],
            ),
        ]
    )
    _append_family(
        lines,
        "pulseops_http_request_duration_seconds",
        "histogram",
        "HTTP request duration in seconds across API processes.",
        http_hist,
    )

    db_ready = 0
    db = None
    try:
        ping()
        db = db_fn()
        db_ready = 1
    except (ConnectionFailure, PyMongoError, ValueError):
        db_ready = 0

    _append_family(
        lines,
        "pulseops_database_ready",
        "gauge",
        "Database readiness (1 ready, 0 unavailable).",
        [("pulseops_database_ready", (), db_ready)],
    )

    if not db_ready:
        return "\n".join(lines) + "\n"

    stamp = (now or _clock)()
    monitor_samples = [
        (
            "pulseops_monitors_total",
            (("state", state),),
            db.monitors.count_documents({"state": state}),
        )
        for state in MONITOR_STATES
    ]
    _append_family(
        lines,
        "pulseops_monitors_total",
        "gauge",
        "Configured monitors by lifecycle state.",
        monitor_samples,
    )

    open_incidents = db.incidents.count_documents({"resolved": None})
    _append_family(
        lines,
        "pulseops_incidents_open",
        "gauge",
        "Currently open incidents across all monitors.",
        [("pulseops_incidents_open", (), open_incidents)],
    )

    beats = list(db.worker_heartbeats.find({}, {"updated_at": 1}))
    ages = [
        max(0.0, (stamp - row["updated_at"]).total_seconds())
        for row in beats
        if row.get("updated_at") is not None
    ]
    stale_count = sum(1 for age in ages if age > stale_after_s)
    _append_family(
        lines,
        "pulseops_worker_registered_total",
        "gauge",
        "Registered collector worker processes.",
        [("pulseops_worker_registered_total", (), len(ages))],
    )
    _append_family(
        lines,
        "pulseops_worker_stale_total",
        "gauge",
        "Collector workers whose heartbeat exceeds the freshness window.",
        [("pulseops_worker_stale_total", (), stale_count)],
    )
    if ages:
        _append_family(
            lines,
            "pulseops_worker_heartbeat_age_seconds",
            "gauge",
            "Age in seconds of the most recent collector heartbeat.",
            [
                (
                    "pulseops_worker_heartbeat_age_seconds",
                    (),
                    round(min(ages), 3),
                )
            ],
        )
        _append_family(
            lines,
            "pulseops_worker_max_heartbeat_age_seconds",
            "gauge",
            "Age in seconds of the oldest registered collector heartbeat.",
            [
                (
                    "pulseops_worker_max_heartbeat_age_seconds",
                    (),
                    round(max(ages), 3),
                )
            ],
        )

    probe_doc = db.metric_counters.find_one({"_id": "probes"}) or {}
    reasons = probe_doc.get("reasons", {})
    probe_samples = [
        (
            "pulseops_probes_total",
            (("reason", reason),),
            int(reasons.get(reason, 0)),
        )
        for reason in sorted(PROBE_REASONS)
    ]
    _append_family(
        lines,
        "pulseops_probes_total",
        "counter",
        "Total outbound probe results by bounded outcome reason.",
        probe_samples,
    )

    p_buckets = probe_doc.get("buckets", {})
    probe_hist = [
        (
            "pulseops_probe_duration_seconds_bucket",
            (("le", str(b)),),
            int(p_buckets.get(_bucket_key(b), 0)),
        )
        for b in PROBE_BUCKETS
    ]
    probe_hist.extend(
        [
            (
                "pulseops_probe_duration_seconds_bucket",
                (("le", "+Inf"),),
                int(p_buckets.get("inf", 0)),
            ),
            (
                "pulseops_probe_duration_seconds_sum",
                (),
                round(float(probe_doc.get("duration_sum", 0.0)), 6),
            ),
            (
                "pulseops_probe_duration_seconds_count",
                (),
                int(probe_doc.get("duration_count", 0)),
            ),
        ]
    )
    _append_family(
        lines,
        "pulseops_probe_duration_seconds",
        "histogram",
        "Outbound probe execution duration in seconds.",
        probe_hist,
    )

    notif_counts = {
        status: db.notifications.count_documents({"status": status})
        for status in NOTIFICATION_STATUSES
    }
    _append_family(
        lines,
        "pulseops_notifications_queued",
        "gauge",
        "Current pending notification outbox queue depth.",
        [("pulseops_notifications_queued", (), notif_counts["pending"])],
    )
    _append_family(
        lines,
        "pulseops_notifications_total",
        "gauge",
        "Notification outbox records by status.",
        [
            ("pulseops_notifications_total", (("status", s),), notif_counts[s])
            for s in NOTIFICATION_STATUSES
        ],
    )

    fail_doc = db.metric_counters.find_one({"_id": "notifications"}) or {}
    failures = fail_doc.get("failures", {})
    _append_family(
        lines,
        "pulseops_notification_delivery_failures_total",
        "counter",
        "Total notification delivery failures by bounded outcome.",
        [
            (
                "pulseops_notification_delivery_failures_total",
                (("outcome", outcome),),
                int(failures.get(outcome, 0)),
            )
            for outcome in FAILURE_OUTCOMES
        ],
    )

    return "\n".join(lines) + "\n"


def register(app, ping):
    token = app.config.get("METRICS_TOKEN")
    if token:
        if not token.isascii() or any(c.isspace() for c in token):
            raise ValueError("Invalid metrics credential format")
        reserved = {
            app.config.get("LAB_API_TOKEN"),
            app.config.get("LAB_SECONDARY_TOKEN"),
            app.config.get("MONITOR_READ_TOKEN"),
        }
        if token in reserved:
            raise ValueError("Use a dedicated metrics token")

    store = ProcessStore(app.config.get("METRICS_DIR"))
    app.extensions["metrics_store"] = store

    @app.before_request
    def _metrics_start():
        g.metrics_started = monotonic()

    @app.after_request
    def _metrics_observe(response):
        started = getattr(g, "metrics_started", None)
        elapsed = (monotonic() - started) if started is not None else 0.0
        route = request.url_rule.rule if request.url_rule else "unmatched"
        store.observe(request.method, route, response.status_code, elapsed)
        return response

    if not token:
        return

    bp = Blueprint("metrics", __name__)

    @bp.get("/metrics")
    def scrape():
        supplied = request.headers.get("Authorization", "")
        expected = current_app.config["METRICS_TOKEN"]
        if not compare_digest(
            supplied.encode(), f"Bearer {expected}".encode()
        ):
            resp = jsonify(error="Unauthorized")
            resp.headers["Cache-Control"] = "no-store"
            return resp, 401
        body = render_prometheus(store, ping)
        return Response(
            body,
            status=200,
            mimetype=CONTENT_TYPE,
            headers={"Cache-Control": "no-store"},
        )

    app.register_blueprint(bp)
