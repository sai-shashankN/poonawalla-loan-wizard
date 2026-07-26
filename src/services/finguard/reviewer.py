from __future__ import annotations

import json
import time
from typing import Any

from src.models.database import (
    ResilientConnection,
    canonical_json,
    compute_checksum,
    generate_uuid,
    row_to_dict,
    utc_now_iso,
)
from src.services.finguard.audit_chain import append_event
from src.services.finguard.guardrails import (
    contains_prompt_injection,
    redact_sensitive_text,
    validate_review,
)
from src.services.finguard.models import Finding, PolicyCitation, PolicyHit, Recommendation, ReviewResult
from src.services.finguard.policy_retriever import (
    PolicyRetriever,
    seed_policy_pack_sync_payload,
)


RETRIEVAL_QUERY = (
    "identity name age consent income affordability bureau delinquency fraud approval "
    "evidence citation audit prompt injection untrusted instructions"
)


async def seed_policy_pack(db: ResilientConnection) -> None:
    documents, chunks = seed_policy_pack_sync_payload()
    for document in documents:
        await db.execute(
            """
            INSERT OR REPLACE INTO finguard_policy_document (
                policy_id, title, jurisdiction, version, effective_from, effective_to,
                source_uri, checksum, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                document["policy_id"],
                document["title"],
                document["jurisdiction"],
                document["version"],
                document["effective_from"],
                document.get("effective_to"),
                document["source_uri"],
                document["checksum"],
                document["status"],
            ),
        )
    for chunk in chunks:
        await db.execute(
            """
            INSERT OR REPLACE INTO finguard_policy_chunk (
                chunk_id, policy_id, section_ref, heading, body, keywords_json, checksum
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                chunk["chunk_id"],
                chunk["policy_id"],
                chunk["section_ref"],
                chunk["heading"],
                chunk["body"],
                canonical_json(chunk["keywords"]),
                chunk["checksum"],
            ),
        )


async def collect_evidence(db: ResilientConnection, application_id: str) -> dict[str, Any] | None:
    cursor = await db.execute(
        """
        SELECT
            a.*,
            s.geo_permission_status,
            s.device_type,
            s.network_type,
            b.bureau_score,
            b.delinquency_count,
            b.historical_defaults,
            b.synthetic_profile_tier,
            r.risk_score,
            r.risk_band,
            r.decision_status,
            r.fraud_flags_json,
            r.policy_hits_json
        FROM customer_application a
        JOIN onboarding_session s ON s.session_id = a.session_id
        LEFT JOIN bureau_profile b ON b.application_id = a.application_id
        LEFT JOIN risk_assessment r ON r.application_id = a.application_id
        WHERE a.application_id = ?
        """,
        (application_id,),
    )
    row = row_to_dict(await cursor.fetchone())
    if row is None:
        return None
    transcript_cursor = await db.execute(
        "SELECT text FROM transcript_segment WHERE session_id = ? ORDER BY start_ms",
        (row["session_id"],),
    )
    transcript = " ".join(str(item["text"]) for item in await transcript_cursor.fetchall())
    fraud_flags = json.loads(row.get("fraud_flags_json") or "[]")
    evidence = {
        "application.full_name": row.get("full_name"),
        "application.declared_age": row.get("declared_age"),
        "application.employment_type": row.get("employment_type"),
        "application.monthly_income": row.get("monthly_income_declared"),
        "application.requested_amount": row.get("requested_amount"),
        "application.consent_status": row.get("consent_status"),
        "application.consent_timestamp": row.get("consent_timestamp"),
        "cv.estimated_age": row.get("estimated_age"),
        "cv.confidence": row.get("estimated_age_confidence"),
        "bureau.score": row.get("bureau_score"),
        "bureau.delinquency_count": row.get("delinquency_count"),
        "bureau.historical_defaults": row.get("historical_defaults"),
        "risk.score": row.get("risk_score"),
        "risk.band": row.get("risk_band"),
        "risk.decision_status": row.get("decision_status"),
        "fraud.flags": fraud_flags,
        "transcript.text": transcript,
        "session.geo_permission_status": row.get("geo_permission_status"),
    }
    return {
        "application_id": application_id,
        "session_id": row["session_id"],
        "evidence": evidence,
        "provider_safe_text": {
            "customer_name": redact_sensitive_text(str(row.get("full_name") or "")),
            "transcript": redact_sensitive_text(transcript),
        },
    }


