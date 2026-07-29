# Architecture

```text
operational evidence
        │
        ▼
recursive redaction ──► deterministic diagnosis ──► incident claim
                                                       │
                       ┌───────────────────────────────┼──────────────┐
                       ▼                               ▼              ▼
                 guarded states                    runbook       safe export
                       │
                       ▼
                  audit events ──► recurring-fingerprint metrics
```

## Invariants

- Unsanitized evidence and transition notes are never persisted.
- State transitions must follow the explicit workflow.
- Every incident mutation appends an actor and timestamp to the audit history.
- Customer communication remains outside the system and requires human
  approval.
- Fingerprints exclude volatile request IDs, retry counts, and latency samples.
