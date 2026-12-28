import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import mongomock
import pytest

from application import incidents, monitors, notifications, worker

T = datetime(2026, 1, 1, 12, 0, 0)
D = timedelta(minutes=1)


@pytest.fixture
def db():
    database = mongomock.MongoClient().notify_lab
    monitors.migrate(database)
    return database


def _check(i, ok, mid="web"):
    scheduled = T + i * D
    return dict(
        monitor_id=mid,
        scheduled_at=scheduled,
        observed_at=scheduled + timedelta(seconds=1),
        ok=bool(ok),
        interval=60,
        epoch=0,
        reason="ok" if ok else "timeout",
        duration_ms=100 if ok else 5000,
    )


class FakeReceiver:
    def __init__(self):
        self.mode = "ok"
        self.received = []
        self.keys = []
        receiver = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length)
                if receiver.mode == "drop":
                    self.close_connection = True
                    return
                if receiver.mode == "slow":
                    time.sleep(0.35)
                    return
                if receiver.mode == "500":
                    self.send_response(500)
                    self.end_headers()
                    return
                if receiver.mode == "400":
                    self.send_response(400)
                    self.end_headers()
                    return
                receiver.received.append(json.loads(raw.decode("utf-8")))
                receiver.keys.append(self.headers.get("Idempotency-Key"))
                self.send_response(202)
                self.end_headers()

            def log_message(self, *args):
                return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = Thread(target=self.server.serve_forever, daemon=True)

    @property
    def url(self):
        host, port = self.server.server_address
        return f"http://{host}:{port}/hook"

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.server.shutdown()
        self.server.server_close()


def test_one_opening_and_one_resolution_deduplicated(db):
    rows = [_check(i, ok) for i, ok in enumerate([1, 0, 0, 0, 0, 1, 1])]
    db.checks.insert_many(rows)
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda _: incidents.reconcile(db, "web"), range(2)))

    # Re-projecting or re-enqueuing produces no duplicate outbox entries.
    inc = db.incidents.find_one()
    notifications.enqueue_incident(db, inc)
    assert db.notifications.count_documents({}) == 2
    assert notifications.queued_count(db) == 2

    with FakeReceiver() as receiver:
        sender = notifications.http_sender(receiver.url, timeout=1.0)
        summary = notifications.dispatch_pending(
            db, sender, now=lambda: T + 10 * D
        )
        assert summary == {"sent": 2, "retry": 0, "uncertain": 0, "dead": 0}
        assert [m["event"] for m in receiver.received] == [
            "opened",
            "resolved",
        ]
        assert len(set(receiver.keys)) == 2
        assert notifications.queued_count(db) == 0
        # Dispatching again delivers nothing more.
        again = notifications.dispatch_pending(
            db, sender, now=lambda: T + 11 * D
        )
        assert again["sent"] == 0 and len(receiver.received) == 2


def test_brief_failures_stay_quiet(db):
    rows = [_check(i, ok) for i, ok in enumerate([1, 0, 0, 1, 1])]
    db.checks.insert_many(rows)
    incidents.reconcile(db, "web")
    assert db.incidents.count_documents({}) == 0
    assert db.notifications.count_documents({}) == 0


