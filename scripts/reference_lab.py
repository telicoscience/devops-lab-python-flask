"""Run only as python -m scripts.reference_lab with dev requirements."""
import os
from datetime import timedelta
from time import monotonic

from mongoengine.connection import get_db

from application import create_app, monitors, worker
from conftest import MockConfig

TARGETS = {"flask": "Flask API", "storage": "MongoDB readiness"}
PATHS = {"flask": "/health/live", "storage": "/health/ready"}


class Local(MockConfig):
    REFERENCE_LAB = True
    TARGET_KEYS = set(TARGETS)


def setup(db, start):
    monitors.migrate(db)
    for key, name in TARGETS.items():
        if db.monitors.find_one({"target": key}):
            continue
        doc, code, _ = monitors.create_record(
            db, dict(target=key, name=name, public=True), TARGETS)
        assert code == 201
        db.monitors.update_one({"id": doc["id"]}, {"$set": {
            "created": start, "next_run": start,
            "schedule": [{"start": start, "interval": 60}]}})


def observe(client, key):
    """Use the real Flask handlers in-process, never a caller-selected URL."""
    start = monotonic()
    response = client.get(PATHS[key])
    code = response.status_code
    return ("ok" if code == 200 else "http", code,
            round((monotonic() - start) * 1000, 2))


def sample(db, stamp, run):
    for key in TARGETS:
        mid = db.monitors.find_one({"target": key})["id"]
        worker.collect(db, mid, PATHS, lambda _, timeout: run(key),
                       lambda: stamp)


def main():
    if any(k.startswith(("MONGODB_", "PULSEOPS_", "LAB_API_"))
           for k in os.environ):
        raise SystemExit("Use a clean shell without hosted settings")
    app = create_app(Local)
    client = app.test_client()
    db = get_db()
    start = worker.clock().replace(microsecond=0) - timedelta(seconds=380)
    setup(db, start)
    for index in range(7):
        def run(key):
            if key == "storage" and 1 <= index <= 4:
                return "http", 503, 10
            return observe(client, key)
        sample(db, start + timedelta(minutes=index), run)
    print("Isolated reference snapshot at http://127.0.0.1:5080/status")
    app.run(host="127.0.0.1", port=5080, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()
