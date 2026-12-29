# Sprint 6 · Portfolio infrastructure exercise

**Decision** Keep Vercel and Atlas unchanged. AWS budget zero. [Reproduction and costs](../operations/portfolio.md) · [Architecture decision](../adr/0003-portfolio.md)

| Task | Evidence | Result |
| --- | --- | --- |
| S6.01 · #25 | 522f27c9 · ADR 0003 | Local observation chosen. One source per profile, no hosted collector |
| S6.02 · #25 | 522f27c9 · separate roots and CLI pin | No providers, credential inputs or backend |
| S6.03 · #26 | 0c7e4acd · scenario module | Services, network and fictional cost model tested |
| S6.04 · #26 | 0c7e4acd · identity contract and workflow tests | No publish path on this revision. No IAM changes |
| S6.05 · #26 | 0c7e4acd · scripts/check-portfolio.sh | Four validations and ten plan-only tests passed |

On Linux x86-64 with Terraform 1.10.5, a clean Git archive passed recursive formatting checks, backend-free initialization, validation and plan tests. In a temporary copy changing 300 to 600 seconds produced the expected failure (288 vs 576). Restoring 300 passed all ten tests again. No state or saved plan remained. Python 3.12 passed `make test` and `python -m pytest -q tests --reverse` with 100 tests each. Existing mock database datetime warnings remain.

See the PR checks for independent CI results. No live AWS validation, billing query, IAM change, scheduled monitoring, application code change or database migration. Existing historical workflow revisions are outside this change. Roll back the local model separately and keep publication disabled. Future release work should use disposable local images and fixtures.
