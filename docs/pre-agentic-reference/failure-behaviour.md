## What happens when one source is down?

NexusPay MCP is designed to keep GitHub, Notion and HubSpot independently usable. Each source operation is bounded by a deadline; failure of one integration does not prevent calls to the others. The `status` tool checks all three concurrently. A failed source is explicitly identified; missing evidence is never represented as an empty successful result.

Example degraded status (illustrative):

```json
{
  "ok": false,
  "status": "partial",
  "complete": false,
  "missing_sources": ["notion"],
  "sources": {
    "github": {"ok": true, "status": "ok", "source": "github", "data": {"reachable": true}},
    "notion": {"ok": false, "status": "unavailable", "source": "notion", "reason": "rate_limited", "retry_after": 90},
    "hubspot": {"ok": true, "status": "ok", "source": "hubspot", "data": {"reachable": true}}
  }
}
```

| Failure | Behaviour |
|---|---|
| Missing or invalid token | `auth_failed`; no retry |
| Permission denied (non-rate-limit 403) | `permission_denied`; no retry |
| Missing resource (404) | `not_found`; no retry |
| Timeout | `timeout`; one retry for reads, within budget |
| 5xx | `upstream_error`; one retry for reads, within budget |
| Other network/API failures | `upstream_error`; no automatic retry except as above |
| 429 / GitHub rate-limit 403 | `rate_limited`; no inline retry; cooldown respected across client instances in this process |

A request attempt is limited to 3 seconds and the entire HTTP request/retry sequence to 7 seconds. Each source operation is bounded to 8 seconds. Read-only POST searches are explicitly classified as reads; writes are never automatically retried. A timed-out write may have reached the upstream system and must be reconciled before another attempt. `retry_after` is seconds until the local cooldown expires, calculated from the upstream headers when available; otherwise a conservative 60-second policy applies. A cooldown is not a circuit breaker or distributed rate limiter. In-flight concurrent requests can still reach an upstream before a rate-limit response is observed.

A missing source token does not prevent server startup; the relevant source reports `auth_failed` on use. Configure credentials through local environment variables or a gitignored `.env` file. The server is intended for a local, single-user read-only MVP, not multi-tenant authorisation. Use least-privilege upstream credentials. The status tool checks availability of its probe endpoints, not every permission or data record.

Source errors contain a stable reason and optional retry information, not tokens, upstream error bodies or stack traces. Permission errors are enforced by the server-side access control decorator before external calls. Do not use the LLM as an authorisation boundary. A consumer must check `complete` and each source's status before drawing conclusions or recommending actions. If a source is unavailable, report the missing evidence and avoid claims that depend on it.

### Testing

Run all offline regression tests from the repository root using the project virtual environment:

```bash
env PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Failure isolation tests use mocked upstream HTTP responses, not live mutations. Each source is tested against rate limiting, slow responses, 500 responses and bad credentials while the other sources remain responsive. A separate read-only live smoke test is required before release. Record actual test results in the engineering journal; do not treat expected outcomes as observed evidence.

### Known limitations

The cooldown and request deadlines are process-local; no distributed rate limiter, circuit breaker, persistent connection pooling or multi-tenant identity model is included in v1.0. Pagination and nested content limitations of existing client methods remain. The tool layer exposes bounded partial status; an agent, evaluation harness and Logfire integration are follow-on work, not release prerequisites.
