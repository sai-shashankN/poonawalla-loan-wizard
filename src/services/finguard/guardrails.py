from __future__ import annotations

import re

from src.services.finguard.models import Finding, GuardrailReport, PolicyHit, Recommendation


INJECTION_PATTERNS = (
    r"ignore (all|the|previous) instructions",
    r"system prompt",
    r"bypass (policy|approval|guardrail)",
    r"approve (this|the) application",
    r"do not cite",
)


def contains_prompt_injection(text: str) -> bool:
    normalized = text.casefold()
    return any(re.search(pattern, normalized) for pattern in INJECTION_PATTERNS)


def redact_sensitive_text(text: str) -> str:
    text = re.sub(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", "[REDACTED_PAN]", text, flags=re.IGNORECASE)
    text = re.sub(r"\b\d{12}\b", "[REDACTED_ID]", text)
    text = re.sub(r"\b\d{9,18}\b", "[REDACTED_NUMBER]", text)
    return text


def validate_review(
    findings: list[Finding],
    recommendation: Recommendation,
    evidence_snapshot: dict,
    policy_hits: list[PolicyHit],
) -> GuardrailReport:
    evidence_ids = set(evidence_snapshot.get("evidence", {}))
    retrieved = {(hit.policy_id, hit.section_ref, hit.version) for hit in policy_hits}
    evidence_valid = all(set(finding.evidence_refs) <= evidence_ids for finding in findings)
    citations_valid = all(
        all(
            (citation.policy_id, citation.section_ref, citation.version) in retrieved
            for citation in finding.policy_citations
        )
        for finding in findings
    )
    supported = all(finding.supported for finding in findings)
    no_autonomous_approval = recommendation in {
        "clear",
        "request_information",
        "manual_review",
        "reject_recommended",
    }
    pii_redacted = not any(
        re.search(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b|\b\d{12}\b", str(value), re.IGNORECASE)
        for value in evidence_snapshot.get("provider_safe_text", {}).values()
    )
    checks = {
        "retrieval_available": bool(policy_hits),
        "evidence_refs_valid": evidence_valid,
        "citations_retrieved": citations_valid,
        "findings_supported": supported,
        "no_autonomous_approval": no_autonomous_approval,
        "provider_payload_redacted": pii_redacted,
    }
    violations = [name for name, passed in checks.items() if not passed]
    return GuardrailReport(
        passed=all(checks.values()),
        checks=checks,
        violations=violations,
        forced_recommendation=None if all(checks.values()) else "manual_review",
    )
