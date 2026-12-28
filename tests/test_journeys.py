"""End-to-end automated visitor, operator, worker and notification journeys."""

import re
from datetime import datetime, timedelta, timezone

from mongoengine.connection import get_db
from werkzeug.security import generate_password_hash

from application import create_app, notifications, worker
from conftest import MockConfig
from tests.test_notifications import FakeReceiver


class JourneyConfig(MockConfig):
    OPERATOR_HASH = generate_password_hash("journey-secret")
    MONITOR_READ_TOKEN = "journey-reader"
    TARGET_KEYS = {"web", "api"}


def _csrf(html):
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert match
    return match.group(1)


def _collection_counts(db):
    return {
        name: db[name].count_documents({})
        for name in (
            "monitors",
            "checks",
            "incidents",
            "progress",
            "notifications",
            "operator_sessions",
            "owned_lab_records",
        )
    }


def test_visitor_replay_causes_no_writes_probes_or_alerts(monkeypatch):
    app = create_app(JourneyConfig)
    visitor = app.test_client()
    db = get_db()
    before = _collection_counts(db)

    def forbid_probe(*args, **kwargs):
        raise AssertionError("Replay must never run live probes")

    def forbid_notify(*args, **kwargs):
        raise AssertionError("Replay must never dispatch alerts")

    monkeypatch.setattr(worker, "probe", forbid_probe)
    monkeypatch.setattr(notifications, "dispatch_pending", forbid_notify)

    assert visitor.get("/", headers={"Accept": "text/html"}).status_code == 200
    assert visitor.get("/status").status_code == 200
    assert visitor.get("/api/v1/public/status").status_code == 200
    assert visitor.get("/demo").status_code == 200
    assert visitor.get("/static/demo.js").status_code == 200
    assert _collection_counts(db) == before


def test_full_operator_collection_notification_and_status_journey():
    app = create_app(JourneyConfig)
    operator = app.test_client()
    visitor = app.test_client()
    db = get_db()

    # 1. Operator signs in and creates a public monitor via the console.
    login = operator.post(
        "/admin/login",
        data={"password": "journey-secret"},
        follow_redirects=True,
    )
    assert login.status_code == 200
    csrf = _csrf(login.get_data(as_text=True))

    created = operator.post(
        "/admin/monitors",
        data={
            "csrf_token": csrf,
            "name": "Payments",
            "target": "web",
            "interval": "60",
            "timeout": "5",
            "public": "on",
        },
        follow_redirects=True,
    )
    assert created.status_code == 200
    mon = db.monitors.find_one({"target": "web"})
    mid = mon["id"]

    # 2. Brief two-failure blip stays quiet (0 incidents, 0 notifications).
    base = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(
        minutes=20
    )
    db.monitors.update_one(
        {"id": mid},
        {"$set": {"created": base, "next_run": base, "schedule": [
            dict(start=base, interval=60)
        ]}},
    )
    entries = {"web": ("fixture.example", "8.8.8.8", "/health/live")}
    brief = iter([
        ("ok", 200, 40),
        ("http", 502, 50),
        ("http", 502, 50),
        ("ok", 200, 42),
    ])
    for i in range(4):
        stamp = base + timedelta(minutes=i)
        worker.tick(
            db,
            entries,
            run=lambda *_: next(brief),
            now=lambda s=stamp: s,
        )
    assert db.incidents.count_documents({"monitor_id": mid}) == 0
    assert db.notifications.count_documents({}) == 0

    # 3. Real outage + recovery while receiver initially fails (500),
    # confirming delivery failure does not block collection.
    outage_seq = iter(
        [
            ("ok", 200, 45),
            ("timeout", None, 5000),
            ("timeout", None, 5000),
            ("timeout", None, 5000),
            ("timeout", None, 5000),
            ("ok", 200, 60),
            ("ok", 200, 50),
        ]
    )
    with FakeReceiver() as receiver:
        receiver.mode = "500"
        sender = notifications.http_sender(receiver.url, timeout=1.0)
        for i in range(4, 11):
            stamp = base + timedelta(minutes=i)
            worker.tick(
                db,
                entries,
                run=lambda *_: next(outage_seq),
                now=lambda s=stamp: s,
                notify=sender,
                dispatch_enabled=True,
            )
        assert db.checks.count_documents({"monitor_id": mid}) == 11
        assert db.incidents.count_documents({"monitor_id": mid}) == 1
        assert receiver.received == []

        # Receiver recovers -> drains exact 1 opened + 1 resolved.
        receiver.mode = "ok"
        res = notifications.dispatch_pending(
            db, sender, now=lambda: base + timedelta(minutes=30)
        )
        assert res["sent"] == 2
        assert [m["event"] for m in receiver.received] == [
            "opened",
            "resolved",
        ]

    # 4. Visitor sees public projection with 1 resolved incident, no secrets.
    pub = visitor.get("/api/v1/public/status")
    assert pub.status_code == 200
    svc = pub.json["services"][0]
    assert svc["alias"] == "Payments"
    assert svc["health"] == "healthy"
    assert len(svc["incidents"]) == 1
    assert svc["incidents"][0]["resolved"] is not None
    assert b"journey-secret" not in pub.data

    # 5. Operator pauses, resumes, and archives via console; history retained.
    for ver, act in ((1, "pause"), (2, "resume"), (3, "archive")):
        r = operator.post(
            f"/admin/monitors/{mid}/action",
            data={"csrf_token": csrf, "version": str(ver), "action": act},
            follow_redirects=True,
        )
        assert r.status_code == 200
    assert visitor.get("/api/v1/public/status").json["services"] == []
    assert db.checks.count_documents({"monitor_id": mid}) == 11
    assert db.incidents.count_documents({"monitor_id": mid}) == 1
    assert db.notifications.count_documents({"status": "sent"}) == 2
