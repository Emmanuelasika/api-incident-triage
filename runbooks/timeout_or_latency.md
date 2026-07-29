# Timeout or latency

1. Record p50/p95 latency, request size, timeout setting, and retry count.
2. Reproduce using a minimal redacted input.
3. Reduce payload/context and use deadlines appropriate to the product interaction.
4. Escalate sustained regressions with request IDs and timestamps.
