"""Assert exact public probe contracts against the disposable stack."""
import json
import os
import sys
import time
from urllib.error import HTTPError
from urllib.request import urlopen


def probe(path):
    port = int(os.environ["API_PORT"])
    start = time.monotonic()
    try:
        response = urlopen(f"http://127.0.0.1:{port}/health/{path}", timeout=5)
    except HTTPError as error:
        response = error
    with response:
        data = json.load(response)
        seconds = time.monotonic() - start
        print(f"probe {path} HTTP {response.status} {seconds:.3f}s")
        if seconds > 5 or "no-store" not in response.headers["Cache-Control"]:
            raise RuntimeError("Probe budget or cache contract violated")
        return response.status, data


def check(down):
    expected = (503, {"status": "unavailable"}) if down else (
        200, {"status": "ready"})
    deadline = time.monotonic() + 45
    while True:
        if probe("live") != (200, {"status": "ok"}):
            raise RuntimeError("Process stopped responding")
        actual = probe("ready")
        if actual == expected:
            return
        if down or actual != (503, {"status": "unavailable"}) or (
                time.monotonic() >= deadline):
            raise RuntimeError("Unexpected readiness response")
        time.sleep(1)


if __name__ == "__main__":
    check(sys.argv[1] == "down")
