from datetime import timedelta

import pytest
from mongoengine.connection import get_db
from werkzeug.security import generate_password_hash

from application import create_app, monitors
from conftest import MockConfig


class Config(MockConfig):
    OPERATOR_HASH = generate_password_hash("fixture")
    MONITOR_READ_TOKEN = "read-only"
    TARGET_KEYS = {"web", "db", "api"}


M = "/api/v1/monitors"
S = "/api/v1/session"
DATA = {"name": "Web", "target": "web"}
READ = {"Authorization": "Bearer read-only"}


@pytest.fixture
def browser():
    return create_app(Config).test_client()


def login(browser):
    result = browser.post(S, json={"password": "fixture"})
    assert result.status_code == 200
    cookie = result.headers["Set-Cookie"]
    assert all(v in cookie for v in ("HttpOnly", "Secure", "SameSite=Strict"))
    return {"X-CSRF-Token": result.json["csrf"]}


def test_isolated_migration(browser):
    db = get_db()
    db.owned_lab_records.insert_one({"_id": 1, "owner": "fixture"})
    monitors.migrate(db)
    before = db.monitors.index_information()
    monitors.migrate(db)
    assert before == db.monitors.index_information()
    assert db.owned_lab_records.find_one() == {"_id": 1, "owner": "fixture"}


def test_auth(browser):
    assert browser.get(M).status_code == 401
    assert browser.get(M, headers=READ).status_code == 200
    assert browser.get("/users", headers=READ).status_code == 401
    assert browser.post(M, headers=READ, json=DATA).status_code == 403
    headers = login(browser)
    assert browser.post(M, json=DATA).status_code == 403
    assert browser.delete(S, headers=headers).status_code == 204
    assert browser.get(M).status_code == 401
    assert get_db().operator_sessions.count_documents({}) == 0


def test_expiration(browser, monkeypatch):
    login(browser)
    later = monitors.now() + timedelta(minutes=31)
    monkeypatch.setattr(monitors, "now", lambda: later)
    assert browser.get(M).status_code == 401


def test_limit(browser, monkeypatch):
    stamp = monitors.now()
    monkeypatch.setattr(monitors, "now", lambda: stamp)
    # Use a fixed window to avoid crossing a minute in CI.
    for i in range(6):
        result = browser.post(S, json={"password": "wrong"})
        assert result.status_code == (401 if i < 5 else 429)


def test_lifecycle(browser):
    h = login(browser)
    new = browser.post(M, headers=h, json=DATA)
    assert new.status_code == 201 and new.json["public"] is False
    assert new.json["interval"] == 60 and new.json["timeout"] == 5
    assert browser.post(M, headers=h, json=DATA).status_code == 409
    path = M + "/" + new.json["id"]
    assert browser.get(path, headers=READ).status_code == 200
    assert browser.get(M + "/absent").status_code == 404
    get_db().history.insert_one({"monitor": new.json["id"]})
    for v, action in enumerate(["pause", "resume", "archive"], 1):
        data = {"version": v, "action": action}
        result = browser.patch(path, headers=h, json=data)
        assert result.status_code == 200 and result.json["version"] == v + 1
        assert browser.patch(path, headers=h, json=data).status_code == 409
    assert browser.get(path).json["state"] == "archived"
    assert get_db().history.count_documents({}) == 1
    assert browser.post(M, headers=h, json=DATA).status_code == 201


def test_paging_and_validation(browser, monkeypatch):
    h = login(browser)
    for data in [{"target": "https://example.test"}, {"interval": 0},
                 {"timeout": True}, {"owner": "x"}, {"name": " "}]:
        assert browser.post(M, headers=h, json=DATA | data).status_code == 400
    monkeypatch.setattr(monitors, "LIMIT", 2)
    for key in ("web", "db", "api"):
        r = browser.post(M, headers=h, json=DATA | {"target": key})
        assert r.status_code == (409 if key == "api" else 201)
    assert browser.get(M + "?limit=51").status_code == 400
    assert browser.get(M + "?limit=1&offset=1").json == browser.get(M).json[1:]
    path = M + "/" + browser.get(M).json[0]["id"]
    r = browser.patch(path, headers=h, json={"name": "New", "version": 1})
    assert r.json["name"] == "New"


def test_history_access(browser):
    created = browser.post(M, json=DATA, headers=login(browser))
    path = M + "/" + created.json["id"] + "/"
    for kind in ("checks", "summary", "incidents"):
        r = browser.get(path+kind+"?period=7d", headers=READ)
        assert r.status_code == 200
        r = browser.get(path+kind+"?period=x", headers=READ)
        assert r.status_code == 400
    client = create_app(Config).test_client()
    assert client.get(path+"checks").status_code == 401
