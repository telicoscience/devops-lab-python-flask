"""Single-team monitor management. No network requests to targets here."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from hmac import compare_digest
from secrets import token_urlsafe
from uuid import uuid4

from flask import Blueprint, current_app, jsonify, request
from mongoengine.connection import get_db
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError, PyMongoError
from werkzeug.security import check_password_hash

bp = Blueprint("monitors", __name__, url_prefix="/api/v1")
COOKIE = "__Host-pulseops"
LIMIT = 20
EDIT = {"name", "target", "interval", "timeout", "public"}
ACTIONS = {"pause": ("active", "paused"), "resume": ("paused", "active")}
PROJECTION = {"_id": 0, "slot": 0}


def now():
    return datetime.now(timezone.utc)


def migrate(db):
    db.incidents.create_index([("monitor_id", 1), ("detected", -1)])
    db.incidents.create_index("monitor_id", unique=True,
                              partialFilterExpression={"resolved": None})
    db.checks.create_index([("monitor_id", 1), ("scheduled_at", 1)],
                           unique=True)
    db.monitors.create_index("id", unique=True)
    db.monitors.create_index("slot", unique=True, sparse=True)
    db.monitors.create_index(
        "target", unique=True,
        partialFilterExpression={"slot": {"$exists": True}})
    db.monitors.create_index([("state", 1), ("next_run", 1)])
    db.notifications.create_index(
        [("incident_id", 1), ("event", 1), ("channel", 1)], unique=True
    )
    db.notifications.create_index([("status", 1), ("next_attempt", 1)])
    for table in (db.operator_sessions, db.login_attempts):
        table.create_index("expires", expireAfterSeconds=0)


def digest(value):
    return sha256(value.encode()).hexdigest()


def same(a, b):
    return bool(a and b and compare_digest(a.encode(), b.encode()))


def error(code):
    return jsonify(error={400: "Invalid input", 401: "Unauthorized",
                          403: "Forbidden", 404: "Not found",
                          409: "Conflict or limit reached",
                          429: "Try later", 503: "Unavailable"}[code]), code


@bp.after_request
def private(response):
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.errorhandler(PyMongoError)
def unavailable(_):
    return error(503)


def register(app, ping):
    if not app.config.get("OPERATOR_HASH"):
        return
    token = app.config.get("MONITOR_READ_TOKEN")
    if token and token in (
            app.config.get("LAB_API_TOKEN"), app.config.get(
                "LAB_SECONDARY_TOKEN")):
        raise ValueError("Use a separate automation token")

    def database():
        ping()
        db = get_db()
        if not app.extensions.get("monitor_indexes"):
            migrate(db)
            app.extensions["monitor_indexes"] = True
        return db

    app.extensions["monitor_db"] = database

    @app.cli.command("init-monitors")
    def initialize():
        migrate(database())

    app.register_blueprint(bp)


def database():
    return current_app.extensions["monitor_db"]()


def session_key():
    return digest(request.cookies.get(COOKIE, ""))


def active_session(db):
    if not request.cookies.get(COOKIE):
        return None
    return db.operator_sessions.find_one(
        {"_id": session_key(), "expires": {"$gt": now()}})


def attempt_login(db, remote_addr, password, operator_hash):
    stamp = now()
    # Shared across WSGI workers. Ignore untrusted forwarded headers.
    key = digest(f"{remote_addr}/{int(stamp.timestamp()) // 60}")
    attempt = db.login_attempts.find_one_and_update(
        {"_id": key}, {"$inc": {"count": 1}, "$setOnInsert": {
            "expires": stamp + timedelta(minutes=2)}},
        upsert=True, return_document=ReturnDocument.AFTER)
    if attempt["count"] > 5:
        return None, None, 429
    if not check_password_hash(operator_hash, password):
        return None, None, 401
    sid, csrf = token_urlsafe(32), token_urlsafe(32)
    db.operator_sessions.delete_one({"_id": session_key()})
    db.operator_sessions.insert_one({"_id": digest(sid), "csrf": csrf,
                                     "expires": stamp + timedelta(minutes=30)})
    return sid, csrf, 200


@bp.before_request
def authorize():
    if request.endpoint == "monitors.login":
        return
    auth = request.headers.get("Authorization")
    if auth:
        token = current_app.config.get("MONITOR_READ_TOKEN")
        if not token or not same(auth, "Bearer " + token):
            return error(401)
        if request.method not in ("GET", "HEAD"):
            return error(403)
        return
    session = active_session(database())
    if not session:
        return error(401)
    if request.method not in ("GET", "HEAD") and not same(
            session["csrf"], request.headers.get("X-CSRF-Token")):
        return error(403)


@bp.post("/session")
def login():
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or not isinstance(body.get("password"), str):
        return error(400)
    sid, csrf, code = attempt_login(
        database(), request.remote_addr, body["password"],
        current_app.config["OPERATOR_HASH"])
    if code != 200:
        return error(code)
    response = jsonify(csrf=csrf)
    response.set_cookie(COOKIE, sid, max_age=1800, secure=True, httponly=True,
                        samesite="Strict", path="/")
    return response


@bp.delete("/session")
def logout():
    database().operator_sessions.delete_one({"_id": session_key()})
    response = current_app.response_class(status=204)
    response.delete_cookie(COOKIE, secure=True, httponly=True,
                           samesite="Strict")
    return response


def field_errors(doc, targets):
    errs = {}
    name = doc.get("name")
    if not isinstance(name, str) or not 0 < len(name.strip()) <= 80:
        errs["name"] = "Enter a name between 1 and 80 characters."
    target = doc.get("target")
    if not isinstance(target, str) or target not in targets:
        errs["target"] = "Select an approved target key."
    if type(doc.get("public")) is not bool:
        errs["public"] = "Public visibility must be true or false."
    interval = doc.get("interval")
    if type(interval) is not int or not 30 <= interval <= 3600:
        errs["interval"] = "Interval must be between 30 and 3600 seconds."
    timeout = doc.get("timeout")
    if type(timeout) is not int or not 1 <= timeout <= 10:
        errs["timeout"] = "Timeout must be between 1 and 10 seconds."
    return errs


def valid(doc):
    return not field_errors(doc, current_app.config["TARGET_KEYS"])


def view(doc):
    return {k: (v.replace(tzinfo=timezone.utc).isoformat()
                if isinstance(v, datetime) else v)
            for k, v in doc.items()
            if k in EDIT | {"id", "state", "version", "created",
                            "updated", "next_run"}}


def create_record(db, data, targets):
    if not isinstance(data, dict) or data.keys() - EDIT:
        return None, 400, {"_form": "Invalid monitor fields."}
    doc = dict(interval=60, timeout=5, public=False) | data
    errs = field_errors(doc, targets)
    if errs:
        return None, 400, errs
    table = db.monitors
    stamp = now()
    doc.update(id=uuid4().hex, state="active", version=1, created=stamp,
               updated=stamp, next_run=stamp, epoch=0,
               schedule=[dict(start=stamp, interval=doc["interval"])])
    # Unique slots enforce the quota even for concurrent requests.
    for slot in range(LIMIT):
        try:
            table.insert_one(dict(doc, slot=slot))
            return doc, 201, {}
        except DuplicateKeyError:
            if table.find_one({"target": doc["target"],
                               "slot": {"$exists": True}}):
                break
    return None, 409, {"_form": "Target already monitored or quota reached."}


def patch_record(db, monitor_id, version, raw, targets):
    table = db.monitors
    doc = table.find_one({"id": monitor_id})
    if not doc:
        return None, 404, {"_form": "Monitor not found."}
    if (not isinstance(raw, dict) or type(version) is not int or not raw
            or raw.keys() - EDIT - {"action"}):
        return None, 400, {"_form": "Invalid update payload."}
    data = dict(raw)
    query = {"id": monitor_id, "version": version}
    if doc["state"] == "archived" or doc["version"] != version:
        return None, 409, {
            "_form": "Monitor changed or is archived. Reload and try again."}
    update = {"$inc": {"version": 1}}
    if "action" in data:
        action = data.pop("action")
        if data or not isinstance(action, str):
            return None, 400, {"_form": "Invalid monitor action."}
        if action == "archive":
            data.update(state="archived", next_run=None)
            update["$unset"] = {"slot": ""}
        elif action in ACTIONS:
            start, end = ACTIONS[action]
            if doc["state"] != start:
                return None, 409, {
                    "_form": f"Cannot {action} a {doc['state']} monitor."}
            data.update(state=end, next_run=now() if end == "active" else None)
        else:
            return None, 400, {"_form": "Invalid monitor action."}
    else:
        errs = field_errors(doc | data, targets)
        if errs:
            return None, 400, errs
    stamp = now()
    if {"state", "interval", "target"} & data.keys():
        naive = stamp.replace(tzinfo=None)
        schedule = doc.get("schedule", [
            dict(start=doc["created"], interval=doc["interval"])])
        if schedule and "end" not in schedule[-1]:
            schedule[-1]["end"] = naive
        if data.get("state", doc["state"]) == "active":
            prev = (
                doc["next_run"].replace(tzinfo=None)
                if doc.get("next_run")
                else naive
            )
            start = max(naive, prev)
            data["next_run"] = start
            schedule.append(dict(start=start, interval=data.get(
                "interval", doc["interval"])))
        data["schedule"] = schedule
        update["$inc"]["epoch"] = 1
    update.setdefault("$unset", {}).update(lease="", until="")
    update["$set"] = dict(data, updated=stamp)
    try:
        result = table.find_one_and_update(
            query, update,
            return_document=ReturnDocument.AFTER)
    except DuplicateKeyError:
        return None, 409, {"_form": "Target is already monitored."}
    if not result:
        return None, 409, {
            "_form": "Monitor changed concurrently. Reload and try again."}
    return result, 200, {}


@bp.post("/monitors")
def create():
    data = request.get_json(silent=True)
    doc, code, _ = create_record(
        database(), data, current_app.config["TARGET_KEYS"])
    return (jsonify(view(doc)), 201) if code == 201 else error(code)


@bp.get("/monitors")
def listing():
    try:
        offset = int(request.args.get("offset", 0))
        limit = int(request.args.get("limit", 20))
    except ValueError:
        return error(400)
    if not 0 <= offset <= 100000 or not 1 <= limit <= 50:
        return error(400)
    cursor = database().monitors.find({}, PROJECTION).sort(
        [("created", 1), ("id", 1)]).skip(offset).limit(limit)
    return jsonify([view(doc) for doc in cursor])


@bp.route("/monitors/<monitor_id>", methods=["GET", "PATCH"])
def detail(monitor_id):
    table = database().monitors
    doc = table.find_one({"id": monitor_id})
    if not doc:
        return error(404)
    if request.method != "PATCH":
        return jsonify(view(doc))
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or "version" not in data:
        return error(400)
    body = dict(data)
    version = body.pop("version")
    result, code, _ = patch_record(
        database(), monitor_id, version, body,
        current_app.config["TARGET_KEYS"])
    return jsonify(view(result)) if code == 200 else error(code)


@bp.get("/monitors/<monitor_id>/<kind>")
def report(monitor_id, kind):
    from .reports import PERIODS, page, parse, summary
    from .incidents import current

    if kind not in ("checks", "incidents", "summary"):
        return error(404)
    db = database()
    doc = db.monitors.find_one({"id": monitor_id})
    if not doc:
        return error(404)
    stamp = now().replace(tzinfo=None)
    try:
        period = PERIODS[request.args.get("period", "24h")]
        end = parse(request.args["end"]) if "end" in request.args else stamp
        start = end - period
        if end > stamp:
            return error(400)
        before = parse(request.args["before"]) if "before" in request.args \
            else None
    except (KeyError, ValueError, OverflowError):
        return error(400)
    if kind == "summary":
        state = db.progress.find_one({"_id": monitor_id}) or {}
        health, freshness = current(doc, state, stamp)
        result = dict(summary(db, doc, start, end), health=health,
                      freshness=freshness, state=doc["state"])
    else:
        result = page(db, monitor_id, kind, start, end, before)
    return jsonify(
        **result, end=end.isoformat()+"Z")
