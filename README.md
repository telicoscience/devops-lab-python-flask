# PulseOps · HTTP service monitoring

PulseOps helps small teams tell a service outage from a gap in monitoring. It checks approved HTTPS targets, tracks incidents and reports how much of the scheduled time was actually observed.

**[Try the synthetic incident](https://rest-api-flask-psi.vercel.app/demo)** · [Live status](https://rest-api-flask-psi.vercel.app/status) · [Public JSON](https://rest-api-flask-psi.vercel.app/api/v1/public/status)

### Follow one incident in seven checks

Open the demo without signing in. Press **Play** or use **Next step** to inspect each check. **Pause** freezes the replay and **Reset** returns to the beginning.

| Check | What the simulated checkout does | What to look for |
| --- | --- | --- |
| 1 | Responds successfully | A healthy baseline |
| 2–3 | Times out twice | Suspected failure, no incident yet |
| 4–5 | Times out twice more | Check 4 opens one incident on the third consecutive failure. Check 5 keeps it open. |
| 6–7 | Responds twice | Check 6 starts recovery. Check 7 resolves the incident. |

**Why 42.9% availability and 100% coverage?** Only 3 of 7 checks succeeded, but all 7 scheduled windows produced an observation. A timeout counts as an observation. The simulated p95 is **164 ms** across the three successful responses. The incident lasts 300 seconds from first failure to confirmed recovery.

Flask prepares the [synthetic sequence](application/demo.py) with the [incident rules](application/incidents.py). Playback runs in the browser without probes, database writes or real alerts. The live dashboard reads published monitors separately. An empty list means no services are visible and gives no evidence of uptime.

### Check the hosted API

No credentials are needed for these two probes. Neither proves that the separate collector is running.

| Check | What a successful response tells you |
| --- | --- |
| [Process health](https://rest-api-flask-psi.vercel.app/health/live) | Flask handled the request. The check works independently of MongoDB. |
| [Database readiness](https://rest-api-flask-psi.vercel.app/health/ready) | MongoDB answered a ping. Verifying write access and persistence requires a separate test. |

[Eight-sprint roadmap](docs/roadmap.md) · [Architecture decisions](docs/adr/0001-pulseops.md) · [Run locally](#run-the-demo-locally) · [Tests](#run-the-tests) · [Baseline](docs/baseline.md) · [Engineering log](docs_build-log.md) · [Issue tracker](https://github.com/telicoscience/devops-lab-python-flask/issues/1)

## Run the demo locally

Use Git, Python 3.12 and a POSIX shell. Start in a clean directory without production environment variables. The replay needs only the [runtime dependencies](requirements.txt). You can leave Docker, MongoDB and all operator settings off.

```bash
git clone https://github.com/telicoscience/devops-lab-python-flask.git
cd devops-lab-python-flask
python3.12 -m venv ../pulseops-env
. ../pulseops-env/bin/activate
python -m pip install -r requirements.txt
python -m pip check
python -m flask --app wsgi run --host 127.0.0.1 --port 5000
```

Open [the local replay](http://127.0.0.1:5000/demo). You should see **Synthetic demo** and playback controls. Press **Next step** for the first successful check. If port 5000 is busy, use `--port 5050` and change the URL to match. Stop Flask with **Ctrl+C** before using Compose on the same port.

In a second terminal, check what works without a database:

```bash
curl -i http://127.0.0.1:5000/health/live
curl -i http://127.0.0.1:5000/health/ready
```

Expect **200** for liveness. With MongoDB unconfigured, readiness and live status return **503**. The synthetic replay works independently.

### Choose a larger lab

Use Docker Compose v2 for these optional paths. Follow the linked setup before starting each profile. Generate local credentials once, keep them private and retain them with the database volume.

| Guide | What starts | How to stop |
| --- | --- | --- |
| [Local stack](docs/local-stack.md) | Gunicorn API and MongoDB on an internal network | `docker compose down` keeps the named volume |
| [Collection](docs/collection.md) | The same stack plus separate collector processes with the collect profile. Configure approved targets first. | `docker compose --profile collect down` |
| [Observability](docs/observability.md) | With both profiles, the stack includes workers, Prometheus and Grafana on loopback | `docker compose --profile collect --profile observability down` |

## Run the tests

From the repository root with the virtual environment above active, install [development dependencies](requirements-dev.txt). Make is required for the lint and test target. Unit tests use synthetic fixtures and mongomock. The [container integration test](docs/local-stack.md#automated-integration-and-reset) uses disposable MongoDB.

```bash
python -m pip install -r requirements-dev.txt
python -m pip check
make test
python -m pytest -q tests --reverse
python -m pytest -q tests/test_application.py::TestApplication::test_get_user
```

[make test](makefile) runs Flake8 and the normal suite. The reversed run helps catch dependencies on test order. The last command checks that the legacy lookup works alone.

## Operator API and console

[Setup and access policy](docs/adr/0002-monitor-storage.md) · [OpenAPI](docs/openapi.yaml) · [Incident reports](docs/reports.md) · [Notifications](docs/notifications.md)

An opt-in API and server-rendered operator console (`/admin`) support authenticated monitor creation, editing, pause, resume and archive with CSRF protection, field-level server validation and retained history. Set `PULSEOPS_DISABLE_CONSOLE=1` to disable console routes while keeping the operator API. The [separate collector](docs/collection.md) and [notification outbox](docs/notifications.md) are opt-in. Set `public=true` only after reviewing the monitor name as a public alias.

## Read-only status

[Live service status](https://rest-api-flask-psi.vercel.app/status) · [Public JSON](https://rest-api-flask-psi.vercel.app/api/v1/public/status)

The Vercel web process serves requests. A separate worker or external scheduler must own continuous collection.

After [starting the local stack](docs/local-stack.md), open [Service status](http://127.0.0.1:5000/status) or the [public JSON projection](http://127.0.0.1:5000/api/v1/public/status). These links use the default local port. Only public, active or paused monitors appear. A missing worker catalog entry can leave a visible monitor without new samples. A database outage returns 503. The dashboard never starts a probe.

The last 24 hours include up to 24 recent latency samples and ten recent or open incidents per published monitor. Expand the table with Tab and Enter. Check the UTC timestamp and coverage before interpreting availability. A paused service can still have an open incident. A stale observation describes the past.

Browsers requesting HTML at / receive navigation. JSON, wildcard and unspecified Accept retain the original greeting. Responses vary by Accept and prevent caching. Remove public visibility to withdraw a service. Roll back the web revision to remove both routes.

## Monitoring workflow

An operator selects an approved service. A separate worker checks it on a schedule and records each observation. The public status page shows latency, availability, collection coverage and incident history.

For example, if a worker misses five checks, the dashboard should show a gap. If the worker runs and observes three consecutive failures, it should open an incident. That distinction keeps missing data from looking like a service outage.

```mermaid
flowchart TD
    A[Operator] --> B[Flask API]
    B --> C[(MongoDB)]
    D[Scheduled worker] --> E[Approved HTTP targets]
    D -->|Checks and incidents| C
    C --> F[Public status projection]
    F --> G[Read-only dashboard]
    H[Synthetic fixture] --> I[Browser replay]
```

See [the automated journeys](tests/test_journeys.py) for the visitor, operator and notification flows. Set `PULSEOPS_DISABLE_DEMO=1` to hide the replay while retaining `/status`.

## Current Python DevOps Lab

| Application | Data | Quality | Delivery configuration |
| --- | --- | --- | --- |
| Python · Flask-RESTful | MongoDB · MongoEngine | pytest · mongomock · Flake8 | Docker · Compose · GitHub Actions · ECR · ECS Fargate |

## Three places to inspect

| Engineering question | Where to look | What the code reveals |
| --- | --- | --- |
| What does a passing test prove? | [Application factory](application/__init__.py) and [tests](tests/test_application.py) | The test client talks to an in-memory database. Each lookup test seeds its own record and connections are cleared between cases. |
| What changes inside a container? | [Dockerfile](Dockerfile) and [Compose](docker-compose.yml) | Gunicorn runs as UID 10001 on port 5000 without source mounts. [Run the MongoDB integration test](docs/local-stack.md). |
| What reaches AWS? | [Workflow](.github/workflows/main.yml) and [task definition](ecs-taskdef.json) | The workflow describes OIDC, image publication and an ECS rollout. The configured ports disagree. |

## Test the live Vercel deployment

The [Vercel deployment](https://rest-api-flask-psi.vercel.app/) serves the public probes below. Readiness and authorized record requests can initiate database connections.

```bash
BASE_URL="https://rest-api-flask-psi.vercel.app"
```

### 1. Public greeting (no authentication required)

```bash
curl -i "$BASE_URL/"
```

Expected: `HTTP 200` with `"Olá mundo"`. This proves Vercel routing and Flask startup even when MongoDB is unreachable, but it does **not** prove database readiness.

### 2. Public liveness probe (process-only)

```bash
curl -i "$BASE_URL/health/live"
```

Expected: `HTTP 200` with `{"status": "ok"}`. This is a process-only check confirming the Flask app responds even if MongoDB is unreachable.

### 3. Public readiness probe (real MongoDB ping)

```bash
curl -i "$BASE_URL/health/ready"
```

Expected: `HTTP 200` with `{"status": "ready"}`, proving a real MongoDB Atlas ping succeeded without exposing personal data, or `HTTP 503` with `{"status": "unavailable"}` when the database is unreachable or unconfigured.

### 4. Protected records without authorization

```bash
curl -i "$BASE_URL/users"
```

Expected: `HTTP 401` (`{"message": "Unauthorized"}`) when `LAB_API_TOKEN` and MongoDB settings are configured in Vercel Production, or `HTTP 503` (`{"message": "Record API is not configured."}`) when hosted credentials are not yet configured.

### 5. Invalid bearer token

```bash
curl -i -H "Authorization: Bearer invalid-token" "$BASE_URL/users"
```

Expected: `HTTP 401` when configured (or `503` if unconfigured). No records are exposed.

### 6. Authorized check (maintainers with `LAB_API_TOKEN`)

```bash
curl -i -H "Authorization: Bearer $LAB_API_TOKEN" "$BASE_URL/users"
```

Expected: `HTTP 200` with a JSON array when MongoDB Atlas is reachable, or `HTTP 503` (`{"message": "Database unavailable."}`) if the database is unreachable or paused, while `GET /` continues returning `200`.

> Never submit real CPF numbers or personal data to the hosted demo. Use synthetic fixtures in the local test suite below for write tests.

## Vercel entry point

[vercel.json](vercel.json) routes requests to the module-level Flask app in [wsgi.py](wsgi.py). This integration runs separately from GitHub Actions. The public greeting at `GET /` can run without MongoDB and does not prove database readiness.

Preview deployments with `VERCEL_ENV=preview` disable database access and return 503 for readiness and record operations. Keep secrets out of preview settings.

Hosted record endpoints require `LAB_API_TOKEN` and a database configuration. Use the hosting platform's secret settings. Supply `MONGODB_URI` with a database name or set `MONGODB_USER`, `MONGODB_PASSWORD`, `MONGODB_HOST` and `MONGODB_DB` for Atlas. Never commit credentials. Redeploy after updating settings.

Send `Authorization: Bearer <token>` from a trusted client. Missing service configuration returns 503. Once configured, missing or incorrect authorization returns 401. The primary token belongs to one owner. Optional LAB_SECONDARY_TOKEN identifies a second owner and must be distinct. Tests use synthetic tokens. Compose requires database settings and a token at startup. Preview mode deliberately disables record access.

## HTTP contract

Use synthetic inputs only. Record routes require a bearer token. Never put record IDs, credentials or personal fields in a URL.

| Method and route | Behavior |
| --- | --- |
| `GET /` | Greeting independent of storage |
| `GET /health/live` | Process check, 200 |
| `GET /health/ready` | MongoDB ping, 200 or 503 |
| `POST /user` | Send JSON strings first_name, last_name, cpf, email and birth_date (YYYY-MM-DD). Returns 201 and an opaque id, 400 on invalid input or 409 for a duplicate CPF within one owner |
| `GET /users` | Array of objects containing only the caller's record IDs |
| `GET /user/lookup` | Supply X-Record-ID as a header. Returns 200 and the id, 400 on malformed input or 404 for missing and foreign records |

**Breaking change** — The CPF lookup route was removed. Use the 32-character opaque id from creation. Legacy records remain isolated. Read the [migration and storage notes](docs/local-stack.md#client-migration).

## Delivery path

```mermaid
flowchart LR
    A[Manual dispatch on main] --> B[Build and integration tests]
    B --> C[Trivy and review gate]
    C --> D[Verify archived image]
    D --> E[OIDC and ECR push]
    E --> F[ECS by digest]
```

This diagram follows the checked-in configuration. A successful live deployment has yet to be verified.

- **Release trigger** — The workflow [`.github/workflows/main.yml`](.github/workflows/main.yml) runs only via manual `workflow_dispatch` and does not trigger AWS deployment on pushes to `main`. The verification job runs the [local test target](makefile) and checks eligibility before the deployment job. See the [release policy](docs/release-policy.md). [Separate CI and deployment](https://github.com/telicoscience/devops-lab-python-flask/issues/2).
- **Runtime contract** — Gunicorn, Docker, Compose and the [ECS template](ecs-taskdef.json) use web port 5000. The deployment job validates service mappings and renders secret references. The [rollback report](docs/reports/web-rollback.md) covers disposable infrastructure.
- **Local safety** — [Generate private Compose credentials](docs/local-stack.md) before starting the stack. Keep MongoDB inside its Docker network.

## Engineering roadmap

Start with [release isolation](https://github.com/telicoscience/devops-lab-python-flask/issues/2) and [independent tests](https://github.com/telicoscience/devops-lab-python-flask/issues/3). The [roadmap](docs/roadmap.md) maps each sprint to its issues and acceptance criteria. The [architecture decision record](docs/adr/0001-pulseops.md) explains the proposed deployment boundaries, access policy and incident rules.

[Separate Kubernetes lab](https://github.com/telicoscience/devops-labs-docker-k8s) · [Télico Oliveira](https://github.com/telicoscience)

[Request triage, workload measurements and alert thresholds](docs/runbooks/triage.md) · [Private metrics and local dashboards](docs/observability.md)
