# PulseOps delivery roadmap

[Project overview](../README.md) · [Architecture decisions](adr/0001-pulseops.md) · [Live tracker](https://github.com/telicoscience/devops-lab-python-flask/issues/1)

The initial plan covers **8 sprints, 29 issues and 54 tasks**. GitHub issues track current status, dependencies, test evidence and rollback instructions. This document defines the outcomes. Sprint 4 is the first end-to-end demonstration.

## Sprint 1 · Reproduce the Flask baseline

Start with #2 and #3. Then work through #4 → #5 and #6 → #7 → #8 → #9. The AWS workflow already uses manual dispatch. Verify approved revisions and Vercel preview isolation separately.

**S1.01–S1.11** · 11 tasks

- [#1 PulseOps roadmap · Python DevOps Lab and service monitoring](https://github.com/telicoscience/devops-lab-python-flask/issues/1)
- [#2 Separate documentation, CI and AWS releases](https://github.com/telicoscience/devops-lab-python-flask/issues/2)
- [#3 Make the Python test suite reproducible and independent](https://github.com/telicoscience/devops-lab-python-flask/issues/3)
- [#4 Define the HTTP contract and cover unsupported methods](https://github.com/telicoscience/devops-lab-python-flask/issues/4)
- [#5 Restrict record access and remove debug defaults](https://github.com/telicoscience/devops-lab-python-flask/issues/5)
- [#6 Build a standalone non-root image and verify the startup command](https://github.com/telicoscience/devops-lab-python-flask/issues/6)
- [#7 Make the Compose environment repeatable with a real MongoDB](https://github.com/telicoscience/devops-lab-python-flask/issues/7)
- [#8 Add pull request checks for Python, Docker and integration tests](https://github.com/telicoscience/devops-lab-python-flask/issues/8)
- [#9 Expose separate liveness and readiness checks](https://github.com/telicoscience/devops-lab-python-flask/issues/9)

**Acceptance** — Run the lookup test alone and the suite in reverse order. Start a non-root image without source mounts. Recreate the containers and read back synthetic data. During local database loss, liveness stays 200 while readiness moves 200 → 503 → 200.

## Sprint 2 · Collect HTTP checks

After #5 and #9, introduce private monitors, authenticated management, approved destinations and a separate worker.

**S2.01–S2.08** · 8 tasks

- [#14 Define monitor ownership and storage](https://github.com/telicoscience/devops-lab-python-flask/issues/14)
- [#15 Manage monitors through authenticated endpoints](https://github.com/telicoscience/devops-lab-python-flask/issues/15)
- [#16 Probe approved targets with bounded execution](https://github.com/telicoscience/devops-lab-python-flask/issues/16)
- [#17 Make collection resilient to restarts](https://github.com/telicoscience/devops-lab-python-flask/issues/17)

**Acceptance** — Two workers competing for one scheduled window produce one observation. A restart recovers abandoned work, and a paused monitor stays idle.

## Sprint 3 · Explain incidents and gaps

Use the persisted checks from #17 to derive transitions and time-window summaries.

**S3.01–S3.06** · 6 tasks

- [#18 Open and resolve one incident per outage](https://github.com/telicoscience/devops-lab-python-flask/issues/18)
- [#19 Report coverage separately from availability](https://github.com/telicoscience/devops-lab-python-flask/issues/19)

**Acceptance** — Replay one success, four failures and two successes. Verify one incident, 3/7 successful checks and 7/7 coverage. Repeat with a gap, duplicated samples and a restart.

## Sprint 4 · Demonstrate the MVP

Build the read-only view and operator console on the Sprint 3 summaries. Complete #22 before testing the full journey in #23.

**S4.01–S4.07** · 7 tasks

- [#20 Publish an accessible read-only service status](https://github.com/telicoscience/devops-lab-python-flask/issues/20)
- [#21 Provide an operator console](https://github.com/telicoscience/devops-lab-python-flask/issues/21)
- [#22 Deliver deduplicated incident notifications](https://github.com/telicoscience/devops-lab-python-flask/issues/22)
- [#23 Replay a synthetic incident without server writes](https://github.com/telicoscience/devops-lab-python-flask/issues/23)

**Acceptance** — A visitor can replay the synthetic incident in under two minutes without credentials or server writes. An operator can pause and resume a monitor. The local notification receiver sees one opening and one resolution in the backend test.

## Sprint 5 · Diagnose the monitor

Use the working MVP to measure API, database and collector behavior separately.

**S5.01–S5.05** · 5 tasks

- [#12 Add request telemetry and a practical troubleshooting guide](https://github.com/telicoscience/devops-lab-python-flask/issues/12)
- [#24 Expose private metrics and provision local dashboards](https://github.com/telicoscience/devops-lab-python-flask/issues/24)

**Acceptance** — Stop a local worker, then simulate a database failure separately. Use sanitized logs and dashboards to distinguish both cases from target downtime. Document workload, request rate, error ratio and p95.

## Sprint 5.5 · Connect the workload and the interface

This additional review covers 43 tasks in [tracker #1](https://github.com/telicoscience/devops-lab-python-flask/issues/1). Start with shared navigation #46 and the reference service #48. Explain the original Flask API on Home #47, then distinguish observed evidence #49 from replay #51. Guide operators through publication #50, consolidate failure states #52 and verify both journeys #53.

[PR #54](https://github.com/telicoscience/devops-lab-python-flask/pull/54) · [Issue links, commits and decision](reports/sprint-5-5.md) · [Screenshots](ux/README.md)

## Sprint 6 · Prepare infrastructure as code

Keep Vercel and Atlas. Run the [offline Terraform lab](operations/portfolio.md) and review the [zero-AWS decision](adr/0003-portfolio.md). Future release exercises should stay local.

**S6.01–S6.05** · 5 tasks

- [#25 Select a deployment topology and validate Terraform](https://github.com/telicoscience/devops-lab-python-flask/issues/25)
- [#26 Model AWS services and estimate operating cost](https://github.com/telicoscience/devops-lab-python-flask/issues/26)

**Acceptance** — Format and validate Terraform with dummy inputs and no provisioning. Review network boundaries, IAM roles, secret references and teardown costs. Keep real deployment optional.

## Sprint 7 · Release and recover

Use #10 and #11 for artifact identity and configuration. Complete #27 before #13. Keep web readiness and worker freshness as separate release checks.

**S7.01–S7.06** · 6 tasks

- [#10 Scan and trace the exact release image](https://github.com/telicoscience/devops-lab-python-flask/issues/10)
- [#11 Align Flask, ECR and ECS Fargate configuration](https://github.com/telicoscience/devops-lab-python-flask/issues/11)
- [#13 Practice release rollback and publish a recovery report](https://github.com/telicoscience/devops-lab-python-flask/issues/13)
- [#27 Gate web and worker promotion independently](https://github.com/telicoscience/devops-lab-python-flask/issues/27)

**Acceptance** — Block a failed scan, validate the port mapping offline and restore a known-good local digest after a controlled regression. Record detection and recovery times and verify data integrity.

## Sprint 8 · Publish verifiable portfolio evidence

Prepare a standalone walkthrough with optional approved EduTrack targets. Label local, simulated and deployed capabilities individually.

**S8.01–S8.06** · 6 tasks

- [#28 Document a reproducible recruiter demo](https://github.com/telicoscience/devops-lab-python-flask/issues/28)
- [#29 Prepare a release candidate with evidence](https://github.com/telicoscience/devops-lab-python-flask/issues/29)

**Acceptance** — A reviewer can follow the setup from a clean clone, inspect the demo and reproduce recovery. Verify links, keyboard access and synthetic backup restoration. Require evidence of ongoing collection before advertising live monitoring.

## Evidence for every sprint

Link the reviewed commit or PR, commands, environment, expected result, observed result and rollback steps. Use synthetic records and scrub logs. Keep partial work open and identify checks that could not run. Mark AWS operations separately from local exercises.
