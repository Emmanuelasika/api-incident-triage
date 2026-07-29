"""IncidentLens converts safe support evidence into consistent next actions.

It never attempts to diagnose from a secret-bearing payload and keeps customer
communication behind a human approval gate.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Literal

from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

app = FastAPI(title="IncidentLens", version="1.0.0")
SECRET = re.compile(r"(sk-[A-Za-z0-9_-]{8,}|Bearer\s+[A-Za-z0-9._-]+|api[_-]?key\s*[:=]\s*\S+)", re.I)


class Evidence(BaseModel):
    symptom: str = Field(min_length=5, max_length=800)
    status_code: int | None = Field(default=None, ge=100, le=599)
    request_id: str | None = Field(default=None, max_length=120)
    latency_ms: int | None = Field(default=None, ge=0)
    retry_count: int = Field(default=0, ge=0, le=10)
    customer_impact: Literal["low", "medium", "high"] = "medium"


def redact(value: str) -> str:
    return SECRET.sub("[REDACTED]", value)


def diagnose(e: Evidence) -> dict:
    symptom = redact(e.symptom)
    if e.status_code in (401, 403):
        kind, priority, action = "authentication_or_authorization", "P1", "Validate credential scope and account/project permissions; do not request a secret in chat."
    elif e.status_code == 429:
        kind, priority, action = "rate_limit", "P2", "Apply exponential backoff with jitter, honor Retry-After when present, and check concurrency."
    elif e.status_code and e.status_code >= 500:
        kind, priority, action = "upstream_or_transient", "P2", "Retry only idempotent work with a bounded budget; capture request ID and timestamps for escalation."
    elif e.latency_ms and e.latency_ms > 15000:
        kind, priority, action = "timeout_or_latency", "P2", "Reduce request size, set a bounded timeout, and inspect the latency distribution before increasing retries."
    else:
        kind, priority, action = "invalid_request_or_context", "P3", "Reproduce using a minimal redacted payload and validate the request contract before retrying."
    if e.customer_impact == "high" and priority != "P1": priority = "P1"
    return {"classification": kind, "priority": priority, "safe_evidence": {**e.model_dump(), "symptom": symptom},
            "next_action": action, "runbook": f"runbooks/{kind}.md", "customer_update_requires_approval": True}


@app.get("/health")
def health(): return {"status": "ok", "redaction": "enabled"}

@app.post("/api/diagnose")
def api_diagnose(evidence: Evidence): return diagnose(evidence)

@app.get("/api/example")
def example(): return diagnose(Evidence(symptom="Requests return 429 after a traffic spike", status_code=429, request_id="req_demo", retry_count=2))

@app.get("/")
def home(): return FileResponse(Path(__file__).parent / "static" / "index.html")
