"""Half-open UTC windows, nearest-rank successful latency."""

from datetime import datetime, timedelta, timezone
from math import ceil

PERIODS = {"24h": timedelta(days=1), "7d": timedelta(days=7)}


def parse(value):
    t = datetime.fromisoformat(value)
    if t.tzinfo is None:
        raise ValueError
    return t.astimezone(timezone.utc).replace(tzinfo=None)


def expected(doc, start, end):
    count = 0
    for era in doc.get(
        "schedule", [dict(start=doc["created"], interval=doc["interval"])]
    ):
        origin = era["start"]
        step = timedelta(seconds=era["interval"])
        until = min(end, era.get("end", end))
        count += max(
            0,
            ceil((until - origin) / step)
            - max(0, ceil((start - origin) / step)),
        )
    return count


def window(mid, key, start, end):
    return {"monitor_id": mid, key: {"$gte": start, "$lt": end}}


def summary(db, doc, start, end):
    planned = expected(doc, start, end)
    times = []
    total = 0
    query = window(doc["id"], "scheduled_at", start, end)
    for row in db.checks.find(query, {"ok": 1, "duration_ms": 1}):
        total += 1
        if row["ok"]:
            times.append(row["duration_ms"])
    times.sort()
    n = len(times)
    return dict(
        successes=n,
        observed=total,
        expected=planned,
        availability=n / total if total else None,
        coverage=total / planned if planned else None,
        latency_count=n,
        p95_ms=times[ceil(0.95 * n) - 1] if n else None,
    )


def page(db, mid, kind, start, end, before=None):
    table, key = (
        (db.checks, "scheduled_at")
        if kind == "checks"
        else (db.incidents, "detected")
    )
    query = window(mid, key, start, min(before, end) if before else end)
    records = list(
        table.find(query, {"_id": 0, "monitor_id": 0})
        .sort(key, -1)
        .limit(51)
    )
    cursor = (
        records[49][key].isoformat() + "Z" if len(records) > 50 else None
    )
    return dict(items=records[:50], before=cursor)
