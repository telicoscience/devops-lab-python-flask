"""Create fresh local-only Compose credentials without overwriting a file."""
import os
import secrets

if __name__ == "__main__":
    descriptor = os.open(".env", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w") as stream:
        for key in ("MONGO_ROOT_PASSWORD", "APP_DB_PASSWORD", "LAB_API_TOKEN"):
            print(f"{key}={secrets.token_hex(32)}", file=stream)
