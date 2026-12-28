"""Run as python -m scripts.workload against an in-process synthetic app."""
import contextlib
import io
import json
import math
import time
from unittest.mock import patch

from pymongo.errors import ServerSelectionTimeoutError

from application import create_app
from conftest import MockConfig

client = create_app(MockConfig).test_client()
events = io.StringIO()
with contextlib.redirect_stdout(events):
    start = time.perf_counter()
    for i in range(200):
        if i % 20 == 0:
            with patch("application.get_connection",
                       side_effect=ServerSelectionTimeoutError("fixture")):
                client.get("/health/ready")
        else:
            client.get("/health/ready")
    elapsed = time.perf_counter() - start

rows = [json.loads(line) for line in events.getvalue().splitlines()]
values = sorted(r["latency_ms"] for r in rows)
assert len(rows) == 200 and sum(r["status"] >= 500 for r in rows) == 10
print(rows[0])
print("req/s", round(200 / elapsed, 1), "5xx", "10/200",
      "p95 ms", values[math.ceil(len(rows) * .95) - 1])
