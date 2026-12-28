# ADR 0001 · PulseOps monitoring architecture

**Date** 2026-12-28 · **Status** Proposed for the MVP  
[Overview](../../README.md) · [Delivery plan](../roadmap.md)

## Context

The deployed Flask lab exposes separate process and MongoDB probes. It also contains a legacy record API that handles personal fields. A useful monitor needs scheduled observations, a reliable account of missed checks and a public demonstration that cannot affect real targets. The decisions below guide implementation. They do not certify deployment.

## 1. Share one codebase across two processes

Keep a modular Flask application and a separately launched Python collector. Share domain rules and MongoDB adapters. Inject a clock and HTTP client for deterministic tests. Use Jinja and small browser scripts for the first dashboard.

Vercel remains the current HTTP host. Never start polling during module import or request processing. Run the worker locally in Compose first. A persistent worker or an external scheduler must own the production cadence. Decide between hosting options in Sprint 6 after checking cost, network access and scheduling limits.

**Consequence** — The API and worker can restart independently. Track collector heartbeat separately from API readiness. A process-local timer could disappear when a web instance stops or run twice when it scales.

## 2. Keep monitoring data separate from legacy records

Use dedicated collections for monitors, observations, incidents and notification deliveries. Use opaque identifiers and UTC timestamps. A unique index on monitor ID and scheduled time prevents duplicate observations. Expiring leases allow another worker to take over. Reject writes from workers that lost their lease.

Persist transitions in order, enforce at most one open incident per monitor and reconcile unfinished work after interruption. Use a durable notification outbox keyed by event and channel. Bound retries and record ambiguous delivery outcomes.

**Consequence** — MongoDB remains the only required database for the MVP. Measure document and index growth before enabling retention on raw checks. Preserve summaries and incident history. Test concurrent claims and recovery against a disposable real database.

## 3. Limit public access and outbound requests

Keep the hosted legacy record API behind `LAB_API_TOKEN`. The shared token cannot establish per-record ownership. Restrict legacy access while migrating away from CPF lookups. Never publish a masked user directory. Use synthetic fixtures in isolated tests.

Use authenticated operator sessions with CSRF protection for management. Operators select approved catalog keys. Validate effective destinations, restrict egress, disable redirects and bound request duration and response size. Keep local test targets in a separate profile.

Only publish explicitly selected monitor fields on the planned status page. Exclude credentials, private hosts, response bodies and personal data. The planned browser replay consumes a labeled synthetic fixture without contacting targets, creating incidents or sending alerts.

**Consequence** — Visitors can inspect behavior without a token. Adding a new destination requires an operator-reviewed catalog change.

## 4. Distinguish target failures from missing observations

Start with one check per minute, a five-second total deadline and HTTP 2xx as success. These are configurable defaults. Open an incident on the third consecutive failure and resolve it on the second consecutive success. Record the first observed failure separately from detection time.

A missing window breaks a streak. Mark observations stale after two intervals plus execution tolerance. Missing data alone cannot open or resolve an incident. Pausing suspends checks and preserves any open incident. Require fresh observations after resuming.

| Indicator | Definition |
| --- | --- |
| Sample availability | Successful checks divided by valid observations, including observed target failures in the denominator |
| Collection coverage | Observed windows divided by scheduled windows while active |
| Response latency | p95 of successful checks with the sample count and calculation method |

Show “No data” for an empty denominator or empty latency sample. For example, four successful checks out of four observed in ten scheduled windows yield 100% sample availability and 40% coverage. Always show both.

**Consequence** — The thresholds reduce alerts from brief fluctuations and delay detection. Revisit them after measuring actual collection times and missed windows.

## 5. Keep release evidence environment-specific

Build and test a single image, scan it and promote by digest. Align the web listener, container and service on port 5000. Gate promotion on health checks, public data boundaries and collector freshness. Record the previous image and rehearse rollback locally with synthetic records.

**Consequence** — An offline ECS task definition and a local rollback demonstrate preparation. Claims about live AWS behavior require separate deployment evidence. Revisit this decision if web and worker dependencies diverge enough to need separate images.
