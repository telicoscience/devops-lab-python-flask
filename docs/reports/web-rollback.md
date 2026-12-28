# Web rollback drill · 28 December 2026

**Scope** — Disposable Docker Compose project on a GitHub runner. This exercise makes no change to Vercel, Atlas or AWS. Run `bash scripts/integration.sh` from a clean clone. Keep the known-good image ID until both probes and the synthetic read pass.

## Trigger and acceptance

The web objective is to return both probes to HTTP 200 within 60 seconds of detecting a failed candidate, with the same synthetic record and history fixture. Trigger rollback immediately on a candidate returning live 200 and ready 503 in this controlled test. An unexpected liveness failure aborts the drill. In a real release, distinguish a dependency outage from a bad image before reverting.

## Observed timeline

[Integration job](https://github.com/telicoscience/devops-lab-python-flask/actions/runs/52366384844/job/161971290427) at 57789a7. The rollback completed before a separate scanner identity check failed.

| Elapsed | Observation |
| --- | --- |
| 0 | Replace the tested image with a derived local image that selects preview configuration and therefore cannot access storage. Leave MongoDB running. |
| 2.278 s | Liveness returned 200 and readiness returned 503. Restore the saved image by ID. |
| 5.292 s | The original image was confirmed. Both probes returned 200. The opaque record lookup and a separate synthetic history document were intact. |

The measured recovery interval was 3.014 s, including startup and verification. Baseline Docker ID was `sha256:24c544ccf7db2736d52fdf9e10b912715e5e0c87a9a3642c5be5cc5350a9f2dd`. The application took no writes during replacement. The cleanup trap removed the disposable stack.

## Follow-up

A live process alone did not establish storage access. Preserve the previous digest, check readiness and verify data before resuming promotion. The fixture exercises persistence only. Repeat with real incident transitions and independent worker heartbeat and rollback gates when #27 is available. Issue #13 remains open for that evidence.