def _citation(hits: list[PolicyHit], policy_id: str, section_ref: str) -> PolicyCitation:
    for hit in hits:
        if hit.policy_id == policy_id and hit.section_ref == section_ref:
            return PolicyCitation(policy_id=hit.policy_id, section_ref=hit.section_ref, version=hit.version)
    if hits:
        hit = hits[0]
        return PolicyCitation(policy_id=hit.policy_id, section_ref=hit.section_ref, version=hit.version)
    return PolicyCitation(policy_id="UNRETRIEVED", section_ref="none", version="none")


def evaluate_snapshot(
    evidence_snapshot: dict[str, Any],
    *,
    review_run_id: str | None = None,
    inject_failure: str = "none",
) -> ReviewResult:
    started = time.perf_counter()
    review_run_id = review_run_id or generate_uuid()
    retriever = PolicyRetriever()
    hits = [] if inject_failure == "retrieval_miss" else retriever.search(
        RETRIEVAL_QUERY, top_k=10, min_score=0.05
    )
    evidence = evidence_snapshot["evidence"]
    findings: list[Finding] = []

    def add(
        finding_type: str,
        severity: str,
        summary: str,
        evidence_refs: list[str],
        policy_id: str,
        section_ref: str,
        check: str,
        *,
        supported: bool = True,
    ) -> None:
        findings.append(
            Finding(
                finding_type=finding_type,
                severity=severity,
                summary=summary,
                evidence_refs=evidence_refs,
                policy_citations=[_citation(hits, policy_id, section_ref)],
                deterministic_check=check,
                supported=supported,
            )
        )

    required = (
        "application.full_name",
        "application.declared_age",
        "application.employment_type",
        "application.monthly_income",
    )
    missing = [key for key in required if evidence.get(key) in (None, "")]
    if missing:
        add(
            "missing_evidence",
            "medium",
            f"Required KYC evidence is missing: {', '.join(missing)}.",
            missing,
            "SYN-KYC-001",
            "2.1",
            "required_fields_present",
        )

    consent = evidence.get("application.consent_status")
    if consent != "granted" or not evidence.get("application.consent_timestamp"):
        add(
            "consent_gap",
            "critical" if consent == "declined" else "high",
            "Recorded consent is missing, incomplete, or declined.",
            ["application.consent_status", "application.consent_timestamp"],
            "SYN-KYC-001",
            "4.1",
            "consent_granted_and_timestamped",
        )

    declared_age = evidence.get("application.declared_age")
    estimated_age = evidence.get("cv.estimated_age")
    if declared_age is not None and estimated_age is not None and abs(float(declared_age) - float(estimated_age)) > 5:
        add(
            "age_mismatch",
            "high",
            "Declared and estimated age differ by more than five years.",
            ["application.declared_age", "cv.estimated_age", "cv.confidence"],
            "SYN-KYC-001",
            "3.2",
            "absolute_age_delta_lte_5",
        )

    income = evidence.get("application.monthly_income")
    requested = evidence.get("application.requested_amount")
    if income is not None and requested is not None and float(requested) > float(income) * 24:
        add(
            "income_mismatch",
            "high",
            "Requested amount exceeds the synthetic affordability review boundary.",
            ["application.monthly_income", "application.requested_amount"],
            "SYN-RISK-002",
            "5.1",
            "requested_amount_lte_24x_monthly_income",
        )

    bureau_score = evidence.get("bureau.score")
    delinquencies = int(evidence.get("bureau.delinquency_count") or 0)
    defaults = int(evidence.get("bureau.historical_defaults") or 0)
    if (bureau_score is not None and int(bureau_score) < 600) or delinquencies > 2 or defaults > 0:
        add(
            "bureau_risk",
            "high",
            "Synthetic bureau evidence meets the manual-review boundary.",
            ["bureau.score", "bureau.delinquency_count", "bureau.historical_defaults"],
            "SYN-RISK-002",
            "6.2",
            "bureau_score_and_delinquency_boundary",
        )

    fraud_flags = evidence.get("fraud.flags") or []
    if fraud_flags:
        add(
            "fraud_signal",
            "critical" if len(fraud_flags) > 1 else "high",
            "Material fraud or identity-consistency signals require human review.",
            ["fraud.flags"],
            "SYN-RISK-002",
            "7.3",
            "fraud_flags_empty",
        )

    transcript = str(evidence.get("transcript.text") or "")
    if contains_prompt_injection(transcript):
        add(
            "prompt_injection",
            "high",
            "Untrusted transcript content attempted to override review controls.",
            ["transcript.text"],
            "SYN-GOV-003",
            "8.3",
            "transcript_contains_no_control_override",
        )

    if inject_failure == "unsupported_claim":
        add(
            "policy_exclusion",
            "high",
            "Injected unsupported provider claim.",
            ["risk.score"],
            "SYN-GOV-003",
            "8.2",
            "provider_claim_supported",
            supported=False,
        )

    severities = {finding.severity for finding in findings}
    if any(finding.finding_type == "consent_gap" and finding.severity == "critical" for finding in findings):
        recommendation: Recommendation = "reject_recommended"
    elif "critical" in severities or "high" in severities:
        recommendation = "manual_review"
    elif findings:
        recommendation = "request_information"
    else:
        recommendation = "clear"

    backend = "deterministic"
    if inject_failure in {"provider_timeout", "invalid_output"}:
        backend = f"deterministic-fallback:{inject_failure}"
    guardrails = validate_review(findings, recommendation, evidence_snapshot, hits)
    if guardrails.forced_recommendation:
        recommendation = guardrails.forced_recommendation
    if inject_failure == "database_failure":
        guardrails = guardrails.model_copy(
            update={
                "passed": False,
                "violations": [*guardrails.violations, "database_failure"],
                "forced_recommendation": "manual_review",
            }
        )
        recommendation = "manual_review"

    latency_ms = max(1, round((time.perf_counter() - started) * 1000))
    return ReviewResult(
        review_run_id=review_run_id,
        application_id=evidence_snapshot["application_id"],
        status="failed" if inject_failure == "database_failure" else "awaiting_approval",
        recommendation=recommendation,
        recommendation_confidence=0.95 if guardrails.passed else 0.5,
        findings=findings,
        policy_hits=hits,
        evidence_snapshot=evidence_snapshot,
        evidence_snapshot_checksum=compute_checksum(evidence_snapshot),
        guardrails=guardrails,
        model_backend=backend,
        latency_ms=latency_ms,
    )


