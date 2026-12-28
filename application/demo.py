"""Client-only synthetic incident replay backed by the domain fold."""

from datetime import datetime, timedelta
from math import ceil

from flask import Blueprint, render_template

from .incidents import advance

ORIGIN = datetime(2026, 1, 1, 12, 0, 0)
STEP = timedelta(minutes=1)
SEQUENCE = (
    (True, 118, "ok"),
    (False, 5000, "timeout"),
    (False, 5000, "timeout"),
    (False, 5000, "timeout"),
    (False, 5000, "timeout"),
    (True, 164, "ok"),
    (True, 132, "ok"),
)


def _utc(stamp):
    return stamp.isoformat(timespec="seconds") + "Z" if stamp else None


def domain_rows(monitor_id="synthetic-checkout"):
    rows = []
    for index, (ok, ms, reason) in enumerate(SEQUENCE):
        scheduled = ORIGIN + index * STEP
        rows.append(
            dict(
                monitor_id=monitor_id,
                scheduled_at=scheduled,
                observed_at=scheduled + timedelta(seconds=1),
                ok=ok,
                interval=60,
                epoch=0,
                reason=reason,
                duration_ms=ms,
            )
        )
    return rows


def build_fixture():
    rows = domain_rows()
    state = {}
    samples = []
    times = []
    incidents = {}
    order = []
    notifications = []
    seen_events = set()
    frames = [
        dict(
            step=0,
            label="Ready to replay 7 synthetic checks (no server writes).",
            time=_utc(ORIGIN),
            health="waiting",
            streak=0,
            observed=0,
            expected=0,
            successes=0,
            availability=None,
            coverage=None,
            p95_ms=None,
            samples=[],
            incidents=[],
            notifications=[],
        )
    ]

    for index, row in enumerate(rows, 1):
        state = advance(state, row)
        samples.append(
            dict(
                time=_utc(row["observed_at"]),
                ms=row["duration_ms"] if row["ok"] else None,
                reason=row["reason"],
            )
        )
        if row["ok"]:
            times.append(row["duration_ms"])
        sorted_times = sorted(times)
        n = len(sorted_times)
        p95 = sorted_times[ceil(0.95 * n) - 1] if n else None

        note = (
            f"Check {index} · OK ({row['duration_ms']} ms)"
            if row["ok"]
            else f"Check {index} · Failed ({row['reason']})"
        )
        pending = state.get("pending")
        if pending:
            iid = pending["_id"]
            if iid not in incidents:
                order.append(iid)
            incidents[iid] = dict(
                id=iid,
                first_failure=_utc(pending["first_failure"]),
                detected=_utc(pending["detected"]),
                resolved=_utc(pending.get("resolved")),
                duration_s=pending.get("duration_s"),
            )
            for ev in pending["events"]:
                key = (iid, ev["event"])
                if key not in seen_events:
                    seen_events.add(key)
                    notifications.append(
                        dict(
                            event=ev["event"],
                            at=_utc(ev["at"]),
                            channel="simulated-only",
                        )
                    )
                    if ev["event"] == "opened":
                        note += " · Incident opened"
                    elif ev["event"] == "resolved":
                        note += " · Incident resolved"

        frames.append(
            dict(
                step=index,
                label=note,
                time=_utc(row["observed_at"]),
                health=state["health"],
                streak=state["streak"],
                observed=index,
                expected=index,
                successes=n,
                availability=n / index,
                coverage=1.0,
                p95_ms=p95,
                samples=list(samples),
                incidents=[incidents[iid] for iid in order],
                notifications=list(notifications),
            )
        )

    return dict(
        synthetic=True,
        client_only=True,
        service="Checkout API (Synthetic Fixture)",
        policy=dict(
            interval_s=60,
            timeout_s=5,
            open_after=3,
            recover_after=2,
        ),
        frames=frames,
    )


def headers(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'none'; style-src 'unsafe-inline'; "
        "script-src 'self'; connect-src 'none'; "
        "form-action 'none'; frame-ancestors 'none'"
    )
    return response


def register(app):
    if app.config.get("DISABLE_DEMO"):
        return
    routes = Blueprint("demo", __name__)
    routes.after_request(headers)

    @routes.get("/demo")
    def demo_page():
        return render_template("demo.html", fixture=build_fixture())

    app.register_blueprint(routes)
