from __future__ import annotations

import json
from typing import Any, Callable

from src.models.database import row_to_dict


FunnelKeyFn = Callable[[dict[str, Any]], str | None]


def _application_key(row: dict[str, Any]) -> str | None:
    return row.get("application_id")


def _session_key(row: dict[str, Any]) -> str | None:
    return row.get("session_id")


def _link_key(row: dict[str, Any]) -> str | None:
    payload = row.get("payload") or {}
    return payload.get("link_id") or row.get("session_id")


FUNNEL_STEPS: list[tuple[str, str, FunnelKeyFn]] = [
    ("links_issued", "link_issued", _link_key),
    ("links_opened", "link_opened", _link_key),
    ("sessions_joined", "session_joined", _session_key),
    ("consents_captured", "consent_captured", _application_key),
    ("transcripts_completed", "transcript_completed", _session_key),
    ("applications_extracted", "application_extracted", _application_key),
    ("assessments_completed", "risk_assessment_completed", _application_key),
    ("offers_generated", "offer_generated", _application_key),
]


async def get_funnel_metrics(db: Any) -> dict[str, Any]:
    event_types = [step[1] for step in FUNNEL_STEPS] + ["dropoff_before_join", "dropoff_during_call"]
    placeholders = ", ".join("?" for _ in event_types)
    cursor = await db.execute(
        f"""
        SELECT event_type, session_id, application_id, payload_json
        FROM audit_event
        WHERE event_type IN ({placeholders})
        ORDER BY event_ts ASC
        """,
        tuple(event_types),
    )
    rows = [row_to_dict(row) for row in await cursor.fetchall()]
    for row in rows:
        row["payload"] = json.loads(row.pop("payload_json", "{}") or "{}")

    counts: dict[str, int] = {}
    for name, event_type, key_fn in FUNNEL_STEPS:
        keys = {
            key_fn(row)
            for row in rows
            if row["event_type"] == event_type and key_fn(row) is not None
        }
        counts[name] = len(keys)

    ordered_counts = [counts[name] for name, _, _ in FUNNEL_STEPS]
    dropoffs = {
        "issued_to_opened": max(0, ordered_counts[0] - ordered_counts[1]),
        "opened_to_joined": max(0, ordered_counts[1] - ordered_counts[2]),
        "joined_to_consented": max(0, ordered_counts[2] - ordered_counts[3]),
        "consented_to_transcript": max(0, ordered_counts[3] - ordered_counts[4]),
        "transcript_to_extracted": max(0, ordered_counts[4] - ordered_counts[5]),
        "extracted_to_assessed": max(0, ordered_counts[5] - ordered_counts[6]),
        "assessed_to_offered": max(0, ordered_counts[6] - ordered_counts[7]),
        "recorded_before_join": len(
            {
                _link_key(row)
                for row in rows
                if row["event_type"] == "dropoff_before_join" and _link_key(row) is not None
            }
        ),
        "recorded_during_call": len(
            {
                _session_key(row)
                for row in rows
                if row["event_type"] == "dropoff_during_call" and _session_key(row) is not None
            }
        ),
    }

    return {
        "counts": counts,
        "dropoffs": dropoffs,
        "steps": [{"label": name, "count": counts[name]} for name, _, _ in FUNNEL_STEPS],
    }


async def get_operational_metrics(db: Any) -> dict[str, Any]:
    funnel = await get_funnel_metrics(db)
    counts = funnel["counts"]

    cursor = await db.execute(
        """
        SELECT AVG((julianday(offers.offer_ts) - julianday(starts.start_ts)) * 86400000.0) AS avg_ms
        FROM (
            SELECT application_id, MIN(event_ts) AS start_ts
            FROM audit_event
            WHERE event_type = 'session_started' AND application_id IS NOT NULL
            GROUP BY application_id
        ) starts
        JOIN (
            SELECT application_id, MIN(event_ts) AS offer_ts
            FROM audit_event
            WHERE event_type = 'offer_generated' AND application_id IS NOT NULL
            GROUP BY application_id
        ) offers ON offers.application_id = starts.application_id
        """
    )
    avg_time_row = row_to_dict(await cursor.fetchone()) or {}

    cursor = await db.execute(
        """
        SELECT application_id, decision_status, fraud_flags_json, policy_hits_json
        FROM risk_assessment
        """
    )
    assessment_rows = [row_to_dict(row) for row in await cursor.fetchall()]
    for row in assessment_rows:
        row["fraud_flags"] = json.loads(row.get("fraud_flags_json") or "[]")
        row["policy_hits"] = json.loads(row.get("policy_hits_json") or "[]")
    total_assessments = len(assessment_rows)

    cursor = await db.execute(
        "SELECT AVG(autofill_confidence) AS avg_autofill_confidence FROM customer_application WHERE autofill_confidence IS NOT NULL"
    )
    autofill_row = row_to_dict(await cursor.fetchone()) or {}

    rejection_reasons: dict[str, dict[str, Any]] = {}
    for row in assessment_rows:
        if row.get("decision_status") != "ineligible":
            continue
        for hit in row.get("policy_hits", []):
            if hit.get("severity") != "hard_stop":
                continue
            code = str(hit.get("rule_code") or "UNKNOWN")
            bucket = rejection_reasons.setdefault(
                code,
                {"reason": code, "message": hit.get("message"), "count": 0},
            )
            bucket["count"] += 1

    policy_rejection_rate_by_reason = [
        {
            **value,
            "rate": round(value["count"] / total_assessments, 3) if total_assessments else 0.0,
        }
        for value in sorted(
            rejection_reasons.values(),
            key=lambda item: (-item["count"], item["reason"]),
        )
    ]

    session_completion_rate = (
        round(counts["transcripts_completed"] / counts["sessions_joined"], 3)
        if counts["sessions_joined"]
        else 0.0
    )
    consent_grant_rate = (
        round(counts["consents_captured"] / counts["sessions_joined"], 3)
        if counts["sessions_joined"]
        else 0.0
    )
    fraud_flag_rate = (
        round(
            sum(1 for row in assessment_rows if row.get("fraud_flags")) / total_assessments,
            3,
        )
        if total_assessments
        else 0.0
    )
    manual_review_rate = (
        round(
            sum(1 for row in assessment_rows if row.get("decision_status") == "manual_review")
            / total_assessments,
            3,
        )
        if total_assessments
        else 0.0
    )

    return {
        "average_time_to_offer_generated_ms": round(
            float(avg_time_row.get("avg_ms") or 0.0),
            2,
        ),
        "session_completion_rate": session_completion_rate,
        "consent_grant_rate": consent_grant_rate,
        "policy_rejection_rate_by_reason": policy_rejection_rate_by_reason,
        "fraud_flag_rate": fraud_flag_rate,
        "manual_review_rate": manual_review_rate,
        "average_autofill_confidence": round(
            float(autofill_row.get("avg_autofill_confidence") or 0.0),
            3,
        ),
        "total_assessments": total_assessments,
        "sessions_joined": counts["sessions_joined"],
    }
