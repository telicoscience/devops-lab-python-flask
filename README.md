# PulseOps · HTTP service monitoring

PulseOps helps small teams tell a service outage from a gap in monitoring. It checks approved HTTPS targets, tracks incidents and reports how much of the scheduled time was actually observed.

**[Try the synthetic incident](https://rest-api-flask-psi.vercel.app/demo)** · [Live status](https://rest-api-flask-psi.vercel.app/status) · [Public JSON](https://rest-api-flask-psi.vercel.app/api/v1/public/status)

The original Flask record API is the reference service. Its process can respond while MongoDB is unavailable. Compare the two signals in the [isolated Flask lab](docs/ux/reference.md). The record API stays protected. The operator console manages monitors, and public status includes only published summaries.

[Before and after screenshots](docs/ux/README.md) · [Sprint 5.5 results](docs/reports/sprint-5-5.md)

## Follow one incident in seven checks

Open the demo without signing in. Press **Play** or use **Next step** to inspect each check. **Pause** freezes the replay and **Reset** returns to the beginning.

| Check | What the simulated checkout does | What to look for |
| --- | --- | --- |
| 1 | Responds successfully | A healthy baseline |
| 2–3 | Times out twice | Suspected failure, no incident yet |
| 4–5 | Times out twice more | Check 4 opens one incident on the third consecutive failure. Check 5 keeps it open. |
| 6–7 | Responds twice | Check 6 starts recovery. Check 7 resolves the incident. |

**Why 42.9% availability and 100% coverage?** Only 3 of 7 checks succeeded, but all 7 scheduled windows produced an observation. A timeout counts as an observation. The simulated p95 is **164 ms** across the three successful responses. The incident lasts 300 seconds from first failure to confirmed recovery.

Flask prepares the [synthetic sequence](application/demo.py) with the [incident rules](application/incidents.py). Playback runs in the browser without probes, database writes or real alerts. The live dashboard reads published monitors separately. An empty list means no services are visible and gives no evidence of uptime.

## Check the hosted API

No credentials are needed for these two probes. Neither proves that the separate collector is running.

| Check | What a successful response tells you |
| --- | --- |
| [Process health](https://rest-api-flask-psi.vercel.app/health/live) | Flask handled the request. The check works independently of MongoDB. |
| [Database readiness](https://rest-api-flask-psi.vercel.app/health/ready) | MongoDB answered a ping. Verifying write access and persistence requires a separate test. |

[Eight-sprint roadmap](docs/roadmap.md) · [Architecture decisions](docs/adr/0001-pulseops.md) · [Run locally](#run-the-demo-locally) · [Tests](#run-the-tests) · [Baseline](docs/baseline.md) · [Engineering log](docs_build-log.md) · [Issue tracker](https://github.com/telicoscience/devops-lab-python-flask/issues/1)

## How monitoring works

An operator selects an approved target. A separate worker records scheduled observations in MongoDB. **Three consecutive failures** open one incident. **Two consecutive successes** resolve it. A missing window breaks the streak and lowers coverage without opening or closing an incident.

```mermaid
flowchart TD
    A[Operator console or API] --> B[(MongoDB)]
    B -->|Due monitors| C[Python collector]
    C --> D[Approved HTTPS targets]
    C -->|Checks and incidents| B
    B --> E[Public status projection]
    E --> F[Read-only dashboard]
    C -->|Pending notifications| G[Configured webhook]
    H[Synthetic fixture] --> I[Browser replay]
```

| Question | Implementation | Evidence |
| --- | --- | --- |
| How do concurrent workers avoid duplicate results? | [Scheduled leases](application/worker.py) and [MongoDB indexes](application/monitors.py) | [Worker tests](tests/test_worker.py) |
| How do we detect downtime and show gaps? | [Incident rules](application/incidents.py) and [reports](docs/reports.md) | [Reference sequence](tests/test_incidents.py) |
| What can a visitor see? | Flask, Jinja and [explicit public fields](application/public.py) | [Privacy tests](tests/test_public.py) and [end-to-end journeys](tests/test_journeys.py) |
| How do we diagnose a stalled worker? | [Private metrics, Prometheus and Grafana](docs/observability.md) | [Multi-process tests](tests/test_metrics.py) and [triage runbook](docs/runbooks/triage.md) |

## Route guide

| Audience | Route | Behavior |
| --- | --- | --- |
| Visitor | `GET /` | HTML navigation when requested by a browser. JSON greeting for JSON, wildcard or absent Accept. |
| Visitor | `GET /demo` | Synthetic replay without database access. Set `PULSEOPS_DISABLE_DEMO=1` to disable it. |
| Visitor | `GET /status`, `GET /api/v1/public/status` | Public HTML and JSON. Database unavailable returns 503. |
| Visitor | `GET /health/live`, `GET /health/ready` | Flask liveness and MongoDB readiness respectively. |
| Operator | `GET /admin`, `/admin/login` | Optional console. Requires operator configuration and redirects signed-out visitors to login. |
| Operator | `POST /api/v1/session`, `DELETE /api/v1/session` | Start and revoke a session. Session mutations require CSRF protection after login. |
| Operator or reader | `/api/v1/monitors`, `/api/v1/monitors/{id}` | Authenticated reads. Only operators can create with POST or edit with PATCH. |
| Operator or reader | `GET /api/v1/monitors/{id}/{kind}` | Private checks, incidents or summary for 24h or 7d. |
| Automation | `GET /metrics` | Off by default (404). When enabled, a distinct metrics bearer token is required (401 otherwise). |
| Legacy client | `POST /user`, `GET /users`, `GET /user/lookup` | Separate owner-scoped bearer credentials. See the [legacy reference](#legacy-record-api). |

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

## Deployment and verification

[Dockerfile](Dockerfile), [Compose](docker-compose.yml) and the [ECS task template](ecs-taskdef.json) agree on **container port 5000**. Gunicorn runs as UID 10001. Compose maps `127.0.0.1:${API_PORT:-5000}` to that internal port. Changing the host port leaves the container listener unchanged. See [delivery tests](tests/test_delivery.py).

[Vercel](vercel.json) loads the Flask application in [wsgi.py](wsgi.py) independently of GitHub Actions. Preview mode disables database access. Keep credentials out of previews. A successful web response does not establish worker freshness or an AWS deployment.

```mermaid
flowchart TD
    A[Manual dispatch on main] --> B[Build and integration tests]
    B --> C[Trivy and review gate]
    C --> D[Verify archived image]
    D --> E[OIDC and ECR push]
    E --> F[ECS by digest]
```

This diagram follows the checked-in configuration. A successful live AWS deployment has yet to be verified.

- **Release trigger** — The workflow [`.github/workflows/main.yml`](.github/workflows/main.yml) runs only via manual `workflow_dispatch` and does not trigger AWS deployment on pushes to `main`. The verification job runs the [local test target](makefile) and checks eligibility before the deployment job. See the [release policy](docs/release-policy.md). [Separate CI and deployment](https://github.com/telicoscience/devops-lab-python-flask/issues/2).
- **Recovery** — Review the [web rollback exercise](docs/reports/web-rollback.md) performed on disposable infrastructure.
- **Local safety** — [Generate private Compose credentials](docs/local-stack.md) before starting the stack. Keep MongoDB inside its Docker network.

## Legacy record API

<details>
<summary>Original Python DevOps Lab · protected routes, configuration and curl checks</summary>

The Flask-RESTful and MongoEngine record endpoints are separate from monitoring. Test writes only with local synthetic fixtures. Keep credentials and personal fields out of URLs.

Hosted record endpoints require `LAB_API_TOKEN` and a database configuration. Use the hosting platform's secret settings. Supply `MONGODB_URI` with a database name or set `MONGODB_USER`, `MONGODB_PASSWORD`, `MONGODB_HOST` and `MONGODB_DB` for Atlas. Never commit credentials. Redeploy after updating settings.

Send `Authorization: Bearer <token>` from a trusted client. Missing service configuration returns 503. Once configured, missing or incorrect authorization returns 401. The primary token belongs to one owner. Optional `LAB_SECONDARY_TOKEN` identifies a second owner and must be distinct. Tests use synthetic tokens. Compose requires database settings and a token at startup. Preview mode deliberately disables record access.

| Method and route | Behavior |
| --- | --- |
| `POST /user` | Send JSON strings first_name, last_name, cpf, email and birth_date (YYYY-MM-DD). Returns 201 and an opaque id, 400 on invalid input or 409 for a duplicate CPF within one owner |
| `GET /users` | Array of objects containing only the caller's record IDs |
| `GET /user/lookup` | Supply X-Record-ID as a header. Returns 200 and the id, 400 on malformed input or 404 for missing and foreign records |

**Breaking change** — The CPF lookup route was removed. Use the 32-character opaque id from creation. Legacy records remain isolated. Read the [migration and storage notes](docs/local-stack.md#client-migration).

```bash
BASE_URL="https://rest-api-flask-psi.vercel.app"
```

### Protected records without authorization

```bash
curl -i "$BASE_URL/users"
```

Expected: `HTTP 401` (`{"message": "Unauthorized"}`) when `LAB_API_TOKEN` and MongoDB settings are configured in Vercel Production, or `HTTP 503` (`{"message": "Record API is not configured."}`) when hosted credentials are not yet configured.

### Invalid bearer token

```bash
curl -i -H "Authorization: Bearer invalid-token" "$BASE_URL/users"
```

Expected: `HTTP 401` when configured (or `503` if unconfigured). No records are exposed.

> Never submit real CPF numbers or personal data to the hosted demo. Use synthetic fixtures in the [local test suite](#run-the-tests) for write tests.

For an authorized read, maintainers should supply the configured owner token through a trusted client. Expect an array of opaque IDs on success or 503 when storage is unavailable.

</details>

## Engineering roadmap

The monitoring MVP ([#20](https://github.com/telicoscience/devops-lab-python-flask/issues/20)–[#23](https://github.com/telicoscience/devops-lab-python-flask/issues/23)) and [private metrics and local dashboards](https://github.com/telicoscience/devops-lab-python-flask/issues/24) are implemented. The [independent test work](https://github.com/telicoscience/devops-lab-python-flask/issues/3) is complete. Release isolation evidence [#2](https://github.com/telicoscience/devops-lab-python-flask/issues/2) and recovery validation [#13](https://github.com/telicoscience/devops-lab-python-flask/issues/13) remain open at this review.

[Active issues](https://github.com/telicoscience/devops-lab-python-flask/issues?q=is%3Aissue+is%3Aopen) · [Sprint plan](docs/roadmap.md) · [Separate Kubernetes lab](https://github.com/telicoscience/devops-labs-docker-k8s) · [Télico Oliveira](https://github.com/telicoscience)
