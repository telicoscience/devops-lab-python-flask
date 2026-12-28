# ADR 0002 · Operator boundary and monitor storage

One deployment serves one trusted team. The optional control plane is enabled only with a password hash. Vercel previews have no operator configuration. The existing lab token grants no control-plane rights. Use HTTPS. Give automation a separate read-only token. Never reuse a token or forward cookies to targets.

Use an allowlist of catalog keys. No user-supplied URL is fetched. Probing and network enforcement belong to #16. Store monitors separately from legacy documents. Unique slot numbers enforce a maximum of 20 unarchived monitors across workers. Archive removes the slot, makes the document immutable and preserves history. Partial uniqueness prevents duplicate live targets. PATCH compares versions atomically. Dates are UTC. Private visibility is the default.

Login accepts JSON only with same-origin browser policy. Limit to five attempts per source address per fixed minute. Behind a shared proxy, the limit may cover multiple users. Session cookies are random, Secure, HttpOnly and SameSite Strict. Store only their digest and expire sessions after 30 minutes. Check expiry on every request independently of MongoDB TTL cleanup. Require a CSRF header for mutations. Logout revokes the session server-side.

## Operation

Generate a hash locally with `python -c 'from getpass import getpass; from werkzeug.security import generate_password_hash; print(generate_password_hash(getpass()))'`. Store the result as PULSEOPS_OPERATOR_HASH in a secret manager. Configure PULSEOPS_TARGET_KEYS as comma-separated approved labels such as web,api. Optionally set PULSEOPS_READ_TOKEN to a distinct random secret. Ensure the existing MongoDB account can create indexes. Run `flask --app wsgi init-monitors` twice for verification. The first database access also ensures indexes. Never enable these credentials in a public preview.

See [OpenAPI](../openapi.yaml). To roll back, unset the operator hash, restart the web service and retain collections. Revoke active sessions before re-enabling access. No collector is started by the web process.
