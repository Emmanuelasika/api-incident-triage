# Rate limit

1. Capture response headers, request ID, traffic pattern, and retry count.
2. Honor server guidance and use exponential backoff with jitter for idempotent requests.
3. Bound retry budgets; avoid retry storms.
4. Review workload shaping, batching, caching, or concurrency controls before raising limits.
