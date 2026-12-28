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
| What does a passing test prove? | [Application factory](application/__init__.py) and [tests](tests/test_application.py) | The test client talks to an in-memory database. Each lookup test seeds its own record and connections are cleared between cases. |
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

Use Python 3.12. The example creates an environment outside the checkout to avoid reusing the legacy tracked virtual environment. CI also installs the runtime alone before adding development tools.

```bash
python3.12 -m venv ../pulseops-test-env
. ../pulseops-test-env/bin/activate
python -m pip install -r requirements-dev.txt
python -m pip check
make test
python -m pytest -q tests
python -m pytest -q tests --reverse
python -m pytest -q tests/test_application.py::TestApplication::test_get_user
```

[Runtime pins](requirements.txt) use Flask 3, Werkzeug 3 and MongoEngine directly. The older Flask-MongoEngine extension relied on obsolete JSON encoder hooks. Explicit serialization preserves the extended JSON shape. [Developer pins](requirements-dev.txt) add pytest, lint, YAML parsing and mongomock. Only the test configuration imports mongomock.

### Verification

On Python 3.12.16, the isolated lookup failed on the original revision `c5f4bd2` with 400 instead of 200. After the fix, both normal runs and the reversed run passed all 38 tests. The isolated lookup passed independently. These are local mock and workflow-policy tests. See [the engineering log](docs_build-log.md) for scope and [release conditions](docs/release-policy.md) for CI boundaries.

Run the synthetic creation and lookup example locally with `python -m pytest -v tests/test_application.py::TestApplication::test_get_user`. The test checks that the ID returned by creation matches the ID on lookup and that a leap-day birth date round-trips.

## Vercel entry point

[vercel.json](vercel.json) routes requests to the module-level Flask app in [wsgi.py](wsgi.py). This integration runs separately from GitHub Actions. The public greeting at `GET /` can run without MongoDB and does not prove database readiness.

Preview deployments with `VERCEL_ENV=preview` disable database access and return 503 for readiness and record operations. Keep secrets out of preview settings.

Hosted record endpoints require `LAB_API_TOKEN` and a database configuration. Use the hosting platform's secret settings. Supply `MONGODB_URI` with a database name or set `MONGODB_USER`, `MONGODB_PASSWORD`, `MONGODB_HOST` and `MONGODB_DB` for Atlas. Never commit credentials. Redeploy after updating settings.

Send `Authorization: Bearer <token>` from a trusted client. Missing service configuration returns 503. Once configured, missing or incorrect authorization returns 401. The shared lab token does not enforce per-record ownership. Use synthetic records only. Local mock tests require no token.

## HTTP contract

The [resource handlers](application/app.py) work with a [user document](application/model.py). CPF is a Brazilian taxpayer identifier. Use synthetic fixtures only.

| Method and route | Current behavior |
| --- | --- |
| `GET /` | Returns a greeting. It does not check database readiness. |
| `POST /user` | Creates a record from `first_name`, `last_name`, `cpf`, `email` and `birth_date`. Accepts a JSON object with exactly these five strings. Returns 201 with an `id` and message, 400 for invalid input and 409 for a duplicate CPF. |
| `GET /users` | Returns an array of records. |
| `GET /user/<cpf>` | Returns 200 with a one-element array, 400 for an invalid CPF or 404 for a missing record. |
| `GET /health/live` | Returns `200 {"status": "ok"}`. Process-only liveness check. |
| `GET /health/ready` | Returns `200 {"status": "ready"}` or `503 {"status": "unavailable"}`. Bounded MongoDB ping without internal details. |

**Client migration** — Creation changed from 200 to 201, duplicates from 400 to 409 and missing valid identifiers from 400 to 404. Send JSON with a calendar date in `YYYY-MM-DD` format. Form submissions and extra fields are rejected. Read the new `id` directly instead of parsing a message. Returned records encode `_id` as `{"$oid":"<24 hex digits>"}` and `birth_date` as `{"$date":"2000-02-29T00:00:00Z"}`.

Separate handlers now return 405 for `GET /user` and `POST /user/<cpf>`. See the [contract tests](tests/test_application.py).

## Delivery path

```mermaid
flowchart LR
    A[Manual dispatch on main] --> B[Tests and review gate]
    B -->|OIDC| C[AWS role]
    C --> D[Build Docker image]
    D -->|Commit SHA and latest| E[Amazon ECR]
    E --> F[Render task definition]
    F --> G[ECS Fargate rollout]
```

This diagram follows the checked-in configuration. A successful live deployment has yet to be verified.

- **Release trigger** — The workflow [`.github/workflows/main.yml`](.github/workflows/main.yml) runs only via manual `workflow_dispatch` and does not trigger AWS deployment on pushes to `main`. The verification job runs the [local test target](makefile) and checks eligibility before the deployment job. See the [release policy](docs/release-policy.md). [Separate CI and deployment](https://github.com/telicoscience/devops-lab-python-flask/issues/2).
- **Runtime contract** — [wsgi.py](wsgi.py) listens on 5000. The ECS task maps 3000 and omits the database settings expected by [ProdConfig](config.py). [Align the configuration](https://github.com/telicoscience/devops-lab-python-flask/issues/11).
- **Local safety** — Example administrator credentials and unauthenticated local records make the current Compose stack suitable only for isolated development with synthetic data. Avoid exposing it to a network. [Protect records](https://github.com/telicoscience/devops-lab-python-flask/issues/5).

## Engineering roadmap

Start with [release isolation](https://github.com/telicoscience/devops-lab-python-flask/issues/2) and [independent tests](https://github.com/telicoscience/devops-lab-python-flask/issues/3). The [roadmap](docs/roadmap.md) maps each sprint to its issues and acceptance criteria. The [architecture decision record](docs/adr/0001-pulseops.md) explains the proposed deployment boundaries, access policy and incident rules.

[Separate Kubernetes lab](https://github.com/telicoscience/devops-labs-docker-k8s) · [Télico Oliveira](https://github.com/telicoscience)
