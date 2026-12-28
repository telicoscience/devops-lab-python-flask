import socket
import ssl
import time
from datetime import datetime, timedelta
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import mongomock
import pytest

from application import probes, worker
from application.monitors import migrate


def test_local_only():
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.path)
            if self.path == "/slow":
                time.sleep(0.3)
                return
            self.send_response(302 if self.path == "/redirect" else 200)
            self.send_header("Location", "/trap")
            self.end_headers()
            if self.path == "/large":
                self.wfile.write(b"x" * 66000)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        Thread(target=server.serve_forever, daemon=True).start()

        def run(path):
            client = HTTPConnection(*server.server_address, timeout=0.15)
            return probes.request_once(client, path)[0]

        try:
            assert run("/") == "ok"
            assert run("/redirect") == "redirect"
            assert "/trap" not in seen
            assert run("/large") == "oversize"
            assert run("/slow") == "timeout"
        finally:
            server.shutdown()
    assert run("/") == "connection"


@pytest.mark.parametrize(
    "address",
    ["127.0.0.1", "169.254.169.254", "10.0.0.1", "::1", "224.0.0.1"],
)
def test_private(address):
    with pytest.raises(ValueError):
        probes.destination(["fixture.example", address, "/health/live"])


def test_pin(monkeypatch):
    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *_: [(0, 0, 0, 0, ("127.0.0.1", 443))]
    )
    with pytest.raises(ValueError):
        probes.Pinned("fixture.example", "8.8.8.8", 1).connect()
    for exc, reason in [(socket.gaierror, "dns"), (ssl.SSLError, "tls")]:

        def fail(*args):
            raise exc()

        monkeypatch.setattr(socket, "getaddrinfo", fail)
        client = probes.Pinned("fixture.example", "8.8.8.8", 1)
        assert probes.request_once(client, "/")[0] == reason


def test_fencing():
    db = mongomock.MongoClient().test
    migrate(db)
    t = datetime(2026, 1, 1)
    db.monitors.insert_one(
        dict(id="a", state="active", version=1, next_run=t, interval=60)
    )
    old = worker.claim(db, "a", t)
    assert not worker.claim(db, "a", t)
    later = t + timedelta(seconds=16)
    new = worker.claim(db, "a", later)
    result = ("ok", 200, 4)
    assert not worker.finish(db, old, t, result, later)
    assert worker.finish(db, new, t, result, later)
    assert db.checks.count_documents({}) == 1
    assert not worker.claim(db, "a", later)
