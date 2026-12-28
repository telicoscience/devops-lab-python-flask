import re
from datetime import datetime, timedelta, timezone

import pytest
from mongoengine.connection import get_db
from werkzeug.security import generate_password_hash

from application import create_app, monitors
from application.incidents import reconcile
from conftest import MockConfig


class ConsoleConfig(MockConfig):
    OPERATOR_HASH = generate_password_hash("fixture-pass")
    MONITOR_READ_TOKEN = "read-only-token"
    TARGET_KEYS = {"web", "api"}


class DisabledConsoleConfig(ConsoleConfig):
    DISABLE_CONSOLE = True


@pytest.fixture
def browser():
    return create_app(ConsoleConfig).test_client()


def _csrf(html):
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert match
    return match.group(1)


def _login(browser):
    r = browser.post(
        "/admin/login",
        data={"password": "fixture-pass"},
        follow_redirects=True,
    )
    assert r.status_code == 200
    assert b"Operator console" in r.data
    return _csrf(r.get_data(as_text=True))


def test_console_opt_in_and_rollback(client):
    assert client.get("/admin").status_code == 404
    assert client.get("/admin/login").status_code == 404
    disabled = create_app(DisabledConsoleConfig).test_client()
    assert disabled.get("/admin").status_code == 404
    assert disabled.get("/admin/login").status_code == 404
    # Operator API remains available when console is rolled back.
    r = disabled.post("/api/v1/session", json={"password": "fixture-pass"})
    assert r.status_code == 200


def test_server_permissions_and_rate_limit(browser, monkeypatch):
    r = browser.get("/admin")
    assert r.status_code == 303
    assert r.headers["Location"].endswith("/admin/login")
    res = browser.post("/admin/monitors", data={"name": "A"})
    assert res.status_code == 401
    read_hdr = {"Authorization": "Bearer read-only-token"}
    assert browser.get("/admin", headers=read_hdr).status_code == 403
    assert browser.get("/admin/login", headers=read_hdr).status_code == 403
    assert browser.post("/admin/login", headers=read_hdr).status_code == 403

    stamp = monitors.now()
    monkeypatch.setattr(monitors, "now", lambda: stamp)
    for i in range(6):
        res = browser.post("/admin/login", data={"password": "wrong"})
        assert res.status_code == (401 if i < 5 else 429)
        if i < 5:
            assert b'aria-invalid="true"' in res.data
            assert b"autofocus" in res.data


def test_csrf_and_logout(browser):
    csrf = _login(browser)
    # Missing or wrong CSRF is blocked server-side.
    assert (
        browser.post(
            "/admin/monitors",
            data={
                "name": "Web",
                "target": "web",
                "interval": "60",
                "timeout": "5",
            },
        ).status_code
        == 403
    )
    assert (
        browser.post(
            "/admin/logout", data={"csrf_token": "wrong"}
        ).status_code
        == 403
    )
    out = browser.post("/admin/logout", data={"csrf_token": csrf})
    assert out.status_code == 303
    assert browser.get("/admin").status_code == 303
    assert get_db().operator_sessions.count_documents({}) == 0


