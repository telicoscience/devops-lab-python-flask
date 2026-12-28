"""Run only inside the disposable Compose CI project via stdin."""

import os
from datetime import timedelta
from multiprocessing import Process

from pymongo import MongoClient

from application.monitors import migrate
from application.worker import claim, clock, collect

uri = os.environ["MONGODB_URI"]
assert "@mongodb:27017/pulseops?" in uri
stamp = clock().replace(microsecond=0)


def compete(offset):
    with MongoClient(uri) as client:
        collect(
            client.pulseops,
            "ci-race",
            {"fake": True},
            lambda *_: ("ok", 200, 3),
            lambda: stamp + timedelta(seconds=offset),
        )


def abandon():
    with MongoClient(uri) as client:
        assert claim(client.pulseops, "ci-race", stamp)
        os._exit(17)


def race(offset):
    jobs = [Process(target=compete, args=(offset,)) for _ in range(2)]
    for job in jobs:
        job.start()
    for job in jobs:
        job.join(10)
        assert job.exitcode == 0


with MongoClient(uri) as client:
    db = client.pulseops
    migrate(db)
    key = {"id": "ci-race"}
    db.monitors.insert_one(
        dict(
            **key,
            state="active",
            target="fake",
            next_run=stamp,
            version=1,
            interval=60,
            timeout=2,
        )
    )
    crashed = Process(target=abandon)
    crashed.start()
    crashed.join(10)
    assert crashed.exitcode == 17
    race(16)
    check = {"monitor_id": "ci-race"}
    assert db.checks.count_documents(check) == 1
    db.monitors.update_one(key, {"$set": {"state": "paused"}})
    race(60)
    assert db.checks.count_documents(check) == 1
    db.monitors.update_one(key, {"$set": {"state": "active"}})
    race(61)
    assert db.checks.count_documents(check) == 2
    print("Worker race, restart and pause verified")
