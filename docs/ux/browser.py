"""Optional isolated Chromium acceptance test. Run from the repository root."""
import os
import secrets
from threading import Thread

from mongoengine.connection import disconnect, get_db
from playwright.sync_api import sync_playwright
from werkzeug.security import generate_password_hash
from werkzeug.serving import make_server

from application import create_app, worker
from conftest import MockConfig


def journey(browser, width, zoom):
    password = secrets.token_hex(20)

    class Fixture(MockConfig):
        OPERATOR_HASH = generate_password_hash(password)
        TARGET_KEYS = {"web"}

    app = create_app(Fixture)
    server = make_server("127.0.0.1", 0, app)
    Thread(target=server.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{server.server_port}"
    page = browser.new_page(viewport={"width": width, "height": 780})
    page.set_default_timeout(4000)
    page.add_init_script(f"addEventListener('DOMContentLoaded', () => document.body.style.zoom='{zoom}')")
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def fit():
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), page.url

    def enter(selector):
        page.locator(selector).press("Enter")
        page.wait_for_load_state()
        fit()

    def submit(label):
        with page.expect_navigation():
            page.get_by_text(label, exact=True).press("Enter")
        fit()

    try:
        page.goto(origin)
        page.keyboard.press("Tab")
        assert page.locator(".skip").evaluate("e => e === document.activeElement")
        fit()
        enter('nav a[href="/demo"]')
        requests = []
        page.on("request", lambda req: requests.append(req.url))
        enter("#btn-play")
        enter("#btn-pause")
        enter("#btn-reset")
        for step in range(1, 8):
            enter("#btn-step")
            assert f"Step {step} of 7" in page.inner_text("#replay-status")
            if step in (4, 7):
                state = "open" if step == 4 else "resolved"
                assert state in page.inner_text("#demo-incidents").lower()
        assert [page.inner_text("#demo-" + key) for key in
                ("availability", "coverage", "p95")] == ["42.9%", "100.0%", "164 ms"]
        assert not requests
        enter('nav a[href="/status"]')
        assert "No public services yet" in page.inner_text("main")
        page.goto(origin + "/admin")
        page.fill("input[type=password]", password)
        page.keyboard.press("Enter")
        page.wait_for_url("**/admin")
        assert not page.is_checked("#create-public")
        page.fill("#create-name", "Fixture API")
        page.press("#create-public", "Space")
        assert "Public alias: Fixture API" in page.inner_text("main")
        submit("Create monitor")
        assert "Waiting for the first check" in page.inner_text("main")
        db = get_db()
        mid = db.monitors.find_one({"state": "active"})["id"]
        worker.collect(db, mid, {"web": "fixture"}, lambda *_: ("ok", 200, 12))
        page.reload()
        assert "History retained: 1 checks" in page.inner_text("main")
        page.goto(origin + "/status")
        assert "Fixture API" in page.inner_text("main")
        fit()
        page.goto(origin + "/admin")
        enter('summary:text-is("Edit Fixture API")')
        submit("Save changes")
        submit("Pause Fixture API")
        submit("Resume Fixture API")
        enter('summary:text-is("Archive Fixture API")')
        submit("Cancel")
        enter('summary:text-is("Archive Fixture API")')
        submit("Confirm archive")
        assert db.monitors.find_one({"id": mid})["state"] == "archived"
        assert db.checks.count_documents({"monitor_id": mid}) == 1
        page.goto(origin + "/status")
        assert "Fixture API" not in page.inner_text("main")
        assert not errors, errors
        print("PASS", width, zoom)
    finally:
        page.close()
        server.shutdown()
        server.server_close()
        disconnect()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"),
                                     args=["--disable-gpu"])
        for width, zoom in [(320, 1), (360, 1), (1366, 1), (1366, 2)]:
            journey(browser, width, zoom)
        browser.close()
