"""Separate scheduler. Use naive UTC internally, matching PyMongo reads."""

import argparse
import os
import signal
import socket
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Event
from uuid import uuid4

from pymongo import MongoClient, ReturnDocument
from pymongo.errors import PyMongoError

from .monitors import migrate
from .incidents import reconcile
from .metrics import record_heartbeat, record_probe
from .notifications import dispatch_pending, http_sender
from .probes import catalog, probe


def clock():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def flush(db, doc):
    sample = doc.get("pending")
    if sample:
        key = {
            "monitor_id": doc["id"],
            "scheduled_at": sample["scheduled_at"],
        }
        db.checks.update_one(key, {"$setOnInsert": sample}, upsert=True)
        reconcile(db, doc["id"])
        db.monitors.update_one(
            {"id": doc["id"], "pending.scheduled_at": key["scheduled_at"]},
            {"$unset": {"pending": ""}},
        )


def claim(db, mid, stamp):
    return db.monitors.find_one_and_update(
        {
            "id": mid,
            "state": "active",
            "next_run": {"$lte": stamp},
            "pending": {"$exists": False},
            "$or": [
                {"until": {"$lte": stamp}},
                {"until": {"$exists": False}},
            ],
        },
        {
            "$set": {
                "lease": uuid4().hex,
                "until": stamp + timedelta(seconds=15),
            }
        },
        return_document=ReturnDocument.AFTER,
    )


def finish(db, doc, scheduled, result, stamp):
    # Commit schedule and a durable sample together before copying to history.
    fields = {"next_run": scheduled + timedelta(seconds=doc["interval"])}
    if result:
        reason, status, ms = result
        fields["pending"] = dict(
            monitor_id=doc["id"],
            scheduled_at=scheduled,
            observed_at=stamp,
            ok=reason == "ok",
            reason=reason,
            status=status,
            duration_ms=ms,
            interval=doc["interval"],
            epoch=doc.get("epoch", 0),
        )
    saved = db.monitors.find_one_and_update(
        {
            "id": doc["id"],
            "lease": doc["lease"],
            "until": {"$gt": stamp},
            "version": doc["version"],
            "state": "active",
        },
        {"$set": fields, "$unset": {"lease": "", "until": ""}},
        return_document=ReturnDocument.AFTER,
    )
    if saved:
        if result:
            reason, _, ms = result
            record_probe(db, reason, ms)
        flush(db, saved)
    return bool(saved)


def collect(db, mid, entries, run=probe, now=clock):
    original = db.monitors.find_one({"id": mid})
    flush(db, original)
    stamp = now()
    doc = claim(db, mid, stamp)
    if not doc:
        return
    step = timedelta(seconds=doc["interval"])
    due = doc["next_run"]
    window = due + ((stamp - due) // step) * step
    entry = entries.get(doc["target"])
    result = run(entry, doc["timeout"]) if entry else None
    finish(db, doc, window, result, now())


def tick(db, entries, run=probe, now=clock, notify=None,
         dispatch_enabled=True, worker_id=None):
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = [
            pool.submit(collect, db, row["id"], entries, run, now)
            for row in db.monitors.find(
                {
                    "$or": [
                        {"state": "active"},
                        {"pending": {"$exists": True}},
                    ]
                },
                {"id": 1},
            )
        ]
        for job in jobs:
            job.result()
    wid = worker_id or os.getenv("PULSEOPS_WORKER_ID") or socket.gethostname()
    record_heartbeat(db, wid, now())
    if notify and dispatch_enabled:
        try:
            dispatch_pending(db, notify, now=now)
        except Exception:
            print("Notification dispatch failed", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    entries = catalog(os.environ["PULSEOPS_CATALOG"])
    disabled = os.getenv("PULSEOPS_NOTIFY_DISABLED") == "1"
    notify_url = os.getenv("PULSEOPS_NOTIFY_URL")
    sender = http_sender(notify_url) if (notify_url and not disabled) else None
    stop = Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    with MongoClient(os.environ["MONGODB_URI"], timeoutMS=4000) as client:
        db = client.get_default_database()
        migrate(db)
        while not stop.is_set():
            try:
                tick(
                    db,
                    entries,
                    notify=sender,
                    dispatch_enabled=not disabled,
                )
            except PyMongoError:
                if args.once:
                    raise SystemExit("Database unavailable")
                print("Collector database unavailable", flush=True)
            if args.once or stop.wait(1):
                break


if __name__ == "__main__":
    main()
