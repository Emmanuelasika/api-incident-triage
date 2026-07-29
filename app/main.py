"""API incident triage: safe diagnosis, ownership, and audit history."""
from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel, Field

from .core import Evidence, diagnose, redact
from .store import IncidentStore

ROOT = Path(__file__).parent.parent
RUNBOOKS = ROOT / "runbooks"
DATABASE = Path(os.getenv("INCIDENTLENS_DATABASE", str(ROOT / "incidentlens.sqlite3")))
store = IncidentStore(DATABASE)
app = FastAPI(title="API Incident Triage", version="2.0.0")

Status = Literal["new", "investigating", "monitoring", "resolved"]
ALLOWED_TRANSITIONS = {
    "new": frozenset({"investigating", "resolved"}),
    "investigating": frozenset({"monitoring", "resolved"}),
    "monitoring": frozenset({"investigating", "resolved"}),
    "resolved": frozenset(),
}


class IncidentInput(BaseModel):
    evidence: Evidence
    owner: str | None = Field(default=None, min_length=2, max_length=80)


class TransitionInput(BaseModel):
    status: Status
    actor: str = Field(min_length=2, max_length=80)
    note: str = Field(min_length=2, max_length=1_000)
    owner: str | None = Field(default=None, min_length=2, max_length=80)


def now() -> str:
    return datetime.now(UTC).isoformat()


@app.get("/health")
def health() -> dict[str, object]:
    return {"status": "ok", "redaction": "recursive", "persistence": "sqlite-wal", "runbooks": len(list(RUNBOOKS.glob("*.md")))}


@app.post("/api/diagnose")
def api_diagnose(evidence: Evidence) -> dict[str, object]:
    return diagnose(evidence)


@app.post("/api/incidents", status_code=201)
def create_incident(payload: IncidentInput) -> dict[str, object]:
    diagnosis = diagnose(payload.evidence)
    created_at = now()
    incident = {
        "id": f"inc_{uuid4().hex[:12]}",
        "fingerprint": diagnosis["fingerprint"],
        "classification": diagnosis["classification"],
        "title": diagnosis["title"],
        "priority": diagnosis["priority"],
        "confidence": diagnosis["confidence"],
        "status": "new",
        "owner": payload.owner,
        "created_at": created_at,
        "updated_at": created_at,
        "diagnosis": diagnosis,
    }
    store.create(incident)
    return store.get(incident["id"])


@app.get("/api/incidents")
def list_incidents(
    status: Status | None = None, limit: int = Query(default=50, ge=1, le=100)
) -> dict[str, object]:
    return {"incidents": store.list(limit, status)}


@app.get("/api/incidents/{incident_id}")
def get_incident(incident_id: str) -> dict[str, object]:
    incident = store.get(incident_id)
    if not incident:
        raise HTTPException(404, "Incident not found")
    return incident


@app.post("/api/incidents/{incident_id}/transitions")
def transition_incident(incident_id: str, transition: TransitionInput) -> dict[str, object]:
    current = store.get(incident_id)
    if not current:
        raise HTTPException(404, "Incident not found")
    if transition.status not in ALLOWED_TRANSITIONS[current["status"]]:
        raise HTTPException(409, f"Invalid transition: {current['status']} -> {transition.status}")
    updated = store.transition(
        incident_id,
        status=transition.status,
        owner=transition.owner,
        actor=transition.actor,
        note=redact(transition.note),
        updated_at=now(),
    )
    return updated


@app.get("/api/metrics")
def metrics() -> dict[str, object]:
    return store.metrics(now())


@app.get("/api/runbooks")
def list_runbooks() -> dict[str, object]:
    return {
        "runbooks": [
            {"slug": path.stem, "title": path.read_text(encoding="utf-8").splitlines()[0].removeprefix("# ")}
            for path in sorted(RUNBOOKS.glob("*.md"))
        ]
    }


@app.get("/api/runbooks/{slug}", response_class=PlainTextResponse)
def get_runbook(slug: str) -> str:
    if not slug.replace("_", "").isalnum():
        raise HTTPException(404, "Runbook not found")
    path = RUNBOOKS / f"{slug}.md"
    if not path.exists():
        raise HTTPException(404, "Runbook not found")
    return path.read_text(encoding="utf-8")


@app.get("/api/incidents/{incident_id}/export", response_class=PlainTextResponse)
def export_incident(incident_id: str) -> str:
    incident = get_incident(incident_id)
    diagnosis = incident["diagnosis"]
    actions = "\n".join(f"- {action}" for action in diagnosis["next_actions"])
    events = "\n".join(
        f"- {event['created_at']} — {event['actor']}: {event['action']} — {event['note']}"
        for event in incident["events"]
    )
    return f"""# Incident `{incident['id']}`

| Field | Value |
| --- | --- |
| Classification | {incident['classification']} |
| Priority | {incident['priority']} |
| Status | {incident['status']} |
| Confidence | {incident['confidence']} |
| Owner | {incident['owner'] or 'Unassigned'} |
| Fingerprint | `{incident['fingerprint']}` |

## Recommended actions

{actions}

## Audit timeline

{events}

Customer communication requires human approval.
"""


@app.get("/api/example")
def example() -> dict[str, object]:
    return diagnose(
        Evidence(
            symptom="Requests return 429 after a traffic spike",
            status_code=429,
            request_id="req_demo",
            retry_count=2,
            environment="production",
        )
    )


@app.get("/")
def home() -> FileResponse:
    return FileResponse(Path(__file__).parent / "static" / "index.html")
