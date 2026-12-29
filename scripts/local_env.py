"""Create fresh local-only Compose credentials without overwriting files."""
import os
import secrets
from pathlib import Path


def _write_secret(path, value):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as stream:
        stream.write(value)


if __name__ == "__main__":
    metrics_token = secrets.token_hex(32)
    grafana_password = secrets.token_hex(24)
    descriptor = os.open(".env", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w") as stream:
        for key in ("MONGO_ROOT_PASSWORD", "APP_DB_PASSWORD", "LAB_API_TOKEN"):
            print(f"{key}={secrets.token_hex(32)}", file=stream)
        print(f"PULSEOPS_METRICS_TOKEN={metrics_token}", file=stream)

    Path("secrets").mkdir(mode=0o700, exist_ok=True)
    _write_secret("secrets/metrics.token", metrics_token)
    _write_secret("secrets/grafana.password", grafana_password)
