# Run the disposable Flask and MongoDB lab

Use Docker Compose v2 with `up --wait`, Python 3.12 and synthetic data. Work from the repository root. Use a clean shell without exported lab credentials, which would override the local file.

## First initialization

```bash
python scripts/local_env.py
docker compose up -d --build --wait --wait-timeout 150
docker compose ps
curl -fsS http://127.0.0.1:5000/health/ready
docker compose exec -T api id -u
```

The generator creates a private, ignored .env file once. Keep it with the volume. Never paste its contents or expanded Compose configuration into a ticket. Set API_PORT in the shell if port 5000 is occupied. Only the HTTP port is published, on loopback. Gunicorn listens on port 5000 inside the image as UID 10001. The image contains application sources and runtime dependencies. The API has no mounts.

MongoDB initializes its named data volume on the first start. Its read-only bootstrap script creates pulseops_app with readWrite only on pulseops. The API receives that account's connection string and its bearer token. The bootstrap password stays on the database service. Credentials generated here are hexadecimal to keep the URI valid.

## Stop and restart without losing records

```bash
docker compose down
docker compose up -d --wait --wait-timeout 150
```

The named volume survives. Bootstrap scripts do not rerun on an existing database. Changing the password in .env alone will not rotate the stored password.

## Diagnose startup

Check `docker compose ps -a` and inspect recent MongoDB logs locally with `docker compose logs --tail 30 mongodb`. Keep raw logs private. The database health check waits for an authenticated connection on the Compose network. A fresh volume can take several checks. If authentication continues to fail, confirm that the volume belongs to the same project and recover its original credentials. A healthy process with unavailable storage returns 200 on /health/live and 503 on /health/ready. Keep sensitive data out of URLs and disable header and body logging in any reverse proxy.

## Automated integration and reset

Run `bash scripts/integration.sh` with Bash, OpenSSL, Docker and Python. It generates credentials, uses a random project and port, verifies the image user and absence of mounts, rejects a bad database login, creates a synthetic record and retrieves its opaque ID after recreating both containers. It removes only the test project's volumes on exit. Do not use real records.

**Destructive reset for a disposable manual lab only.** Check the selected Compose project and back up anything required. The following command deletes that project's data volume. Skip this step for a normal restart.

```bash
docker compose down --volumes
```

## Client migration

The legacy collection has no verified ownership metadata. It stays untouched and is inaccessible through the new endpoints. No automatic backfill or ownership assignment runs. New synthetic records use owned_lab_records. Each token slot represents a distinct fixed owner. Rotation within a slot preserves that owner's records. Never reassign a slot to another party. Use separate deployments if more than two operators need independent access.

## Failure drill · #9

Run `bash scripts/integration.sh` in a disposable Docker project. The first check expects 200/200 for live/ready. The script stops MongoDB only and requires 200/503 with an exact redacted JSON body. It restarts MongoDB and expects 200/200, the same API start timestamp and the original synthetic record before testing full container recreation.

The driver uses a 2 s connect timeout, 2.5 s server selection and a 3 s operation budget. The local HTTP client allows 5 s for response overhead. Compose checks both endpoints every 5 s with a maximum of 12 consecutive failures before marking the API unhealthy. The recovery loop checks once per second between attempts for up to 45 s plus the last request. Never restart a healthy web process solely because its dependency is down. CI prints elapsed times for each probe.