def test_create_edit_pause_resume_archive_and_retained_history(browser):
    csrf = _login(browser)
    # Field errors + keyboard focus on invalid input.
    bad = browser.post(
        "/admin/monitors",
        data={
            "csrf_token": csrf,
            "name": "   ",
            "target": "unapproved",
            "interval": "10",
            "timeout": "abc",
        },
    )
    assert bad.status_code == 400
    body = bad.get_data(as_text=True)
    assert 'aria-invalid="true"' in body
    assert 'id="create-name"' in body and "autofocus" in body
    assert "Enter a name between 1 and 80 characters." in body
    assert "Select an approved target key." in body
    assert "Interval must be between 30 and 3600 seconds." in body
    assert "Timeout must be a whole number." in body

    # Create valid monitor.
    created = browser.post(
        "/admin/monitors",
        data={
            "csrf_token": csrf,
            "name": "Checkout",
            "target": "web",
            "interval": "60",
            "timeout": "5",
            "public": "on",
        },
        follow_redirects=True,
    )
    assert created.status_code == 200
    assert b"Monitor created." in created.data
    assert created.headers["Cache-Control"] == "no-store"
    assert "frame-ancestors 'none'" in created.headers[
        "Content-Security-Policy"
    ]

    db = get_db()
    mon = db.monitors.find_one({"target": "web"})
    assert mon is not None and mon["public"] is True
    mid = mon["id"]

    # Seed historical checks and an incident to confirm archive retains data.
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    start = now_utc - timedelta(minutes=8)
    for i, ok in enumerate([1, 0, 0, 0, 1, 1]):
        t = start + timedelta(minutes=i)
        db.checks.insert_one(
            dict(
                monitor_id=mid,
                scheduled_at=t,
                observed_at=t + timedelta(seconds=1),
                ok=bool(ok),
                interval=60,
                epoch=0,
                reason="ok" if ok else "http",
                duration_ms=50,
            )
        )
    reconcile(db, mid)
    assert db.checks.count_documents({"monitor_id": mid}) == 6
    assert db.incidents.count_documents({"monitor_id": mid}) == 1

    # Duplicate target returns 409 with role=alert.
    dup = browser.post(
        "/admin/monitors",
        data={
            "csrf_token": csrf,
            "name": "Duplicate",
            "target": "web",
            "interval": "60",
            "timeout": "5",
        },
    )
    assert dup.status_code == 409 and b'role="alert"' in dup.data

    # Invalid edit returns 400 with field error and focus.
    bad_edit = browser.post(
        f"/admin/monitors/{mid}/edit",
        data={
            "csrf_token": csrf,
            "version": "1",
            "name": "Checkout",
            "target": "web",
            "interval": "5",
            "timeout": "5",
        },
    )
    assert bad_edit.status_code == 400
    assert f'id="edit-{mid}-interval"'.encode() in bad_edit.data
    assert b'aria-invalid="true"' in bad_edit.data

    # Valid edit increments version to 2.
    edited = browser.post(
        f"/admin/monitors/{mid}/edit",
        data={
            "csrf_token": csrf,
            "version": "1",
            "name": "Checkout Primary",
            "target": "web",
            "interval": "120",
            "timeout": "4",
            "public": "on",
        },
        follow_redirects=True,
    )
    assert edited.status_code == 200 and b"Monitor updated." in edited.data
    assert db.monitors.find_one({"id": mid})["version"] == 2

    # Stale version edit returns 409.
    stale = browser.post(
        f"/admin/monitors/{mid}/edit",
        data={
            "csrf_token": csrf,
            "version": "1",
            "name": "Stale",
            "target": "web",
            "interval": "120",
            "timeout": "4",
        },
    )
    assert stale.status_code == 409

    # Pause (v2->v3), Resume (v3->v4), Archive (v4->v5).
    for ver, act in ((2, "pause"), (3, "resume"), (4, "archive")):
        res = browser.post(
            f"/admin/monitors/{mid}/action",
            data={"csrf_token": csrf, "version": str(ver), "action": act},
            follow_redirects=True,
        )
        assert res.status_code == 200
    final_mon = db.monitors.find_one({"id": mid})
    assert final_mon["state"] == "archived" and final_mon["version"] == 5

    # Archived monitor is immutable and retains checks & incidents.
    blocked = browser.post(
        f"/admin/monitors/{mid}/action",
        data={"csrf_token": csrf, "version": "5", "action": "resume"},
    )
    assert blocked.status_code == 409
    assert db.checks.count_documents({"monitor_id": mid}) == 6
    assert db.incidents.count_documents({"monitor_id": mid}) == 1
    page = browser.get("/admin").get_data(as_text=True)
    assert "6 checks" in page and "1 incidents" in page
    assert "Skip to main content" in page
