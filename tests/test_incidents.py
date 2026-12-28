from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor

import mongomock
import pytest
from pymongo.errors import DuplicateKeyError

from application import incidents as inc, monitors, reports

T = datetime(2026, 1, 1)
D = timedelta(minutes=1)
DOC = dict(id="web", created=T, interval=60, timeout=5)


@pytest.fixture
def db():
    db = mongomock.MongoClient().lab
    monitors.migrate(db)
    return db


def check(i, ok=False, epoch=0):
    t = T + i * D
    return dict(
        monitor_id="web",
        scheduled_at=t,
        observed_at=t + timedelta(seconds=1),
        ok=bool(ok),
        interval=60,
        epoch=epoch,
        reason="ok" if ok else "http",
        duration_ms=i + 1,
    )


def test_trace(db):
    rows = [check(i, n) for i, n in enumerate([1, 0, 0, 0, 0, 1, 1])]
    db.checks.insert_many(rows[::-1])
    with pytest.raises(DuplicateKeyError):
        db.checks.insert_one(check(3))
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda _: inc.reconcile(db, "web"), range(2)))
    assert db.incidents.count_documents({}) == 1
    outage = db.incidents.find_one()
    assert outage["first_failure"] == rows[1]["observed_at"]
    assert outage["detected"] == rows[3]["observed_at"]
    assert outage["resolved"] == rows[6]["observed_at"]
    assert outage["duration_s"] == 300
    result = reports.summary(db, DOC, T, T + 7 * D)
    assert result["availability"] == 3 / 7 and result["coverage"] == 1
    assert result["p95_ms"] == 7 and result["latency_count"] == 3
    db.checks.insert_one(check(-1))
    assert inc.reconcile(db, "web")["revision"] == 7


def test_replay_after_crash(db, monkeypatch):
    db.checks.insert_many([check(i) for i in (0, 1, 3)])
    assert inc.reconcile(db, "web")["streak"] == 1
    db.checks.insert_many([check(4), check(5)])
    with monkeypatch.context() as patch:

        def crash(*args):
            raise RuntimeError()

        patch.setattr(inc, "project", crash)
        with pytest.raises(RuntimeError):
            inc.reconcile(db, "web")
    state = inc.reconcile(db, "web")
    assert inc.current(DOC, state, T + 9 * D) == ("down", "stale")
    assert inc.current(dict(DOC, epoch=1), state, T + 9 * D) == (
        "unknown",
        "no_data",
    )
    db.checks.insert_many([check(6, 1), check(7, 1, 1), check(9, 1, 1)])
    assert inc.reconcile(db, "web")["health"] == "recovering"
    assert db.incidents.find_one()["resolved"] is None
    db.checks.insert_one(check(10, 1, 1))
    assert inc.reconcile(db, "web")["health"] == "healthy"


def test_windows(db):
    doc = dict(
        DOC,
        schedule=[
            dict(start=T, end=T + 2 * D, interval=60),
            dict(start=T + 4 * D, interval=60),
        ],
    )
    empty = reports.summary(db, doc, T + 2 * D, T + 4 * D)
    assert (
        empty["availability"]
        is empty["coverage"]
        is empty["p95_ms"]
        is None
    )
    assert reports.expected(doc, T, T + 7 * D) == 5
    db.checks.insert_many([check(i) for i in range(55)])
    page = reports.page(db, "web", "checks", T, T + 60 * D)
    other = reports.page(
        db, "web", "checks", T, T + 60 * D, reports.parse(page["before"])
    )
    assert len(page["items"]) == 50 and len(other["items"]) == 5
    assert reports.summary(db, DOC, T, T + 60 * D)["coverage"] == 55 / 60
