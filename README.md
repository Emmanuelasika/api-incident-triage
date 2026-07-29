<div align="center">

# IncidentLens

**From sanitized evidence to an owned, auditable incident.**

[![CI](https://github.com/Emmanuelasika/IncidentLens/actions/workflows/ci.yml/badge.svg)](https://github.com/Emmanuelasika/IncidentLens/actions/workflows/ci.yml)
[![Pages](https://github.com/Emmanuelasika/IncidentLens/actions/workflows/pages.yml/badge.svg)](https://emmanuelasika.github.io/IncidentLens/)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Version](https://img.shields.io/badge/version-2.0.0-f59e0b.svg)](CHANGELOG.md)

</div>

IncidentLens is an interactive incident triage workspace for support and
reliability teams. It sanitizes operational evidence, classifies the failure,
opens an owned incident, guards workflow transitions, links the correct
runbook, and preserves a safe audit history.

**[Explore the interactive project site →](https://emmanuelasika.github.io/IncidentLens/)**

## Why it exists

An incident report should answer more than “what failed?” IncidentLens records:

- what the system observed;
- what evidence is safe to share;
- which failure class and priority apply;
- who owns the investigation;
- what action should happen next;
- how the incident changed over time;
- whether the same fingerprint is recurring.

## Architecture

```mermaid
flowchart LR
  A[Operational evidence] --> B[Recursive redaction]
  B --> C[Deterministic diagnosis]
  C --> D[Incident ledger]
  D --> E[Guarded state machine]
  D --> F[Runbook]
  E --> G[Audit timeline]
  D --> H[Recurring fingerprints]
```

## Implemented capabilities

- Recursive secret redaction across evidence headers, nested values, and notes.
- Classification for authentication, throttling, upstream, latency, and request
  contract failures.
- Impact- and environment-aware priority calibration.
- Safe fingerprints that exclude volatile correlation details.
- Persistent SQLite/WAL incident and event ledgers.
- Ownership plus guarded `new → investigating → monitoring → resolved` states.
- Five inspectable runbooks and Markdown engineering exports.
- Operational metrics and recurring-fingerprint discovery.
- Explicit human approval requirement for customer communication.

## Quick start

```bash
git clone https://github.com/Emmanuelasika/IncidentLens.git
cd IncidentLens
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload
```

Open `http://localhost:8000` for the incident queue or `/docs` for the API.

```bash
curl -sX POST http://localhost:8000/api/incidents \
  -H 'content-type: application/json' \
  -d '{"owner":"platform-support","evidence":{"symptom":"Requests return 429 after a traffic spike","status_code":429,"request_id":"req_demo","environment":"production"}}'
```

## Quality gates

```bash
python -m ruff check .
python -m compileall -q app
python -m pytest -q
docker build -t incidentlens .
```

GitHub Actions verifies Python 3.11/3.12, tests, linting, container construction,
the live `/health` endpoint, and Pages deployment. See
[the architecture note](docs/architecture.md), [security policy](SECURITY.md),
and [contribution guide](CONTRIBUTING.md).

## Production boundaries

Real use requires authenticated tenancy, role-based incident access, encrypted
evidence storage, retention controls, monitored migrations, durable backups,
and an approved communications integration.

Released under the [MIT License](LICENSE).
