"""Authenticated operator console. Server-rendered forms with strict CSRF."""

from datetime import datetime, timedelta, timezone

from secrets import token_urlsafe

from flask import (
    g,
    Blueprint,
    current_app,
    redirect,
    render_template,
    request,
    url_for,
)
from pymongo.errors import PyMongoError

from .incidents import current
from .monitors import (
    COOKIE,
    active_session,
    attempt_login,
    create_record,
    database,
    patch_record,
    same,
    session_key,
)
from .reports import summary

bp = Blueprint("admin", __name__, url_prefix="/admin")

NOTICES = {
    "created": "Monitor created.",
    "updated": "Monitor updated.",
    "pause": "Monitor paused. Checks are suspended.",
    "resume": "Monitor resumed. Waiting for fresh observations.",
    "archive": "Monitor archived. Historical checks and incidents retained.",
}


@bp.before_request
def script_nonce():
    g.console_nonce = token_urlsafe(24)


def headers(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'none'; style-src 'unsafe-inline'; "
        "frame-ancestors 'none'; "
        f"script-src 'nonce-{g.console_nonce}'; form-action 'self'; "
        "base-uri 'none'"
    )
    return response


bp.after_request(headers)


def _render_login(error=None, focus_id="password"):
    return render_template(
        "admin_login.html",
        error=error,
        focus_id=focus_id,
        demo_enabled=not current_app.config.get("DISABLE_DEMO"),
    )


@bp.errorhandler(PyMongoError)
def unavailable(_):
    return (
        _render_login(
            error="Database unavailable. Try again shortly.",
            focus_id="login-alert",
        ),
        503,
    )


def _require_operator(check_csrf=False):
    if request.headers.get("Authorization"):
        return None, (
            _render_login(
                error="Operator session required. Bearer tokens are denied.",
                focus_id="login-alert",
            ),
            403,
        )
    session = active_session(database())
    if not session:
        if request.method in ("GET", "HEAD"):
            return None, redirect(url_for("admin.login_view"), code=303)
        return None, (
            _render_login(
                error="Session expired. Sign in to continue.",
                focus_id="password",
            ),
            401,
        )
    if check_csrf and not same(
        session["csrf"], request.form.get("csrf_token", "")
    ):
        return None, (
            _render_login(
                error="Invalid CSRF token. Reload the console and retry.",
                focus_id="login-alert",
            ),
            403,
        )
    return session, None


def _parse_int(value, label):
    try:
        return int(value.strip()), None
    except (AttributeError, ValueError):
        return None, f"{label} must be a whole number."


def _parse_monitor_form(form):
    raw = {
        "name": form.get("name", ""),
        "target": form.get("target", ""),
        "interval": form.get("interval", "60"),
        "timeout": form.get("timeout", "5"),
        "public": form.get("public") == "on",
    }
    errs = {}
    interval, err = _parse_int(raw["interval"], "Interval")
    if err:
        errs["interval"] = err
    timeout, err = _parse_int(raw["timeout"], "Timeout")
    if err:
        errs["timeout"] = err
    payload = {
        "name": raw["name"],
        "target": raw["target"],
        "public": raw["public"],
        "interval": interval,
        "timeout": timeout,
    }
    return raw, payload, errs


def _rows(db):
    end = datetime.now(timezone.utc).replace(tzinfo=None)
    start = end - timedelta(days=1)
    docs = db.monitors.find({}).sort([("created", 1), ("id", 1)])
    items = []
    for doc in docs:
        mid = doc["id"]
        state = db.progress.find_one({"_id": mid}) or {}
        health, freshness = current(doc, state, end)
        stats = summary(db, doc, start, end)
        checks_total = db.checks.count_documents({"monitor_id": mid})
        incidents_total = db.incidents.count_documents({"monitor_id": mid})
        items.append(
            dict(
                id=mid,
                name=doc["name"],
                target=doc["target"],
                interval=doc["interval"],
                timeout=doc["timeout"],
                public=doc["public"],
                state=doc["state"],
                version=doc["version"],
                last_check=state.get("observed"),
                health=health,
                freshness=freshness,
                availability=stats["availability"],
                coverage=stats["coverage"],
                checks_total=checks_total,
                incidents_total=incidents_total,
            )
        )
    return items


def _render_console(session, **extra):
    db = database()
    targets = sorted(current_app.config["TARGET_KEYS"])
    context = dict(
        csrf=session["csrf"],
        targets=targets,
        monitors=_rows(db),
        notice=NOTICES.get(request.args.get("notice", "")),
        alert=None,
        create_form=dict(
            name="",
            target=targets[0] if targets else "",
            interval="60",
            timeout="5",
            public=False,
        ),
        create_errors={},
        edit_id=None,
        edit_form={},
        edit_errors={},
        focus_id=None,
        demo_enabled=not current_app.config.get("DISABLE_DEMO"),
    )
    context.update(extra)
    return render_template("admin.html", **context)


