# Release policy · Sprint 1

[CI](../.github/workflows/ci.yml) · [ECS dispatch](../.github/workflows/main.yml) · [Eligibility check](../scripts/release_gate.py)

| Event | Checks | AWS access |
| --- | --- | --- |
| Pull request to main, including forks | Read-only Python job if GitHub allows the run | None in CI |
| Push to main, including docs | Same tests | No automatic ECS publication |
| Manual dispatch on another ref | Both release jobs skipped by the checked-in workflow | None |
| Manual dispatch on main | Python checks followed by a GitHub metadata check | Only the dependent Production job can request OIDC |

## Eligibility

The selected SHA must be the current tip of main at verification time. A merged PR to this repository's main must identify that exact merge SHA. Require approval on the final PR head by an owner, member or collaborator other than its author, submitted before merge. Dismissed or stale approvals cannot qualify. An outstanding change request from a trusted reviewer blocks release. A direct commit without a matching merged PR is ineligible, even for a solo maintainer.

The complete PR file list must include an application Python module, config.py, wsgi.py, requirements.txt, Dockerfile or ecs-taskdef.json. Documentation, test and workflow changes alone cannot qualify. A missing API response, failed test or failed check blocks deployment. The job checks out the event SHA, even if the branch subsequently advances.

## External controls to verify before use

- Restrict Production to main and require an independent reviewer. Pin the AWS trust policy to this repository and environment. Restrict workflow edits through repository rules. Repository administrators must verify these controls separately.
- Keep deployment secrets in Production. Do not grant preview builds production credentials. The application disables database and record access when VERCEL_ENV is preview. This safeguard cannot remove environment variables from a build or protect against arbitrary changes to preview code.
- Vercel Git integration is independent of Actions. Check preview and production environment scopes in Vercel. The policy above applies to ECS.
- Keep real AWS publishing off until the container and ECS mapping are validated under #6 and #11. To suspend releases, disable the ECS workflow. Retain CI.

## Local verification

Run `python -m pytest -q tests/test_release.py` from the repository root. Tests use synthetic GitHub responses and parse the workflow files. The docs-only case rejects a reviewed change to docs/roadmap.md. The untrusted-event case refuses a pull request before any API call. Neither test has an AWS client or publishes images.

For hosted evidence, inspect the PR checks and the run history of both workflows. Verify the fork and docs-only cases separately. Record the event, SHA, job permissions and skipped jobs without secrets. Do not dispatch a real release for this exercise.

## Integration gate

Require the **test** and **integration** jobs for the current revision before promotion. The first checks imports, dependency consistency, lint, normal and reverse order, and isolated lookup. The second builds a standalone image and exercises an isolated MongoDB volume. CI has read-only repository permission and no AWS deployment role. A seven-day artifact records a sanitized test summary. Only aggregate diagnostics and container state are printed on integration failure.

The controlled [negative run](https://github.com/telicoscience/devops-lab-python-flask/actions/runs/52352917003) on the temporary PR branch failed in make test with one deliberate assertion. The replacement test checks that integration depends on the Python job. Merge only the final successful revision.

Manual ECS dispatch repeats the disposable integration check in the read-only verification job before the job with OIDC permissions can begin. No change to repository protection rules is implied.
