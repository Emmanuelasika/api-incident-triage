from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_rate_limit_has_safe_action_and_redaction():
    response = client.post('/api/diagnose', json={'symptom':'Bearer sk_secretvalue123 request failed','status_code':429})
    data = response.json()
    assert data['classification'] == 'rate_limit'
    assert 'sk_secretvalue123' not in data['safe_evidence']['symptom']
    assert data['customer_update_requires_approval'] is True

def test_high_impact_escalates_priority():
    data = client.post('/api/diagnose', json={'symptom':'dashboard is slow','latency_ms':20000,'customer_impact':'high'}).json()
    assert data['priority'] == 'P1'
