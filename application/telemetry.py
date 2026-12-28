"""Allowlisted WSGI events. Never serialize raw request values."""
import json
import os
import re
from time import monotonic
from uuid import uuid4

from flask import g, request


def setup(app):
    version = os.getenv("APP_REVISION") or os.getenv(
        "VERCEL_GIT_COMMIT_SHA", "")
    if not re.fullmatch("[a-f0-9]{40}", version):
        version = "local"

    @app.before_request
    def begin():
        g.started = monotonic()
        g.request_id = uuid4().hex

    @app.after_request
    def emit(response):
        method = request.method
        event = dict(
            event="request", request_id=g.request_id,
            method=method if method in {"HEAD", "GET", "POST", "PATCH",
                                        "DELETE", "OPTIONS"} else "OTHER",
            route=request.url_rule.rule if request.url_rule else "unmatched",
            status=response.status_code, revision=version,
            execution_id=f"pid-{os.getpid()}",
            latency_ms=round((monotonic() - g.started) * 1000, 3),
            cause=getattr(g, "failure_class", None),
        )
        response.headers["X-Request-ID"] = g.request_id
        print(json.dumps(event), flush=True)
        return response


def alerts(*, heartbeat_age, interval, pending, failed_pings):
    """Evaluate a snapshot independently of alert delivery."""
    return {name for name, active in {
        "stale_collector": heartbeat_age > 2 * interval + 5,
        "backlog": pending >= 100,
        "database": failed_pings >= 3,
    }.items() if active}