def test_bounded_backoff_permanent_and_uncertain_delivery(db):
    db.checks.insert_many([_check(i, 0) for i in range(3)])
    incidents.reconcile(db, "web")
    assert db.notifications.count_documents({}) == 1

    # Bounded exponential backoff until dead.
    now_ref = [T + 5 * D]
    with FakeReceiver() as receiver:
        receiver.mode = "500"
        sender = notifications.http_sender(receiver.url, timeout=1.0)
        expected_delays = [15, 30, 60, 120]
        for idx, delay in enumerate(expected_delays, 1):
            res = notifications.dispatch_pending(
                db, sender, now=lambda: now_ref[0]
            )
            assert res["retry"] == 1
            doc = db.notifications.find_one()
            assert doc["status"] == "pending" and doc["attempts"] == idx
            assert doc["next_attempt"] == now_ref[0] + timedelta(seconds=delay)
            # Not due before backoff expires.
            before_due = now_ref[0] + timedelta(seconds=delay - 1)
            early = notifications.dispatch_pending(
                db, sender, now=lambda: before_due
            )
            assert sum(early.values()) == 0
            now_ref[0] = doc["next_attempt"]

        # 5th attempt hits MAX_ATTEMPTS -> dead.
        final = notifications.dispatch_pending(
            db, sender, now=lambda: now_ref[0]
        )
        assert final["dead"] == 1
        assert db.notifications.find_one()["status"] == "dead"

    # Uncertain delivery (drop after request transmitted) never auto-retries.
    db.notifications.delete_many({})
    notifications.enqueue_incident(db, db.incidents.find_one())
    with FakeReceiver() as receiver:
        receiver.mode = "drop"
        sender = notifications.http_sender(receiver.url, timeout=0.5)
        res = notifications.dispatch_pending(
            db, sender, now=lambda: T + 10 * D
        )
        assert res["uncertain"] == 1
        doc = db.notifications.find_one()
        assert doc["status"] == "uncertain" and doc["uncertain"] is True
        assert doc["next_attempt"] is None

    # Permanent 4xx moves directly to dead without retries.
    db.notifications.delete_many({})
    notifications.enqueue_incident(db, db.incidents.find_one())
    with FakeReceiver() as receiver:
        receiver.mode = "400"
        sender = notifications.http_sender(receiver.url, timeout=0.5)
        res = notifications.dispatch_pending(
            db, sender, now=lambda: T + 10 * D
        )
        assert res["dead"] == 1
        assert db.notifications.find_one()["attempts"] == 1


def test_collection_continues_during_delivery_failure_and_rollback(db):
    db.monitors.insert_one(
        dict(
            id="svc",
            name="Service",
            target="web",
            state="active",
            version=1,
            created=T,
            updated=T,
            next_run=T,
            interval=60,
            timeout=5,
            epoch=0,
            public=True,
        )
    )
    entries = {"web": ("fixture.example", "8.8.8.8", "/health/live")}
    outcomes = iter(
        [
            ("ok", 200, 20),
            ("http", 503, 50),
            ("http", 503, 50),
            ("http", 503, 50),
            ("ok", 200, 25),
            ("ok", 200, 22),
        ]
    )

    def fake_probe(_entry, _timeout):
        return next(outcomes)

    def broken_sender(_body):
        raise RuntimeError("receiver crashed")

    # Run all 6 scheduled windows while notification delivery fails every tick.
    for i in range(6):
        stamp = T + i * D
        worker.tick(
            db,
            entries,
            run=fake_probe,
            now=lambda s=stamp: s,
            notify=broken_sender,
            dispatch_enabled=True,
        )

    assert db.checks.count_documents({"monitor_id": "svc"}) == 6
    assert db.incidents.count_documents({"monitor_id": "svc"}) == 1
    assert db.incidents.find_one({"monitor_id": "svc"})["resolved"] is not None
    assert db.notifications.count_documents({"status": "pending"}) == 2

    # Rollback: dispatch_enabled=False retains pending events (0 deliveries).
    with FakeReceiver() as receiver:
        sender = notifications.http_sender(receiver.url, timeout=1.0)
        worker.tick(
            db,
            entries,
            run=lambda *_: ("ok", 200, 10),
            now=lambda: T + 10 * D,
            notify=sender,
            dispatch_enabled=False,
        )
        assert receiver.received == []
        assert notifications.queued_count(db) == 2

        # Re-enabling drains pending events cleanly once.
        res = notifications.dispatch_pending(
            db, sender, now=lambda: T + 20 * D
        )
        assert res["sent"] == 2
        assert [m["event"] for m in receiver.received] == [
            "opened",
            "resolved",
        ]
