# Upstream or transient failure

1. Capture request ID, timestamp, status code, and region when available.
2. Retry only safe idempotent work with a capped exponential backoff.
3. Check the provider status page and local dependency health.
4. Escalate a concise evidence packet if impact persists.