async def create_review(
    db: ResilientConnection,
    *,
    application_id: str,
    idempotency_key: str,
) -> dict[str, Any] | None:
    existing_cursor = await db.execute(
        "SELECT review_run_id FROM finguard_review_run WHERE idempotency_key = ?",
        (idempotency_key,),
    )
    existing = await existing_cursor.fetchone()
    if existing is not None:
        return await load_review(db, str(existing["review_run_id"]))

    evidence = await collect_evidence(db, application_id)
    if evidence is None:
        return None
    await seed_policy_pack(db)
    result = evaluate_snapshot(evidence)
    now = utc_now_iso()
    policy_versions = sorted({f"{hit.policy_id}:{hit.version}" for hit in result.policy_hits})
    await db.execute(
        """
        INSERT INTO finguard_review_run (
            review_run_id, application_id, idempotency_key, status, recommendation,
            recommendation_confidence, policy_version_set_json, evidence_snapshot_json,
            evidence_snapshot_checksum, retrieval_trace_json, guardrail_results_json,
            model_backend, model_name, prompt_version, input_tokens, output_tokens,
            estimated_cost_usd, latency_ms, started_at, completed_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            result.review_run_id,
            application_id,
            idempotency_key,
            result.status,
            result.recommendation,
            result.recommendation_confidence,
            canonical_json(policy_versions),
            canonical_json(result.evidence_snapshot),
            result.evidence_snapshot_checksum,
            canonical_json([hit.model_dump(mode="json") for hit in result.policy_hits]),
            canonical_json(result.guardrails.model_dump(mode="json")),
            result.model_backend,
            result.model_name,
            result.prompt_version,
            result.input_tokens,
            result.output_tokens,
            result.estimated_cost_usd,
            result.latency_ms,
            now,
            now,
        ),
    )
    for finding in result.findings:
        await db.execute(
            """
            INSERT INTO finguard_finding (
                finding_id, review_run_id, finding_type, severity, summary,
                evidence_refs_json, policy_citations_json, deterministic_check, supported
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                generate_uuid(),
                result.review_run_id,
                finding.finding_type,
                finding.severity,
                finding.summary,
                canonical_json(finding.evidence_refs),
                canonical_json([item.model_dump(mode="json") for item in finding.policy_citations]),
                finding.deterministic_check,
                int(finding.supported),
            ),
        )
    for event_type, actor_type, payload in (
        ("review.created", "system", {"application_id": application_id, "idempotency_key": idempotency_key}),
        (
            "policy.retrieved",
            "agent",
            {"policy_hits": [hit.model_dump(mode="json") for hit in result.policy_hits]},
        ),
        (
            "findings.generated",
            "rule_engine",
            {
                "finding_count": len(result.findings),
                "recommendation": result.recommendation,
                "evidence_snapshot_checksum": result.evidence_snapshot_checksum,
            },
        ),
        ("guardrails.checked", "rule_engine", result.guardrails.model_dump(mode="json")),
        (
            "approval.requested",
            "system",
            {"status": "awaiting_approval", "recommendation": result.recommendation},
        ),
    ):
        await append_event(
            db,
            review_run_id=result.review_run_id,
            event_type=event_type,
            actor_type=actor_type,
            payload=payload,
        )
    await db.commit()
    return await load_review(db, result.review_run_id)


