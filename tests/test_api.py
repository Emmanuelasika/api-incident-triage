import pytest
from fastapi.testclient import TestClient

import app.main as main
from app.core import Evidence, diagnose, redact
from app.store import IncidentStore


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "store", IncidentStore(tmp_path / "incidentlens.sqlite3"))
    return TestClient(main.app)


def incident_payload(**evidence_overrides):
    evidence = {
        "symptom": "Requests return 429 after a traffic spike",
        "status_code": 429,
        "request_id": "req_demo",
        "environment": "production",
    }
    evidence.update(evidence_overrides)
    return {"evidence": evidence, "owner": "platform-support"}


def test_recursive_redaction_covers_headers_and_text():
    safe = redact(
        {
            "authorization": "Bearer secret",
            "nested": {"message": "api_key=do-not-store", "token": "hidden"},
        }
    )
    assert safe["authorization"] == "[REDACTED]"
    assert "do-not-store" not in str(safe)
    assert safe["nested"]["token"] == "[REDACTED]"


def test_rate_limit_diagnosis_is_actionable_and_safe():
    result = diagnose(
        Evidence(
            symptom="Bearer sk_secretvalue123 requests hit rate limit",
            status_code=429,
            request_id="req_1",
        )
    )
    assert result["classification"] == "rate_limit"
    assert result["priority"] == "P2"
    assert "sk_secretvalue123" not in str(result)
    assert len(result["next_actions"]) == 3


def test_high_impact_escalates_priority():
    result = diagnose(
        Evidence(symptom="dashboard is slow", latency_ms=20_000, customer_impact="high")
    )
    assert result["priority"] == "P1"


def test_create_incident_persists_sanitized_diagnosis(client):
    response = client.post(
        "/api/incidents",
        json=incident_payload(symptom="Bearer sk_never_store_123456 hit rate limit"),
    )
    assert response.status_code == 201
    incident = response.json()
    assert incident["status"] == "new"
    assert incident["owner"] == "platform-support"
    assert "sk_never_store" not in str(incident)
    assert incident["events"][0]["action"] == "created"


def test_filter_and_detail_workflow(client):
    created = client.post("/api/incidents", json=incident_payload()).json()
    rows = client.get("/api/incidents?status=new").json()["incidents"]
    assert any(row["id"] == created["id"] for row in rows)
    assert client.get(f"/api/incidents/{created['id']}").status_code == 200


def test_guarded_transition_is_audited_and_redacted(client):
    created = client.post("/api/incidents", json=incident_payload()).json()
    response = client.post(
        f"/api/incidents/{created['id']}/transitions",
        json={
            "status": "investigating",
            "actor": "on-call",
            "note": "Checked Bearer sk_do_not_store_123456",
            "owner": "incident-commander",
        },
    )
    assert response.status_code == 200
    detail = client.get(f"/api/incidents/{created['id']}").json()
    assert detail["owner"] == "incident-commander"
    assert detail["status"] == "investigating"
    assert "sk_do_not_store" not in str(detail["events"])


def test_invalid_transition_returns_conflict(client):
    created = client.post("/api/incidents", json=incident_payload()).json()
    response = client.post(
        f"/api/incidents/{created['id']}/transitions",
        json={"status": "monitoring", "actor": "agent", "note": "Skip investigation"},
    )
    assert response.status_code == 409


def test_metrics_identify_recurring_fingerprints(client):
    client.post("/api/incidents", json=incident_payload(request_id="req_1"))
    client.post("/api/incidents", json=incident_payload(request_id="req_2"))
    metrics = client.get("/api/metrics").json()
    assert metrics["total_incidents"] == 2
    assert metrics["recurring_fingerprints"][0]["count"] == 2


def test_runbooks_are_listed_and_retrievable(client):
    rows = client.get("/api/runbooks").json()["runbooks"]
    assert len(rows) == 5
    response = client.get("/api/runbooks/rate_limit")
    assert response.status_code == 200
    assert "exponential backoff" in response.text


def test_export_contains_safe_operational_handoff(client):
    created = client.post("/api/incidents", json=incident_payload()).json()
    response = client.get(f"/api/incidents/{created['id']}/export")
    assert response.status_code == 200
    assert "# Incident" in response.text
    assert "Customer communication requires human approval" in response.text


def test_unknown_resources_return_404(client):
    assert client.get("/api/incidents/inc_missing").status_code == 404
    assert client.get("/api/runbooks/not_real").status_code == 404
