# API Incident Triage

> An incident handoff should contain safe evidence, an owner, and the next
> decision—not a screenshot and “API broken, please investigate.”

[![CI](https://github.com/Emmanuelasika/api-incident-triage/actions/workflows/ci.yml/badge.svg)](https://github.com/Emmanuelasika/api-incident-triage/actions/workflows/ci.yml)
[![Incident walkthrough](https://img.shields.io/badge/open-incident_walkthrough-black?logo=githubpages&logoColor=white)](https://emmanuelasika.github.io/api-incident-triage/)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![MIT](https://img.shields.io/badge/license-MIT-111827)](LICENSE)

API Incident Triage is my answer to a common support failure mode: useful clues arrive
in fragments, secrets get copied into the wrong places, and engineering
receives a ticket without a clear owner or reproduction path.

It accepts operational evidence, removes secret-shaped data recursively,
classifies the failure, calculates priority, creates a stable fingerprint,
attaches a focused runbook, and records every ownership or state change in an
audit timeline.

**[Follow one 429 incident from first report to product fix →](https://emmanuelasika.github.io/api-incident-triage/#case-file)**

---

## Incident file IL-042

**Customer report**

> “Our imports stopped at 10:42 UTC. Retrying works for a minute and then every
> request returns 429. Here is our Authorization header…”

**What a weak handoff preserves**

- the alarming sentence;
- a copied bearer token;
- no measured impact;
- no request fingerprint;
- no owner;
- “please investigate.”

**What the triage record preserves**

```text
P2 · Rate limit or concurrency pressure
owner: platform-support
status: investigating
confidence: high
fingerprint: 9d13a1e7b2c84f01
request_id: req_7c19f2
authorization: [REDACTED]
next: inspect Retry-After, concurrency and bounded backoff
customer communication: HUMAN APPROVAL REQUIRED
```

That difference is the product.

## Where it fits

Use it for support escalations involving API failures, authentication,
rate limits, upstream errors, or latency—especially when several teams need the
same safe, structured account of what happened.

It is useful as:

- a runnable reference for an internal escalation intake service;
- a way to teach safe evidence handling and incident ownership;
- a reproducible classifier for common API support incidents;
- a source of recurring failure fingerprints for product feedback;
- a portfolio-sized example of joining support and reliability workflows.

It does **not** scrape production logs, page an on-call engineer, send customer
messages, or replace judgment. Every diagnosis is a hypothesis with confidence
and suggested checks.

## Reproduce the case file

```bash
git clone https://github.com/Emmanuelasika/api-incident-triage.git
cd api-incident-triage
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload
```

Create an incident with deliberately sensitive headers:

```bash
curl -s http://localhost:8000/api/incidents \
  -H 'content-type: application/json' \
  -d '{
    "owner": "platform-support",
    "evidence": {
      "symptom": "Imports return 429 after concurrency reaches 20",
      "status_code": 429,
      "request_id": "req_7c19f2",
      "environment": "production",
      "customer_impact": "high",
      "retries": 6,
      "headers": {
        "authorization": "Bearer customer-secret",
        "retry-after": "30"
      }
    }
  }' | python -m json.tool
```

Representative result:

```json
{
  "id": "inc_7b42c8a1",
  "classification": "rate_limit",
  "priority": "P2",
  "confidence": "high",
  "status": "new",
  "owner": "platform-support",
  "diagnosis": {
    "safe_evidence": {
      "request_id": "req_7c19f2",
      "headers": {
        "authorization": "[REDACTED]",
        "retry-after": "30"
      }
    },
    "runbook": "rate_limit",
    "requires_human_approval": true
  }
}
```

Move it into active investigation:

```bash
curl -s http://localhost:8000/api/incidents/inc_7b42c8a1/transitions \
  -H 'content-type: application/json' \
  -d '{
    "status":"investigating",
    "actor":"emmanuel",
    "owner":"platform-support",
    "note":"Confirmed Retry-After=30; measuring client concurrency."
  }'
```

The state machine rejects impossible shortcuts. A resolved incident cannot be
silently reopened, and every valid transition requires an actor and note.

## The evidence boundary

```mermaid
flowchart LR
    R["Raw report<br/>headers · notes · IDs"] --> X["Recursive redaction<br/>keys and values"]
    X --> D["Deterministic diagnosis<br/>class · priority · confidence"]
    D --> I["Incident ledger<br/>owner · status · fingerprint"]
    I --> T["Audited transitions"]
    I --> B["Focused runbook"]
    I --> M["Recurring issue metrics"]
```

Redaction happens before persistence. It walks nested dictionaries and lists,
checks secret-shaped keys, and also catches secret-shaped values. Request IDs
and operational context survive because they are needed for correlation.

Fingerprints exclude volatile details such as one request ID, retry count, or
latency sample. Two incidents with the same failure shape can therefore reveal
a recurring product problem without storing raw credentials.

## What the classifier actually decides

| Evidence | Classification | Default action |
| --- | --- | --- |
| `401` / `403` | Authentication or authorization | Check environment, project, role, scope, exposure and rotation. |
| `429` | Rate-limit pressure | Inspect `Retry-After`, concurrency, batching and bounded backoff. |
| `5xx` | Upstream or transient failure | Correlate IDs, region and provider status; retry only idempotent work. |
| High latency | Timeout or latency | Compare percentiles, payload size, downstreams and deadlines. |
| Other `4xx` | Invalid request or context | Build a minimal reproduction and validate schema, method and limits. |

Production plus high customer impact can raise priority. Classification remains
deterministic so an operator can read the rule, reproduce it, and disagree with
it constructively.

## Case study: fourteen “separate” 429 tickets

Support closes fourteen imports incidents over a month. Each request ID is
different, so a ticket search makes them look unrelated.

The triage service generates the same safe fingerprint for the shared shape:
production imports, `429`, concurrency pressure. `/api/metrics` surfaces the
recurrence count.

The support outcome is a resolved customer ticket. The product outcome is
better: add explicit concurrency guidance, return clearer limit headers, and
ship a bounded-backoff example in the SDK docs. The incident ledger becomes
evidence for prevention, not just a record of response.

## Runbooks in the repository

The five Markdown runbooks are part of the executable product:

- [authentication / authorization](runbooks/authentication_or_authorization.md)
- [rate limit](runbooks/rate_limit.md)
- [upstream / transient](runbooks/upstream_or_transient.md)
- [timeout / latency](runbooks/timeout_or_latency.md)
- [invalid request / context](runbooks/invalid_request_or_context.md)

They are available through the API and included in sanitized incident exports.

## API and repository guide

| Route | Operator use |
| --- | --- |
| `POST /api/diagnose` | Preview classification without opening an incident. |
| `POST /api/incidents` | Sanitize, diagnose and persist an owned record. |
| `GET /api/incidents` | Filter the queue by status. |
| `POST /api/incidents/{id}/transitions` | Record an audited state/owner change. |
| `GET /api/incidents/{id}/export` | Produce a safe engineering handoff. |
| `GET /api/metrics` | Find recurring fingerprints and queue distribution. |
| `GET /api/runbooks/{slug}` | Read the selected operational response. |

`app/core.py` owns redaction, classification and fingerprints.
`app/store.py` owns SQLite/WAL persistence and audit events.
`app/main.py` owns the HTTP contract and guarded state machine.

## Honest production boundary

Before real customer use I would add authenticated tenancy, RBAC, encrypted
storage, retention and deletion controls, migrations and backups, configurable
classification policy, source-system links, an approved pager integration, and
an explicitly reviewed communications workflow.

## Verification

```bash
python -m ruff check .
python -m compileall -q app
python -m pytest -q
docker build -t api-incident-triage .
```

CI repeats those checks on Python 3.11 and 3.12 and smoke-tests `/health` inside
the built container. See [architecture](docs/architecture.md),
[security](SECURITY.md), and [contributing](CONTRIBUTING.md).

Built by [Emmanuel Asika](https://github.com/Emmanuelasika), MIT licensed.
