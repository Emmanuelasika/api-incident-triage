# IncidentLens

A reliability and support lab that turns incident evidence into consistent diagnostics without treating customer support as an unstructured chat problem.

## What it demonstrates

- A typed diagnostic contract for authentication, bad requests, throttling, latency, and transient failures.
- A redaction boundary before evidence is returned or used in support workflows.
- Runbook-linked, reproducible next actions and priority calibration.
- Approval-gated customer updates: the system can prepare context, but a human owns communication.

## Run and test

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
pytest
```

Open http://localhost:8000 to use the diagnostic console. The sample includes a deliberately secret-shaped value to demonstrate redaction.

## Production extension points

Use an authenticated queue/store for incident records, connect telemetry using an allowlisted schema, add rate-limit header capture, and integrate a human-approved ticketing or CRM draft workflow. Do not persist raw secrets or customer payloads.
