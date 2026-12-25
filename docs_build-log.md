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
