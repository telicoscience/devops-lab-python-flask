# Engineering log · Python DevOps Lab

[Project overview](README.md) · [Work tracker](https://github.com/telicoscience/rest-api-flask/issues/1)

## Evolution

- **Flask and MongoEngine** — The application factory separates configuration from routes. The handlers create, list and retrieve records with CPF validation.
- **Local packaging** — Docker and Compose put the API and MongoDB on the same development network. The source bind mount is useful during development but can hide packaging mistakes.
- **Delivery experiments** — The [Vercel configuration](vercel.json) and Heroku and Vercel targets in the [makefile](makefile) reflect earlier deployment experiments. The current [Actions workflow](.github/workflows/main.yml) targets ECR and ECS Fargate.
- **Contract review** — The earlier build log mentioned PATCH. The [current handlers](application/app.py) implement create and read operations only. See [issue #4](https://github.com/telicoscience/rest-api-flask/issues/4).

## Verification notes

Baseline [620cfb1](https://github.com/telicoscience/rest-api-flask/commit/620cfb19be4ed1a601335e9cf07bfc1b2709bbf5) · Python 3.12 · Flask 2.1.2 · pytest 8.3.4 · mongomock 4.3.0.

| Check | Result |
| --- | --- |
| Full test module | 3 passed with deprecation warnings |
| Lookup test in a fresh process | Failed with 400 instead of 200. The lookup fixture did not insert the user. |
| Flask test client | Both the greeting and empty collection returned 200. |
| Runtime review | Flask and Docker use port 5000. ECS declares 3000. |

The review used locally available Python packages from the course environment. A clean package installation, Docker build, real MongoDB integration, and AWS rollout still require independent verification.

## Vercel startup fix

The deployment for `a51bfdc` failed with `PYTHON_ENTRYPOINT_NOT_FOUND`. Both assignments to `app` were inside conditional branches. The updated module selects a configuration first and then assigns `app` at module level. The [regression tests](tests/test_entrypoint.py) cover discovery, startup without database settings and protected hosted routes with a mock database.

The next build passed, but the production function returned HTTP 500 during a MongoDB SRV lookup. Hosted connections now resolve on authorized record requests. The regression test simulates a DNS failure and recovery, verifying that the greeting stays available while the data path returns 503. A live database round trip still needs separate verification.

## Next evidence

Attach the command, source revision, expected result and sanitized output to each [roadmap task](https://github.com/telicoscience/rest-api-flask/issues/1). Keep local simulations and live cloud runs clearly identified.

## Sprint 1 · Issues 2–4 · 2026-12-28

Baseline c5f4bd2 reproduced the isolated lookup failure. The new fixture creates data per test and disconnects MongoEngine on teardown. The hosted tests cover both token checks and unavailable configuration. The deployment tests use synthetic GitHub metadata.

Local output on Python 3.12.16 after separate runtime and developer installs:

```text
python -m pip check                                    No broken requirements found.
make test                                              lint passed, 38 passed
python -m pytest -q tests                              38 passed
python -m pytest -q tests --reverse                    38 passed
python -m pytest -q tests/test_application.py::TestApplication::test_get_user
                                                       1 passed
python -m pytest -q tests/test_release.py               15 passed
```

The runtime-only environment imported wsgi and returned 200 for liveness without mongomock installed. No remote database, image push, AWS deployment or live fork was used for these tests. See [release policy](docs/release-policy.md). Earlier environment and test-order notes describe previous revisions.

## Sprint 1 · Issues 5–8 · 2026-12-28

[PR #31](https://github.com/telicoscience/devops-lab-python-flask/pull/31) started with a [controlled failure](https://github.com/telicoscience/devops-lab-python-flask/actions/runs/52352917003). The temporary assertion failed in make test. The [first green run](https://github.com/telicoscience/devops-lab-python-flask/actions/runs/52353305429) at efaa9b3 replaced it and verified a disposable stack on GitHub Actions.

| Observation | Result |
| --- | --- |
| Docker inspect size for this build | 49,266,142 bytes |
| API process UID and bind mounts | 10001, zero mounts |
| Invalid database login | Rejected with authentication failure |
| Unauthenticated list | 401 |
| Liveness and readiness | 200 before and after recreation |
| Synthetic creation and subsequent lookup | 201 then 200 with matching opaque ID |
| Teardown | Disposable volume removed |

Reproduce with `bash scripts/integration.sh` from a clean clone. The measured size is runner-specific. These checks use MongoDB in Compose and do not write to Atlas. The separate operator slots are for this lab only. The legacy collection has no migration path until ownership is verified.
