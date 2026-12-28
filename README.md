# PulseOps · HTTP service monitoring

**Which service failed, when did it recover, and was the monitor collecting data the whole time?** PulseOps is a project to answer those questions for small teams. It builds on the Python DevOps Lab in this repository.

**Available today** — The Flask API runs on Vercel. Open either public check without a token.

| Check | What a successful response tells you |
| --- | --- |
| [Process health](https://rest-api-flask-psi.vercel.app/health/live) | Flask handled the request. The check works independently of MongoDB. |
| [Database readiness](https://rest-api-flask-psi.vercel.app/health/ready) | MongoDB answered a ping. Verifying write access and persistence requires a separate test. |

[Eight-sprint roadmap](docs/roadmap.md) · [Architecture decisions](docs/adr/0001-pulseops.md) · [Local demo](#local-demo) · [Engineering log](docs_build-log.md) · [Issue tracker](https://github.com/telicoscience/devops-lab-python-flask/issues/1)

## Planned monitoring workflow

An operator selects an approved service. A separate worker checks it on a schedule and records each observation. The public status page will show latency, availability, collection coverage and incident history. A synthetic replay will let visitors explore an outage without changing a live service.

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

The MVP target is Sprint 4. The routes below describe the current lab API. The worker, dashboard, alerts and replay are planned.

## Current Python DevOps Lab

| Application | Data | Quality | Delivery configuration |
| --- | --- | --- | --- |
| Python · Flask-RESTful | MongoDB · MongoEngine | pytest · mongomock · Flake8 | Docker · Compose · GitHub Actions · ECR · ECS Fargate |

## Three places to inspect

| Engineering question | Where to look | What the code reveals |
| --- | --- | --- |
| What does a passing test prove? | [Application factory](application/__init__.py) and [tests](tests/test_application.py) | The test client talks to an in-memory database. An individual lookup currently depends on an earlier write. |
| What changes inside a container? | [Dockerfile](Dockerfile) and [Compose](docker-compose.yml) | Compose mounts the application source and connects to MongoDB by service name. The image needs its own smoke test without that mount. |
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

## Local demo
Use a disposable Python 3.12 virtual environment from the repository root. This walkthrough exercises the Flask test client without starting a listening server, connecting to a real database or using AWS credentials.

```bash
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt pytest==8.3.4 mongomock==4.3.0 Flask-RESTful==0.3.10
python -m pytest -q tests
```

Compare two requests against a fresh mock database.

```bash
python - <<'PY'
from application import create_app

app = create_app("config.MockConfig")
with app.test_client() as client:
    for path in ("/", "/users"):
        response = client.get(path)
        print(path, response.status_code, response.get_json())
PY
```

| Request | Observed result | Dependency exercised |
| --- | --- | --- |
| `GET /` | 200 · Olá mundo | Flask routing |
| `GET /users` | 200 · empty list | MongoEngine with mongomock |

**Reproduce the test isolation problem** by running the lookup in a separate process.

```bash
python -m pytest -q tests/test_application.py::TestApplication::test_get_user
```

At [620cfb1](https://github.com/telicoscience/devops-lab-python-flask/commit/620cfb19be4ed1a601335e9cf07bfc1b2709bbf5), all three tests passed together. The isolated lookup returned 400 instead of 200. The [test isolation task](https://github.com/telicoscience/devops-lab-python-flask/issues/3) tracks a fix. See the [verification notes](docs_build-log.md#verification-notes) for environment limits.

## Vercel entry point

[vercel.json](vercel.json) routes requests to the module-level Flask app in [wsgi.py](wsgi.py). This integration runs separately from GitHub Actions. The public greeting at `GET /` can run without MongoDB and does not prove database readiness.

Hosted record endpoints require `LAB_API_TOKEN` and a database configuration. Use the hosting platform's secret settings. Supply `MONGODB_URI` with a database name or set `MONGODB_USER`, `MONGODB_PASSWORD`, `MONGODB_HOST` and `MONGODB_DB` for Atlas. Never commit credentials. Redeploy after updating settings.

Send `Authorization: Bearer <token>` from a trusted client. Missing service configuration returns 503. Once configured, missing or incorrect authorization returns 401. The shared lab token does not enforce per-record ownership. Use synthetic records only. Local mock tests require no token.

## HTTP contract

The [resource handlers](application/app.py) work with a [user document](application/model.py). CPF is a Brazilian taxpayer identifier. Use synthetic fixtures only.

| Method and route | Current behavior |
| --- | --- |
| `GET /` | Returns a greeting. It does not check database readiness. |
| `POST /user` | Creates a record from `first_name`, `last_name`, `cpf`, `email` and `birth_date`. Returns 200 on creation and 400 for an invalid or duplicate CPF. |
| `GET /users` | Returns an array of records. |
| `GET /user/<cpf>` | Returns an array with the matching record or 400 if missing. |
| `GET /health/live` | Returns `200 {"status": "ok"}`. Process-only liveness check. |
| `GET /health/ready` | Returns `200 {"status": "ready"}` or `503 {"status": "unavailable"}`. Bounded MongoDB ping without internal details. |

The shared resource also registers two unintended method and path combinations. [Issue #4](https://github.com/telicoscience/devops-lab-python-flask/issues/4) covers those edge cases. PATCH and DELETE are absent from this revision.

## Delivery path

```mermaid
flowchart LR
    A[Manual workflow dispatch] --> B[GitHub Actions]
    B -->|OIDC| C[AWS role]
    C --> D[Build Docker image]
    D -->|Commit SHA and latest| E[Amazon ECR]
    E --> F[Render task definition]
    F --> G[ECS Fargate rollout]
```

This diagram follows the checked-in configuration. A successful live deployment has yet to be verified.

- **Release trigger** — The workflow [`.github/workflows/main.yml`](.github/workflows/main.yml) runs only via manual `workflow_dispatch` and does not trigger AWS deployment on pushes to `main`. It does not call the [local test target](makefile). [Separate CI and deployment](https://github.com/telicoscience/devops-lab-python-flask/issues/2).
- **Runtime contract** — [wsgi.py](wsgi.py) listens on 5000. The ECS task maps 3000 and omits the database settings expected by [ProdConfig](config.py). [Align the configuration](https://github.com/telicoscience/devops-lab-python-flask/issues/11).
- **Local safety** — Example administrator credentials and unauthenticated local records make the current Compose stack suitable only for isolated development with synthetic data. Avoid exposing it to a network. [Protect records](https://github.com/telicoscience/devops-lab-python-flask/issues/5).

## Engineering roadmap

Start with [release isolation](https://github.com/telicoscience/devops-lab-python-flask/issues/2) and [independent tests](https://github.com/telicoscience/devops-lab-python-flask/issues/3). The [roadmap](docs/roadmap.md) maps each sprint to its issues and acceptance criteria. The [architecture decision record](docs/adr/0001-pulseops.md) explains the proposed deployment boundaries, access policy and incident rules.

[Separate Kubernetes lab](https://github.com/telicoscience/devops-labs-docker-k8s) · [Télico Oliveira](https://github.com/telicoscience)
