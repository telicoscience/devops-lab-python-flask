# Sprint 5.5 · From a Flask workload to monitoring evidence

**GO for the design work in [#25](https://github.com/telicoscience/devops-lab-python-flask/issues/25)** subject to a green final [PR #54](https://github.com/telicoscience/devops-lab-python-flask/pull/54/checks). No infrastructure or release approval. The [tracker](https://github.com/telicoscience/devops-lab-python-flask/issues/1) keeps #2 and #13 separate.

## Evidence

The seven changes below passed together on [07bf3d51 in Actions](https://github.com/telicoscience/devops-lab-python-flask/actions/runs/52424607097). The [acceptance commit for #53](https://github.com/telicoscience/devops-lab-python-flask/pull/54/commits) adds the reproducible browser check, screenshots and documentation. Its exact revision and repeat integration run are recorded on [#53](https://github.com/telicoscience/devops-lab-python-flask/issues/53).

| Issue | Commit | Verified scope |
| --- | --- | --- |
| [#46](https://github.com/telicoscience/devops-lab-python-flask/issues/46) | [a1802e54](https://github.com/telicoscience/devops-lab-python-flask/commit/a1802e5459fb275fdf048d8f0727fecb868f093e) | Shared navigation, focus and responsive layout |
| [#48](https://github.com/telicoscience/devops-lab-python-flask/issues/48) | [c4ab01ba](https://github.com/telicoscience/devops-lab-python-flask/commit/c4ab01ba9a318dd24d992f0a92ddaa05d66e19bc) | Flask process, storage and persistence drill |
| [#47](https://github.com/telicoscience/devops-lab-python-flask/issues/47) | [b4b6c7cf](https://github.com/telicoscience/devops-lab-python-flask/commit/b4b6c7cff6ab19d231628e8539f02ac10748139c) | Home and protected legacy API explanation |
| [#49](https://github.com/telicoscience/devops-lab-python-flask/issues/49) | [7a236fa1](https://github.com/telicoscience/devops-lab-python-flask/commit/7a236fa10f833a686a563dc541e7377c86e99765) | Status counts, coverage and incident timeline |
| [#50](https://github.com/telicoscience/devops-lab-python-flask/issues/50) | [5c658727](https://github.com/telicoscience/devops-lab-python-flask/commit/5c6587276d58f64a030a12146339e8aa44393f00) | Operator onboarding, publication and archive |
| [#51](https://github.com/telicoscience/devops-lab-python-flask/issues/51) | [a6303b83](https://github.com/telicoscience/devops-lab-python-flask/commit/a6303b83481abc42f5c4e73aee19f004db42d914) | Seven-step synthetic incident replay |
| [#52](https://github.com/telicoscience/devops-lab-python-flask/issues/52) | [07bf3d51](https://github.com/telicoscience/devops-lab-python-flask/commit/07bf3d51f68bf52923ce4d76200683a67c45822c) | Empty, paused, stale and failure states |

## Reproduce and interpret

1. Follow the [local setup](../../README.md#run-the-demo-locally). A clean export without credentials returned 200 for HTML Home, Demo and liveness, and 503 for readiness and Status without MongoDB. The original record endpoints still require their own credentials. Root negotiation, disabled features and private sentinels are covered in pytest.
2. With development dependencies run `make test` and `python -m pytest -q tests --reverse`. Both passed 98 tests. These include stale edits, receiver failure and recovery, missing collection, outage, archive retention, privacy and null denominators. The mock database emits datetime deprecation warnings.
3. Follow the [Chromium walkthrough and before/after views](../ux/README.md). At 320, 360 and 1366 px and 1366 px at 2× CSS zoom, keyboard controls reached the replay, pause, reset, step 4 opening and step 7 recovery. Playback made zero additional requests. Results were 42.9% availability, 100% coverage and 164 ms successful p95. Status remained empty. A synthetic operator published an alias, waited for a first injected check, edited, paused, resumed, cancelled and confirmed archive. The public alias disappeared and one check remained.
4. Run the [reference lab](../ux/reference.md). Two registrations and duplicate window execution yielded two monitors, 14 checks and one resolved incident in the test. The local snapshot showed 7/7 Flask and 3/7 dependency successes. A stopped observer went stale without creating an outage.
5. On a disposable Docker host run `bash scripts/integration.sh` twice with clean settings. GitHub Actions runs this once per revision. The first run passed image build, process health, dependency loss and recovery (200 → 503 → 200 readiness), authenticated synthetic write, opaque lookup after recovery and recreation, rollback, scan and SBOM. The script removes its own Compose stack and volume on exit. Docker was unavailable in the local editor.

## Boundaries and rollback

Local Chromium and mock probes are separate from Compose and hosted traffic. No hosted writes, operator session, continuous collection, real receiver delivery, physical device or screen reader certification. A shared database outage can prevent evidence storage. A public empty list is valid. Review the [state matrix](../ux/states.md) before attributing an outage.

Use the demo and console disable flags to isolate an optional surface. Stop the lab with Ctrl+C. Pause published targets before removing catalog keys. For a shared layout regression, revert the merge on a branch with `git revert -m 1 <merge-sha>`, rerun both suites and integration, review and deploy the previous tested revision. Preserve stored history and evidence.
