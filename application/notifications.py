"""Durable notification outbox with deduplication and bounded retries."""

import json
import socket
from datetime import datetime, timedelta, timezone
from http.client import (
    BadStatusLine,
    HTTPConnection,
    HTTPException,
    HTTPSConnection,
    IncompleteRead,
    RemoteDisconnected,
)
from urllib.parse import urlsplit
from uuid import uuid4

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from .metrics import record_notification_failure

DEFAULT_CHANNELS = ("webhook",)
MAX_ATTEMPTS = 5
BASE_DELAY_S = 15
MAX_DELAY_S = 300
LEASE_S = 15


def clock():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _iso(stamp):
    return stamp.isoformat(timespec="seconds") + "Z" if stamp else None


def backoff_seconds(attempt):
    return min(BASE_DELAY_S * (2 ** max(0, attempt - 1)), MAX_DELAY_S)


def idempotency_key(doc):
    return f"{doc['incident_id']}:{doc['event']}:{doc['channel']}"


def enqueue_incident(db, record, channels=DEFAULT_CHANNELS, now=clock):
    stamp = now()
    for ev in record.get("events", ()):
        event = ev.get("event")
        if event not in ("opened", "resolved"):
            continue
        event_at = ev["at"]
        for channel in channels:
            key = {
                "incident_id": record["_id"],
                "event": event,
                "channel": channel,
            }
            doc = dict(
                key,
                id=uuid4().hex,
                monitor_id=record["monitor_id"],
                event_at=event_at,
                detected=record["detected"],
                resolved=record.get("resolved"),
                first_failure=record["first_failure"],
                status="pending",
                attempts=0,
                next_attempt=event_at,
                created_at=stamp,
                updated_at=stamp,
                last_error=None,
                uncertain=False,
            )
            try:
                db.notifications.update_one(
                    key, {"$setOnInsert": doc}, upsert=True
                )
            except DuplicateKeyError:
                pass


def payload(doc):
    return dict(
        notification_id=doc["id"],
        idempotency_key=idempotency_key(doc),
        incident_id=doc["incident_id"],
        monitor_id=doc["monitor_id"],
        event=doc["event"],
        channel=doc["channel"],
        event_at=_iso(doc["event_at"]),
        detected=_iso(doc["detected"]),
        resolved=_iso(doc.get("resolved")),
        first_failure=_iso(doc["first_failure"]),
    )


def http_sender(url, timeout=3.0):
    parsed = urlsplit(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Invalid notification receiver URL")
    conn_cls = HTTPSConnection if parsed.scheme == "https" else HTTPConnection
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    path = parsed.path or "/"
    if parsed.query:
        path = f"{path}?{parsed.query}"

    def send(body):
        raw = json.dumps(body).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Idempotency-Key": body["idempotency_key"],
            "Connection": "close",
        }
        client = conn_cls(parsed.hostname, port, timeout=timeout)
        sent = False
        try:
            client.connect()
            sent = True
            client.request("POST", path, body=raw, headers=headers)
            with client.getresponse() as response:
                status = response.status
                response.read(4096)
            if 200 <= status < 300:
                return "delivered", f"http_{status}"
            if status in (408, 429) or status >= 500:
                return "retry", f"http_{status}"
            return "permanent", f"http_{status}"
        except socket.gaierror:
            return "retry", "dns"
        except (RemoteDisconnected, IncompleteRead, BadStatusLine):
            return ("uncertain" if sent else "retry"), "incomplete_response"
        except TimeoutError:
            return ("uncertain" if sent else "retry"), "timeout"
        except (HTTPException, OSError):
            return ("uncertain" if sent else "retry"), "connection"
        finally:
            client.close()

    return send


def claim_one(db, stamp, channel=None):
    query = {
        "status": "pending",
        "next_attempt": {"$lte": stamp},
        "$or": [
            {"until": {"$lte": stamp}},
            {"until": {"$exists": False}},
        ],
    }
    if channel is not None:
        query["channel"] = channel
    return db.notifications.find_one_and_update(
        query,
        {
            "$set": {
                "lease": uuid4().hex,
                "until": stamp + timedelta(seconds=LEASE_S),
            }
        },
        sort=[("event_at", 1), ("next_attempt", 1), ("created_at", 1)],
        return_document=ReturnDocument.AFTER,
    )


def finish_one(db, doc, outcome, reason, stamp):
    attempts = doc["attempts"] + 1
    fields = {"attempts": attempts, "updated_at": stamp}
    if outcome == "delivered":
        fields.update(
            status="sent",
            delivered_at=stamp,
            next_attempt=None,
            last_error=None,
            uncertain=False,
        )
    elif outcome == "uncertain":
        fields.update(
            status="uncertain",
            uncertain=True,
            next_attempt=None,
            last_error=reason,
        )
    elif outcome == "permanent" or attempts >= MAX_ATTEMPTS:
        fields.update(
            status="dead",
            next_attempt=None,
            last_error=reason,
        )
    else:
        fields.update(
            status="pending",
            next_attempt=stamp + timedelta(seconds=backoff_seconds(attempts)),
            last_error=reason,
        )
    result = db.notifications.find_one_and_update(
        {
            "_id": doc["_id"],
            "lease": doc["lease"],
            "status": "pending",
        },
        {"$set": fields, "$unset": {"lease": "", "until": ""}},
        return_document=ReturnDocument.AFTER,
    )
    if result and outcome in ("retry", "permanent", "uncertain"):
        record_notification_failure(db, outcome)
    return result


def dispatch_pending(db, sender, now=clock, limit=20, channel=None):
    counts = {"sent": 0, "retry": 0, "uncertain": 0, "dead": 0}
    for _ in range(limit):
        stamp = now()
        doc = claim_one(db, stamp, channel=channel)
        if not doc:
            break
        try:
            outcome, reason = sender(payload(doc))
        except Exception as exc:
            outcome, reason = "retry", type(exc).__name__
        updated = finish_one(db, doc, outcome, reason, now())
        if updated:
            status = updated["status"]
            bucket = "retry" if status == "pending" else status
            counts[bucket] = counts.get(bucket, 0) + 1
    return counts


def queued_count(db):
    return db.notifications.count_documents({"status": "pending"})
