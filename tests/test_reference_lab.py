from datetime import timedelta

import mongomock

from application import create_app, worker
from application.incidents import current
from scripts.reference_lab import Local, observe, sample, setup


def test_reference():
    client = create_app(Local).test_client()
    db = mongomock.MongoClient().observer
    start = worker.clock().replace(microsecond=0)
    for _ in range(2):
        setup(db, start)
    assert db.monitors.count_documents({}) == 2
    for i in range(7):
        def read(key):
            if key == "storage" and 1 <= i <= 4:
                return "http", 503, 15
            return observe(client, key)
        stamp = start + timedelta(minutes=i)
        sample(db, stamp, read)
        sample(db, stamp, read)
    assert db.checks.count_documents({}) == 14
    assert db.incidents.count_documents({}) == 1
    assert db.incidents.find_one()["resolved"]
    doc = db.monitors.find_one({"target": "flask"})
    state = db.progress.find_one({"_id": doc["id"]})
    later = stamp + timedelta(minutes=4)
    assert current(doc, state, later) == ("healthy", "stale")
    assert db.incidents.count_documents({"resolved": None}) == 0
    for i in range(3):
        sample(db, later + timedelta(minutes=i),
               lambda _: ("connection", None, 10))
    assert db.incidents.count_documents({"resolved": None}) == 2