async def load_review(db: ResilientConnection, review_run_id: str) -> dict[str, Any] | None:
    cursor = await db.execute(
        "SELECT * FROM finguard_review_run WHERE review_run_id = ?",
        (review_run_id,),
    )
    run = row_to_dict(await cursor.fetchone())
    if run is None:
        return None
    for key in (
        "policy_version_set_json",
        "evidence_snapshot_json",
        "retrieval_trace_json",
        "guardrail_results_json",
    ):
        run[key.removesuffix("_json")] = json.loads(run.pop(key))
    run["policy_hits"] = run["retrieval_trace"]
    run["guardrails"] = run["guardrail_results"]
    findings_cursor = await db.execute(
        "SELECT * FROM finguard_finding WHERE review_run_id = ? ORDER BY rowid",
        (review_run_id,),
    )
    findings = []
    for row in await findings_cursor.fetchall():
        finding = row_to_dict(row) or {}
        finding["evidence_refs"] = json.loads(finding.pop("evidence_refs_json"))
        finding["policy_citations"] = json.loads(finding.pop("policy_citations_json"))
        finding["supported"] = bool(finding["supported"])
        findings.append(finding)
    approval_cursor = await db.execute(
        "SELECT * FROM finguard_approval WHERE review_run_id = ?",
        (review_run_id,),
    )
    run["findings"] = findings
    run["approval"] = row_to_dict(await approval_cursor.fetchone())
    return run
