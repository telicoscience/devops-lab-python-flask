import json
import re

import mongomock

from application import create_app, demo, incidents, monitors
from conftest import MockConfig


def _extract_fixture(html):
    match = re.search(
        r'<script id="demo-fixture" type="application/json">(.*?)</script>',
        html,
        re.DOTALL,
    )
    assert match
    return json.loads(match.group(1))


def test_demo_client_only_and_offline_independent():
    class Offline(MockConfig):
        HOSTED = True
        MONGODB_SETTINGS = None

    client = create_app(Offline).test_client()
    r = client.get("/demo")
    assert r.status_code == 200
    assert r.headers["Cache-Control"] == "no-store"
    csp = r.headers["Content-Security-Policy"]
    assert "connect-src 'none'" in csp
    assert "form-action 'none'" in csp
    assert "script-src 'self'" in csp
    assert client.post("/demo").status_code == 405

    html = r.get_data(as_text=True)
    assert "Synthetic demo" in html and "Client-only replay" in html
    for control in ('id="btn-play"', 'id="btn-pause"', 'id="btn-reset"'):
        assert control in html

    js = client.get("/static/demo.js")
    assert js.status_code == 200
    script = js.get_data(as_text=True)
    for forbidden in ("fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket"):
        assert forbidden not in script


def test_demo_fixture_matches_domain_reconcile():
    client = create_app(MockConfig).test_client()
    html = client.get("/demo").get_data(as_text=True)
    fixture = _extract_fixture(html)
    assert fixture["synthetic"] is True and fixture["client_only"] is True
    frames = fixture["frames"]
    assert len(frames) == 8  # initial state + 7 checks

    # Compare against real incidents.reconcile on a clean DB.
    db = mongomock.MongoClient().demo_check
    monitors.migrate(db)
    rows = demo.domain_rows()
    db.checks.insert_many(rows)
    state = incidents.reconcile(db, "synthetic-checkout")
    outage = db.incidents.find_one()

    final = frames[-1]
    assert final["health"] == state["health"] == "healthy"
    assert final["successes"] == 3 and final["observed"] == 7
    assert final["expected"] == 7 and final["coverage"] == 1.0
    assert final["availability"] == 3 / 7
    assert len(final["incidents"]) == 1
    assert final["incidents"][0]["duration_s"] == outage["duration_s"] == 300
    assert [n["event"] for n in final["notifications"]] == [
        "opened",
        "resolved",
    ]
    # Check intermediate transitions: step 2-3 suspect, step 4 opens.
    assert frames[1]["health"] == "healthy" and frames[1]["incidents"] == []
    assert frames[2]["health"] == "suspect" and frames[2]["incidents"] == []
    assert frames[3]["health"] == "suspect" and frames[3]["incidents"] == []
    assert frames[4]["health"] == "down" and len(frames[4]["incidents"]) == 1
    assert frames[4]["incidents"][0]["resolved"] is None
    assert [n["event"] for n in frames[4]["notifications"]] == ["opened"]
    assert frames[5]["health"] == "down"
    assert [n["event"] for n in frames[5]["notifications"]] == ["opened"]
    assert frames[6]["health"] == "recovering"
    assert frames[6]["incidents"][0]["resolved"] is None


def test_demo_rollback_hides_route_and_links():
    class NoDemo(MockConfig):
        DISABLE_DEMO = True

    client = create_app(NoDemo).test_client()
    assert client.get("/demo").status_code == 404
    assert b"/demo" not in client.get("/status").data
    home = client.get("/", headers={"Accept": "text/html"})
    assert b"/demo" not in home.data
