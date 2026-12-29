"""Read-only allowlist projection. No legacy data, probes or admin sessions."""

from datetime import datetime, timedelta, timezone

from flask import Blueprint, jsonify, render_template
from mongoengine.connection import ConnectionFailure, get_db
from pymongo.errors import PyMongoError

from .incidents import current
from .reports import summary, window


def utc(stamp):
    return stamp.isoformat(timespec="seconds") + "Z" if stamp else None


def snapshot(db, doc, end):
    mid = doc["id"]
    start = end - timedelta(days=1)
    state = db.progress.find_one({"_id": mid}) or {}
    health, freshness = current(doc, state, end)
    data = summary(db, doc, start, end)
    history = (
        db.checks.find(
            window(mid, "scheduled_at", start, end),
            {"observed_at": 1, "ok": 1, "duration_ms": 1},
        )
        .sort("scheduled_at", -1)
        .limit(24)
    )
    samples = [
        dict(
            time=utc(row["observed_at"]),
            ms=row["duration_ms"] if row["ok"] else None,
        )
        for row in history
    ]
    timeline = (
        db.incidents.find(
            {
                "monitor_id": mid,
                "$or": [{"resolved": None}, {"resolved": {"$gte": start}}],
            },
            {"detected": 1, "resolved": 1, "first_failure": 1},
        )
        .sort("detected", -1)
        .limit(10)
    )
    return dict(
        alias=doc["name"],
        state=doc["state"],
        health=health,
        freshness=freshness,
        last_check=utc(state.get("observed")),
        observed=data["observed"],
        expected=data["expected"],
        successes=data["successes"],
        coverage=data["coverage"],
        availability=data["availability"],
        p95_ms=data["p95_ms"],
        samples=samples[::-1],
        incidents=[
            dict(detected=utc(i["detected"]), resolved=utc(i["resolved"]),
                 first_failure=utc(i.get("first_failure")),
                 elapsed_s=int(((i["resolved"] or end) -
                                i["first_failure"]).total_seconds())
                 if i.get("first_failure") else None)
            for i in timeline
        ],
    )


def headers(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'"
    )
    return response


def register(app, ping):
    def response(html):
        code = 200
        services = []
        end = datetime.now(timezone.utc).replace(tzinfo=None)
        try:
            ping()
            db = get_db()
            docs = (
                db.monitors.find(
                    {
                        "public": True,
                        "state": {"$in": ["active", "paused"]},
                    },
                    {
                        "name": 1,
                        "id": 1,
                        "state": 1,
                        "epoch": 1,
                        "schedule": 1,
                        "interval": 1,
                        "timeout": 1,
                        "created": 1,
                    },
                )
                .sort("name", 1)
                .limit(20)
            )
            services = [snapshot(db, doc, end) for doc in docs]
        except (ConnectionFailure, PyMongoError, ValueError):
            code = 503
        payload = dict(
            as_of=utc(end), services=services, unavailable=code == 503
        )
        if html:
            return (
                render_template(
                    "status.html",
                    demo_enabled=not app.config.get("DISABLE_DEMO"),
                    **payload,
                ),
                code,
            )
        return jsonify(payload), code

    app.register_blueprint(bp_factory(response))


def bp_factory(view):
    routes = Blueprint("status", __name__)
    routes.after_request(headers)
    routes.add_url_rule("/status", "html", lambda: view(True))
    routes.add_url_rule(
        "/api/v1/public/status", "json", lambda: view(False)
    )
    return routes
