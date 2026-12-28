import json

from application.telemetry import alerts


def test_safe_wsgi_events(client, capsys):
    sentinel = "never-log-this"
    headers = {"Authorization": "Bearer " + sentinel,
               "X-Request-ID": sentinel, "X-Record-ID": sentinel}
    result = client.post("/user?q=" + sentinel, json={"name": sentinel},
                         headers=headers)
    assert result.status_code == 401
    client.get("/unknown/" + sentinel)
    log = capsys.readouterr().out
    assert sentinel not in log
    first, second = map(json.loads, log.splitlines())
    assert first["request_id"] == result.headers["X-Request-ID"]
    assert first["route"] == "/user" and second["route"] == "unmatched"
    assert first["latency_ms"] >= 0 and first["status"] == 401


def test_alert_boundaries():
    assert not alerts(heartbeat_age=125, interval=60, pending=99,
                      failed_pings=2)
    assert alerts(heartbeat_age=126, interval=60, pending=100,
                  failed_pings=3) == {"database", "stale_collector", "backlog"}