@bp.get("/login")
def login_view():
    if request.headers.get("Authorization"):
        return (
            _render_login(
                error="Operator session required. Bearer tokens are denied.",
                focus_id="login-alert",
            ),
            403,
        )
    if active_session(database()):
        return redirect(url_for("admin.console"), code=303)
    return _render_login(error=None, focus_id="password")


@bp.post("/login")
def login_submit():
    if request.headers.get("Authorization"):
        return (
            _render_login(
                error="Operator session required. Bearer tokens are denied.",
                focus_id="login-alert",
            ),
            403,
        )
    password = request.form.get("password", "")
    sid, _, code = attempt_login(
        database(),
        request.remote_addr,
        password,
        current_app.config["OPERATOR_HASH"],
    )
    if code == 429:
        return (
            _render_login(
                error="Too many attempts. Wait one minute and try again.",
                focus_id="login-alert",
            ),
            429,
        )
    if code != 200:
        return (
            _render_login(
                error="Invalid operator password.",
                focus_id="password",
            ),
            401,
        )
    response = redirect(url_for("admin.console"), code=303)
    response.set_cookie(
        COOKIE,
        sid,
        max_age=1800,
        secure=True,
        httponly=True,
        samesite="Strict",
        path="/",
    )
    return response


@bp.post("/logout")
def logout_submit():
    _, denied = _require_operator(check_csrf=True)
    if denied:
        return denied
    database().operator_sessions.delete_one({"_id": session_key()})
    response = redirect(url_for("admin.login_view"), code=303)
    response.delete_cookie(
        COOKIE, secure=True, httponly=True, samesite="Strict", path="/"
    )
    return response


@bp.get("")
def console():
    session, denied = _require_operator()
    if denied:
        return denied
    return _render_console(session)


@bp.post("/monitors")
def create_monitor():
    session, denied = _require_operator(check_csrf=True)
    if denied:
        return denied
    raw, payload, parse_errs = _parse_monitor_form(request.form)
    _, code, errs = create_record(
        database(), payload, current_app.config["TARGET_KEYS"]
    )
    if code == 201:
        return redirect(url_for("admin.console", notice="created"), code=303)
    merged = errs | parse_errs
    if code == 400:
        first = next(
            (k for k in ("name", "target", "interval", "timeout")
             if k in merged),
            None,
        )
        return (
            _render_console(
                session,
                create_form=raw,
                create_errors=merged,
                alert="Fix the highlighted monitor fields.",
                focus_id=f"create-{first}" if first else "console-alert",
            ),
            400,
        )
    return (
        _render_console(
            session,
            create_form=raw,
            alert=merged.get("_form", "Conflict creating monitor."),
            focus_id="console-alert",
        ),
        code,
    )


@bp.post("/monitors/<monitor_id>/edit")
def edit_monitor(monitor_id):
    session, denied = _require_operator(check_csrf=True)
    if denied:
        return denied
    version, ver_err = _parse_int(request.form.get("version", ""), "Version")
    raw, payload, parse_errs = _parse_monitor_form(request.form)
    if ver_err:
        return (
            _render_console(
                session,
                alert="Missing or invalid monitor version.",
                focus_id="console-alert",
            ),
            400,
        )
    _, code, errs = patch_record(
        database(),
        monitor_id,
        version,
        payload,
        current_app.config["TARGET_KEYS"],
    )
    if code == 200:
        return redirect(url_for("admin.console", notice="updated"), code=303)
    if code == 404:
        return (
            _render_console(
                session, alert="Monitor not found.", focus_id="console-alert"
            ),
            404,
        )
    merged = errs | parse_errs
    if code == 400:
        first = next(
            (k for k in ("name", "target", "interval", "timeout")
             if k in merged),
            None,
        )
        return (
            _render_console(
                session,
                edit_id=monitor_id,
                edit_form=raw,
                edit_errors=merged,
                alert="Fix the highlighted monitor fields.",
                focus_id=(
                    f"edit-{monitor_id}-{first}" if first else "console-alert"
                ),
            ),
            400,
        )
    return (
        _render_console(
            session,
            alert=merged.get("_form", "Could not update monitor."),
            focus_id="console-alert",
        ),
        code,
    )


@bp.post("/monitors/<monitor_id>/action")
def action_monitor(monitor_id):
    session, denied = _require_operator(check_csrf=True)
    if denied:
        return denied
    version, ver_err = _parse_int(request.form.get("version", ""), "Version")
    action = request.form.get("action", "")
    if ver_err or action not in ("pause", "resume", "archive"):
        return (
            _render_console(
                session,
                alert="Invalid monitor action or version.",
                focus_id="console-alert",
            ),
            400,
        )
    _, code, errs = patch_record(
        database(),
        monitor_id,
        version,
        {"action": action},
        current_app.config["TARGET_KEYS"],
    )
    if code == 200:
        return redirect(url_for("admin.console", notice=action), code=303)
    return (
        _render_console(
            session,
            alert=errs.get("_form", "Action failed."),
            focus_id="console-alert",
        ),
        code,
    )


def register(app):
    if not app.config.get("OPERATOR_HASH") or app.config.get(
        "DISABLE_CONSOLE"
    ):
        return
    app.register_blueprint(bp)
