# PulseOps baseline and delivery ledger

[Roadmap](roadmap.md) · [Release policy](release-policy.md) · [Local setup](local-stack.md)

The starting main revision for this cycle was [6ce9d8e](https://github.com/telicoscience/devops-lab-python-flask/commit/6ce9d8ef5c230784216f2b7b29d8a426d3ede4c7). It already had protected records, public health checks, a non-root image and a disposable Compose test. The active GitHub project is telicoscience/devops-lab-python-flask. The existing Vercel URL retains its original name.

## HTTP boundaries

| Caller | Methods and paths | Persistence |
| --- | --- | --- |
| Visitor | GET / and GET /health/live | None |
| Visitor | GET /health/ready | MongoDB ping with no record response |
| Lab owner | POST /user, GET /users and GET /user/lookup | Scoped synthetic records, ID supplied in a header |
| Operator, opt-in | POST and DELETE /api/v1/session | Session expiry and login attempt collections |
| Operator, opt-in | GET and POST /api/v1/monitors, GET and PATCH /api/v1/monitors/{id} | Private by default. Separate automation token permits reads only |

No periodic collector, incident processor or public replay is active in this scope. The protected record API and monitor credentials are distinct. Preview mode disables both.

## Delivery triggers

| Source | Verification | Publication boundary |
| --- | --- | --- |
| Pull request to main | Python and disposable stack, including docs-only revisions | No AWS role. Vercel preview is an independent integration |
| Push to main | Repeat checks on merged code | No ECS trigger. Vercel handles its own deployment |
| Manual dispatch on main | Exact reviewed revision, test suite, stack and scan | Production gate before AWS access |
| Other manual ref | Skipped by checked-in workflow | None |

## Scope through issue 15

| Sprint and tasks | Evidence | Remaining dependency |
| --- | --- | --- |
| S1.01–02 · #1–2 | This inventory and release policy | Confirm external branch, fork and preview policies administratively |
| S1.03–05 · #3–4 | [PR 30](https://github.com/telicoscience/devops-lab-python-flask/pull/30) | HTTP lookup later switched to opaque IDs |
| S1.06–10 · #5–8 | [PR 31](https://github.com/telicoscience/devops-lab-python-flask/pull/31) | Legacy collection remains isolated |
| S1.11 · #9 | [PR 32](https://github.com/telicoscience/devops-lab-python-flask/pull/32) · [66ebc88 checks](https://github.com/telicoscience/devops-lab-python-flask/actions/runs/52365447143) | No Atlas outage was induced |
| S2.01–04 · #14–15 | [PR 33](https://github.com/telicoscience/devops-lab-python-flask/pull/33) · [6899196 checks](https://github.com/telicoscience/devops-lab-python-flask/actions/runs/52366006525) | Collection starts with #16–17 |
| S5.01, 04, 05 · #12 | [PR 34](https://github.com/telicoscience/devops-lab-python-flask/pull/34) · [triage](runbooks/triage.md) | Alert inputs simulated until the worker exists |
| S7.01–03 · #10–11 | [PR 35](https://github.com/telicoscience/devops-lab-python-flask/pull/35) · [release policy](release-policy.md) | Cloud execution requires separate authorization |
| S7.05 · #13 | [Web drill](reports/web-rollback.md) | Worker gate #27 and real incident history remain pending |
