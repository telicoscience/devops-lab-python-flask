# Incident notifications · outbox policy

Incident transitions (`opened` and `resolved`) are persisted to the `notifications` collection inside the same idempotent projection pass as `incidents`. A unique compound index on `(incident_id, event, channel)` prevents duplicate notifications across worker restarts, concurrent reconciliation and crash replays.

Brief failures below the three-failure opening threshold never open an incident and enqueue zero notifications.

## Delivery, backoff and uncertain outcomes

The worker dispatches due `pending` rows after monitor collection finishes. Dispatch runs inside an isolated error boundary so receiver outages, slow responses or unexpected exceptions never interrupt probing or incident reconciliation.

- **Deduplication and fencing**: Each attempt claims a 15-second lease and sends an `Idempotency-Key` header (`<incident_id>:<event>:<channel>`) with sanitized JSON metadata only (no credentials, private URLs or response bodies).
- **Bounded backoff**: Retryable failures (HTTP 408/429/5xx, DNS or pre-connect errors) back off exponentially (`15s, 30s, 60s, 120s`, capped at `300s`) up to 5 attempts before transitioning to `dead`. Permanent HTTP 4xx failures move directly to `dead`.
- **Uncertain delivery**: If a connection drops or times out after request transmission begins, the notification is recorded as `uncertain` (`next_attempt=null`) rather than blindly resent, avoiding silent duplicate alerts.

## Configuration and rollback

Set `PULSEOPS_NOTIFY_URL` on the worker to enable HTTP dispatch (start with a local controlled receiver in tests). Leaving `PULSEOPS_NOTIFY_URL` unset or setting `PULSEOPS_NOTIFY_DISABLED=1` disables outbound dispatch while retaining pending events in `notifications` for later draining.

Run `python -m pytest -q tests/test_notifications.py tests/test_journeys.py` to exercise the controlled local receiver, failure isolation and rollback behavior.
