"""Ordered fold with a durable, replayable incident projection."""

from datetime import timedelta

from pymongo.errors import DuplicateKeyError

from .notifications import enqueue_incident


def advance(state, row):
    at = row["scheduled_at"]
    if "at" in state and at <= state["at"]:
        return state
    ok = row["ok"]
    contiguous = state.get("next") == at and state["epoch"] == row["epoch"]
    streak = state["streak"] + 1 if contiguous and state["ok"] == ok else 1
    first = state["first"] if streak > 1 else row["observed_at"]
    incident = state.get("open")
    observed = row["observed_at"]
    result = dict(
        at=at,
        observed=observed,
        ok=ok,
        epoch=row["epoch"],
        next=at + timedelta(seconds=row["interval"]),
        first=first,
        streak=streak,
        health="healthy" if ok else "suspect",
    )
    if not incident and not ok and streak == 3:
        incident = dict(
            _id=f"{row['monitor_id']}:{at.isoformat()}",
            monitor_id=row["monitor_id"],
            first_failure=first,
            detected=observed,
            resolved=None,
            events=[{"at": observed, "event": "opened"}],
        )
    if incident:
        incident = dict(incident, through=at)
        if ok and streak >= 2:
            incident.update(
                resolved=observed,
                duration_s=(
                    observed - incident["first_failure"]
                ).total_seconds(),
                events=incident["events"]
                + [dict(at=observed, event="resolved")],
            )
        else:
            if not ok:
                incident["last_error"] = row["reason"]
            result["open"] = incident
            result["health"] = "recovering" if ok else "down"
        result["pending"] = incident
    return result


def project(db, state):
    record = state["pending"]
    try:
        db.incidents.replace_one(
            {"_id": record["_id"], "through": {"$lte": record["through"]}},
            record,
            upsert=True,
        )
    except DuplicateKeyError:
        if not db.incidents.find_one(
            {"_id": record["_id"], "through": {"$gt": record["through"]}}
        ):
            raise
    enqueue_incident(db, record)
    db.progress.update_one(
        {"_id": state["_id"], "at": state["at"]},
        {"$unset": {"pending": ""}},
    )


def reconcile(db, mid):
    # A stale writer cannot regress either the checkpoint or incident.
    db.progress.update_one(
        {"_id": mid}, {"$setOnInsert": {"revision": 0}}, upsert=True
    )
    while True:
        state = db.progress.find_one({"_id": mid})
        if "pending" in state:
            project(db, state)
            continue
        query = {"monitor_id": mid}
        if "at" in state:
            query["scheduled_at"] = {"$gt": state["at"]}
        row = db.checks.find_one(query, sort=[("scheduled_at", 1)])
        if not row:
            return state
        new = advance(state, row)
        new["revision"] = state["revision"] + 1
        db.progress.replace_one(
            {"_id": mid, "revision": state["revision"]}, new
        )


def current(doc, state, stamp):
    same = state.get("epoch") == doc.get("epoch", 0)
    if not same or "observed" not in state:
        return "unknown", "no_data"
    age = stamp - state["observed"]
    stale = age > timedelta(seconds=2 * doc["interval"] + doc["timeout"])
    return state["health"], "stale" if stale else "fresh"
