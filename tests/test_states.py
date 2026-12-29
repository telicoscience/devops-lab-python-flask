from datetime import timedelta

from mongoengine.connection import get_db

from application.worker import clock


def test_states(client):
    db = get_db()
    t = clock()
    db.monitors.insert_one(dict(id="a", state="active", public=True,
                                name="Lab", created=t-timedelta(seconds=30),
                                interval=60, timeout=5))

    def page():
        return client.get("/status").get_data(as_text=True)

    html = page()
    assert "Waiting for the first" in html
    assert "No data" in html and "0.0%" in html
    db.progress.insert_one(dict(_id="a", epoch=0, observed=t,
                                health="suspect"))
    assert "Waiting for confirmation" in page()
    db.incidents.insert_one(dict(monitor_id="a", first_failure=t,
                                 detected=t, resolved=None))
    db.progress.update_one({}, {"$set": {"health": "down"}})
    assert "Still open" in page()
    db.monitors.update_one({}, {"$set": {"state": "paused"}})
    assert "Checks are suspended" in page() and "Still open" in page()
    db.monitors.update_one({}, {"$set": {"state": "active"}})
    db.progress.update_one({}, {"$set": {"health": "recovering"}})
    assert "Waiting for a second" in page()
    db.incidents.update_one({}, {"$set": {"resolved": t}})
    db.progress.update_one({}, {"$set": {"health": "healthy"}})
    assert "Recovered" in page()
