# Flask as the reference workload

Run from the repository root with development requirements in a clean shell.

    python -m pytest -q tests/test_reference_lab.py
    python -m scripts.reference_lab

Open http://127.0.0.1:5080/status. This is an isolated snapshot on loopback. The injected transport calls the Flask handlers in-process and substitutes four simulated dependency failures. The worker and incident projection run with mock storage. Flask API should have seven successes, MongoDB readiness three, one incident resolved. No scheduler runs after setup. Leave the snapshot open for over 125 seconds and refresh to see stale observations. Stop with Ctrl+C. Restart for a fresh disposable database. No record or credential is published. The test uses a separate observer database so a stopped target is not confused with a stopped observer.

## Three signals

| Question | Evidence | Boundary |
| --- | --- | --- |
| Does Flask respond? | Flask API, /health/live | No database required |
| Can it ping storage? | MongoDB readiness, /health/ready | 503 during simulated or real dependency outage |
| Does a write survive recreation? | scripts/integration.sh and scripts/smoke.py | Only the disposable Compose stack. No scheduled writes |

With Docker Compose v2 and a clean shell run `bash scripts/integration.sh` twice. Each invocation creates its own named project, random credentials and loopback port. The external host checks liveness and readiness before, during and after stopping MongoDB. It uses an authenticated synthetic POST, reads the opaque ID through the lookup header after recovery and again after container recreation. Cleanup removes only the temporary project and its volume. Never run smoke.py against existing services. Registry and image scan evidence are separate from this exercise.

For an authorized HTTPS deployment use [the collector guide](../collection.md). Select distinct keys flask and storage for the two fixed paths, with approved public DNS and IPv4 pins. Create one private monitor per key in the operator console. Review the aliases before publishing. Disable by pausing each monitor and removing the entries before worker restart. An observer sharing the failed database cannot persist samples during the outage. Report this as missing evidence. Neither replay nor stored operator sessions grant access to the original records.

For each incident the public API additionally returns first_failure (UTC) and elapsed_s from that observation to resolution or the snapshot. Both are null if the first failure is unavailable. No raw check error, hostname or record is included.
