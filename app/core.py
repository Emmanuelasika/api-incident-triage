"""Pure diagnosis, redaction, and priority logic for API incidents."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any, Mapping

from pydantic import BaseModel, Field

SECRET_KEYS = frozenset({"authorization", "api_key", "apikey", "password", "secret", "token"})
SECRET_PATTERN = re.compile(
    r"\b(sk-[A-Za-z0-9_-]{8,}|Bearer\s+[A-Za-z0-9._-]+|(?:api[_-]?key|password|token)\s*[:=]\s*\S+)\b",
    re.IGNORECASE,
)


class Evidence(BaseModel):
    symptom: str = Field(min_length=5, max_length=2_000)
    status_code: int | None = Field(default=None, ge=100, le=599)
    request_id: str | None = Field(default=None, max_length=120)
    latency_ms: int | None = Field(default=None, ge=0)
    retry_count: int = Field(default=0, ge=0, le=100)
    customer_impact: str = Field(default="medium", pattern=r"^(low|medium|high)$")
    environment: str = Field(default="unknown", pattern=r"^(development|staging|production|unknown)$")
    method: str | None = Field(default=None, max_length=20)
    endpoint: str | None = Field(default=None, max_length=500)
    region: str | None = Field(default=None, max_length=80)
    headers: dict[str, Any] = Field(default_factory=dict)


@dataclass(frozen=True)
class Rule:
    classification: str
    title: str
    priority: str
    confidence: str
    next_actions: tuple[str, ...]


def redact(value: Any, *, key: str | None = None) -> Any:
    if key and key.lower().replace("-", "_") in SECRET_KEYS:
        return "[REDACTED]"
    if isinstance(value, str):
        return SECRET_PATTERN.sub("[REDACTED]", value)
    if isinstance(value, list):
        return [redact(item) for item in value]
    if isinstance(value, Mapping):
        return {str(child): redact(item, key=str(child)) for child, item in value.items()}
    return value


def classify(evidence: Evidence) -> Rule:
    symptom = evidence.symptom.lower()
    status = evidence.status_code
    if status in (401, 403) or any(term in symptom for term in ("unauthorized", "forbidden", "authentication")):
        return Rule(
            "authentication_or_authorization",
            "Authentication or authorization failure",
            "P1",
            "high",
            (
                "Verify credential environment, project, role, and scope without requesting the raw secret.",
                "Capture request ID and UTC timestamp for the authorization trace.",
                "Rotate credentials if exposure is suspected.",
            ),
        )
    if status == 429 or "rate limit" in symptom:
        return Rule(
            "rate_limit",
            "Rate limit or concurrency pressure",
            "P2",
            "high",
            (
                "Honor Retry-After and apply bounded exponential backoff with jitter.",
                "Measure request volume and concurrency before requesting a limit change.",
                "Check batching, caching, and workload shaping opportunities.",
            ),
        )
    if status is not None and status >= 500:
        return Rule(
            "upstream_or_transient",
            "Upstream or transient server failure",
            "P2",
            "high",
            (
                "Retry idempotent work only with a capped budget.",
                "Correlate request ID, UTC timestamp, region, and provider status.",
                "Preserve a sanitized minimal reproduction for escalation.",
            ),
        )
    if (evidence.latency_ms or 0) > 15_000 or any(term in symptom for term in ("timeout", "slow", "latency")):
        return Rule(
            "timeout_or_latency",
            "Latency or timeout regression",
            "P2",
            "medium",
            (
                "Measure p50, p95, and p99 rather than relying on one sample.",
                "Reduce request size and isolate slow downstream work.",
                "Set explicit timeout and cancellation budgets.",
            ),
        )
    return Rule(
        "invalid_request_or_context",
        "Request contract or context failure",
        "P3",
        "medium" if status is not None else "low",
        (
            "Create a minimum reproducible sanitized request.",
            "Validate endpoint, method, schema, content type, and size limits.",
            "Attach the exact sanitized error and request ID if escalation is required.",
        ),
    )


def diagnose(evidence: Evidence) -> dict[str, Any]:
    rule = classify(evidence)
    safe_evidence = redact(evidence.model_dump())
    priority = rule.priority
    observations = []
    if evidence.customer_impact == "high":
        priority = "P1"
        observations.append("High customer impact raises severity to P1.")
    if evidence.environment == "production" and priority == "P3":
        priority = "P2"
        observations.append("Production impact raises the minimum severity to P2.")
    observations.append(
        "A correlation ID is available for escalation."
        if evidence.request_id
        else "No request ID supplied; capture one during the next reproduction."
    )
    fingerprint_source = {
        key: value
        for key, value in safe_evidence.items()
        if key not in {"request_id", "retry_count", "latency_ms"}
    }
    fingerprint = hashlib.sha256(
        json.dumps(fingerprint_source, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()[:16]
    return {
        "classification": rule.classification,
        "title": rule.title,
        "priority": priority,
        "confidence": rule.confidence,
        "fingerprint": fingerprint,
        "safe_evidence": safe_evidence,
        "observations": observations,
        "next_actions": list(rule.next_actions),
        "runbook": f"runbooks/{rule.classification}.md",
        "customer_update_requires_approval": True,
    }
