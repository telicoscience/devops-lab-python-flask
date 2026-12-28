# Collector runbook

Install with `python -m pip install -r requirements-dev.txt`. From the repository root run `make test` and `python -m pytest -q tests --reverse`. The loopback fixture in tests/test_worker.py simulates slow, healthy, oversized, redirect and disconnected services. It is never in the runtime catalog.

Follow [local setup](local-stack.md) and [operator setup](adr/0002-monitor-storage.md). Set PULSEOPS_TARGET_KEYS on the API to reviewed aliases. Supply PULSEOPS_CATALOG only to the collector as a JSON mapping from each alias to an array of three strings (DNS hostname, approved public IPv4, /health/live or /health/ready). Use only services you own. Empty configuration permits no probes. Disable a destination by removing the key and restarting all collectors. Pause the monitor before rotating the pin.

Proposed Compose commands for an operator-configured local lab:

    docker compose up -d --wait api
    docker compose run --rm worker python -m application.worker --once
    docker compose --profile collect up -d --scale worker=2
    docker compose --profile collect logs --tail 20 worker
    docker compose --profile collect stop worker

The application restricts outbound probes to exact numeric peers on 443 after checking DNS and verifies TLS using the approved hostname. No proxies, redirects, user URLs or body storage. Before hosting, also enforce default-deny network egress with exceptions for trusted DNS, the database and the approved pins. Compose alone is not a firewall. A policy mismatch or absent catalog entry leaves a gap. DNS, TLS, HTTP, size and transport failures count as observations. Four concurrent children per worker, each with a hard deadline including startup and a 64 KiB body limit.

Run on synchronized UTC clocks. A random 15-second lease fences each attempt. An atomic monitor update advances the schedule and stages the result. Restart drains this slot idempotently before claiming again. Missed windows remain empty. PATCH invalidates leases. No data drop or TTL migration. Stop the workers before rolling back. The integration script uses a disposable Compose database, a forced process exit and competing replacement processes. Never point it at hosted data.
