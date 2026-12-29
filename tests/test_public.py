from datetime import datetime, timedelta, timezone

import pytest
from mongoengine.connection import get_db

from application import create_app
from application.incidents import reconcile
from conftest import MockConfig

API = "/api/v1/public/status"


def seed(db):
    start = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(
        minutes=10
    )
    base = dict(
        public=True,
        state="active",
        name="Checkout",
        target="PRIVATE_HOST",
        id="PRIVATE_ID",
        created=start,
        interval=60,
        timeout=5,
    )
    db.monitors.insert_many(
        [
            base,
            dict(
                base, id="closed", name="PRIVATE_ARCHIVE", state="archived"
            ),
            dict(base, id="hidden", name="PRIVATE_NAME", public=False),
        ]
    )
    db.owned_lab_records.insert_one(dict(name="PRIVATE_PERSON"))
    for i in range(6):
        stamp = start + timedelta(minutes=i)
        db.checks.insert_one(
            dict(
                monitor_id=base["id"],
                scheduled_at=stamp,
                observed_at=stamp,
                ok=i in (0, 5),
                reason="PRIVATE_ERROR",
                duration_ms=10 + 5 * i,
                epoch=0,
                interval=60,
                body="PRIVATE_BODY",
            )
        )
    reconcile(db, base["id"])


@pytest.mark.parametrize("path", ["/status", API])
def test_projection(client, path):
    db = get_db()
    assert client.get(path).status_code == 200
    seed(db)
    r = client.get(path)
    assert r.status_code == 200 and r.headers["Cache-Control"] == "no-store"
    assert b"PRIVATE" not in r.data
    assert b"Checkout" in r.data and b"recovering" in r.data.lower()
    assert b"stale" in r.data.lower()
    assert client.post(path).status_code == 405
    db.monitors.update_one(
        {"id": "PRIVATE_ID"}, {"$set": {"state": "paused"}}
    )
    assert b"paused" in client.get(path).data.lower()
    if path == API:
        s = r.json["services"][0]
        assert len(s["incidents"]) == 1 and len(s["samples"]) == 6
        assert s["availability"] == 2 / 6


def test_negotiation(client):
    for accept in (
        "*/*",
        "application/json",
        "text/html;q=0.1, application/json",
    ):
        r = client.get("/", headers={"Accept": accept})
        assert r.json == "Olá mundo" and "Accept" in r.vary
        assert r.headers["Cache-Control"] == "no-store"
    html = client.get("/", headers={"Accept": "text/html"})
    assert b'href="/status"' in html.data and "Accept" in html.vary


def test_outage():
    class Offline(MockConfig):
        HOSTED = True
        MONGODB_SETTINGS = None

    c = create_app(Offline).test_client()
    assert c.get(API).status_code == 503 and c.get(API).json["unavailable"]
    assert b"Could not load" in c.get("/status").data


@pytest.mark.parametrize("expected,observed,good,percent,coverage", [
    (7, 7, 3, "42.9%", "100.0%"), (10, 4, 4, "100.0%", "40.0%")])
def test_dashboard(client, expected, observed, good, percent, coverage):
    from datetime import datetime, timedelta, timezone

    db = get_db()
    start = datetime.now(timezone.utc) - timedelta(
        minutes=expected, seconds=-30)
    db.monitors.insert_one(dict(id="web", public=True, state="active",
                                name="Example", interval=60, timeout=5,
                                created=start))
    for i in range(observed):
        stamp = start + timedelta(minutes=i)
        db.checks.insert_one(dict(monitor_id="web", scheduled_at=stamp,
                                  observed_at=stamp, ok=i < good,
                                  duration_ms=80))
    html = client.get("/status").get_data(as_text=True)
    assert percent in html and coverage in html
    assert "View checks as a table" in html
    assert ("Incomplete history" in html) == (observed < expected)
