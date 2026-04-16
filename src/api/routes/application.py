from __future__ import annotations

import base64
import json
from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from src.api.http import api_error, require_non_empty, require_uuid_like
from src.api.routes.progress import publish_progress
from src.models.database import (
    canonical_json,
    database_transaction,
    generate_uuid,
    row_to_dict,
    utc_now_iso,
)
from src.services.alternate_data import compute_alternate_data
from src.services.audit import emit_event
from src.services.bureau import load_bureau_profile
from src.services.extraction_utils import extract_application_fields
from src.services.fraud_detection import detect_fraud_signals, fraud_signal_types
from src.services.offer_generator import generate_offers
from src.services.provider_factory import get_cv_provider, get_llm_provider
from src.services.providers.base import CVResult
from src.services.providers.llm_mock import MockLLMProvider
from src.services.providers.runtime import provider_audit_scope
from src.services.risk_scoring import compute_risk_scores
from src.services.rule_engine import evaluate_rules


router = APIRouter(tags=["application"])


class ExtractionOptions(BaseModel):
    run_llm_normalization: bool = True
    run_age_mismatch_check: bool = True


class ExtractRequest(BaseModel):
    session_id: str
    application_id: str
    cv_result: CVResult = Field(default_factory=CVResult)
    cv_image_base64: str | None = None
    cv_mime_type: str = "image/jpeg"
    extraction_options: ExtractionOptions = Field(default_factory=ExtractionOptions)


class BureauRequest(BaseModel):
    mode: str = "synthetic"
    customer_ref: str | None = None
    provided_data: dict | None = None


class AssessmentOptions(BaseModel):
    generate_offers: bool = True
    allow_manual_review_outcome: bool = True


class AssessmentRequest(BaseModel):
    application_id: str
    policy_version: str | None = None
    bureau_request: BureauRequest = Field(default_factory=BureauRequest)
    assessment_options: AssessmentOptions = Field(default_factory=AssessmentOptions)


def load_json(value: str | None, default: Any) -> Any:
    if not value:
        return default
    return json.loads(value)


def _validate_extract_request(payload: ExtractRequest) -> tuple[str, str]:
    session_id = require_uuid_like(payload.session_id, "session_id")
    application_id = require_uuid_like(payload.application_id, "application_id")
    return session_id, application_id


def _validate_assessment_request(payload: AssessmentRequest) -> str:
    application_id = require_uuid_like(payload.application_id, "application_id")
    if payload.policy_version is not None:
        payload.policy_version = require_non_empty(payload.policy_version, "policy_version")
    payload.bureau_request.mode = require_non_empty(payload.bureau_request.mode, "bureau_request.mode")
    return application_id


async def _fetch_application_context(db: Any, application_id: str) -> dict[str, Any] | None:
    cursor = await db.execute(
        """
        SELECT a.*, s.link_id, s.video_provider, s.provider_room_id, s.started_at, s.ended_at,
               s.session_status, s.ip_address, s.user_agent, s.device_type, s.network_type,
               s.geo_lat, s.geo_lng, s.geo_accuracy_meters, s.geo_permission_status,
               s.recording_uri, c.channel, c.campaign_name, c.customer_ref
        FROM customer_application a
        JOIN onboarding_session s ON s.session_id = a.session_id
        JOIN campaign_link c ON c.link_id = s.link_id
        WHERE a.application_id = ?
        """,
        (application_id,),
    )
    return row_to_dict(await cursor.fetchone())


async def _fetch_transcript_rows(db: Any, session_id: str) -> list[dict[str, Any]]:
    cursor = await db.execute(
        "SELECT * FROM transcript_segment WHERE session_id = ? ORDER BY start_ms ASC",
        (session_id,),
    )
    return [row_to_dict(row) for row in await cursor.fetchall()]


async def _fetch_signals(db: Any, application_id: str) -> list[dict[str, Any]]:
    cursor = await db.execute(
        "SELECT * FROM extracted_signal WHERE application_id = ? ORDER BY rowid ASC",
        (application_id,),
    )
    rows = [row_to_dict(row) for row in await cursor.fetchall()]
    for row in rows:
        row["value"] = load_json(row.get("value_json"), {})
    return rows


async def _fetch_latest_audit_event(
    db: Any,
    session_id: str,
    event_type: str,
) -> dict[str, Any] | None:
    cursor = await db.execute(
        """
        SELECT * FROM audit_event
        WHERE session_id = ? AND event_type = ?
        ORDER BY event_ts DESC
        LIMIT 1
        """,
        (session_id, event_type),
    )
    row = row_to_dict(await cursor.fetchone())
    if row is None:
        return None
    row["payload"] = load_json(row.pop("payload_json", None), {})
    return row


async def _resolve_cv_result(payload: ExtractRequest, request: Request) -> CVResult:
    if payload.cv_image_base64:
        try:
            image_data = base64.b64decode(payload.cv_image_base64, validate=True)
        except ValueError as exc:
            raise api_error(400, "invalid_request", "Malformed base64 CV image payload.") from exc
        provider = get_cv_provider(request.app.state.settings)
        return await provider.estimate_age(image_data)
    return payload.cv_result


def _merge_with_existing(extracted: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    merged = dict(extracted)
    for field in (
        "employment_type",
        "employer_name",
        "monthly_income_declared",
        "loan_purpose",
        "requested_amount",
        "requested_tenure_months",
        "declared_age",
        "consent_status",
        "consent_text",
        "consent_timestamp",
    ):
        if merged.get(field) is None and context.get(field) is not None:
            merged[field] = context[field]
    return merged


def _merge_llm_normalized_fields(
    extracted: dict[str, Any],
    llm_classification: dict[str, Any],
) -> dict[str, Any]:
    merged = dict(extracted)
    normalized_fields = llm_classification.get("normalized_fields", {})
    for field in (
        "employment_type",
        "loan_purpose",
        "requested_amount",
        "requested_tenure_months",
    ):
        if merged.get(field) is None and normalized_fields.get(field) is not None:
            merged[field] = normalized_fields[field]
    return merged


def _should_flag_age_mismatch(
    extracted: dict[str, Any],
    cv_result: CVResult,
    run_check: bool,
) -> bool:
    return bool(
        run_check
        and extracted.get("declared_age") is not None
        and cv_result.estimated_age is not None
        and abs(float(extracted["declared_age"]) - float(cv_result.estimated_age)) > 6
    )


def _confidence_indicators_to_dict(llm_record: dict[str, Any]) -> dict[str, Any]:
    return {
        "income_confidence": llm_record["confidence_indicators"].get("income_confidence"),
        "purpose_confidence": llm_record["confidence_indicators"].get("purpose_confidence"),
        "employment_confidence": llm_record["confidence_indicators"].get("employment_confidence"),
        "consent_confidence": llm_record["confidence_indicators"].get("consent_confidence"),
    }


def _build_review_status(
    autofill_confidence: float,
    age_mismatch: bool,
    llm_red_flags: list[str],
    llm_confidence: dict[str, Any],
) -> str:
    confidence_gap = any(
        value is not None and float(value) < 0.7 for value in llm_confidence.values()
    )
    if autofill_confidence < 1 or age_mismatch or llm_red_flags or confidence_gap:
        return "needs_review"
    return "draft"


def _make_signal(
    signal_type: str,
    value: dict[str, Any],
    source: str,
    confidence: float | None,
    evidence_ref: str | None,
) -> dict[str, Any]:
    return {
        "signal_id": generate_uuid(),
        "signal_type": signal_type,
        "value_json": canonical_json(value),
        "source": source,
        "confidence": confidence,
        "evidence_ref": evidence_ref,
    }


async def _persist_signals(
    db: Any,
    application_id: str,
    signals: list[dict[str, Any]],
) -> None:
    await db.execute("DELETE FROM extracted_signal WHERE application_id = ?", (application_id,))
    for signal in signals:
        await db.execute(
            """
            INSERT INTO extracted_signal (
                signal_id,
                application_id,
                signal_type,
                value_json,
                source,
                confidence,
                evidence_ref
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                signal["signal_id"],
                application_id,
                signal["signal_type"],
                signal["value_json"],
                signal["source"],
                signal["confidence"],
                signal["evidence_ref"],
            ),
        )


async def _replace_signal_types(
    db: Any,
    application_id: str,
    signal_types: set[str],
    signals: list[dict[str, Any]],
) -> None:
    if signal_types:
        placeholders = ", ".join("?" for _ in signal_types)
        await db.execute(
            f"DELETE FROM extracted_signal WHERE application_id = ? AND signal_type IN ({placeholders})",
            (application_id, *sorted(signal_types)),
        )

    for signal in signals:
        await db.execute(
            """
            INSERT INTO extracted_signal (
                signal_id,
                application_id,
                signal_type,
                value_json,
                source,
                confidence,
                evidence_ref
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                signal["signal_id"],
                application_id,
                signal["signal_type"],
                signal["value_json"],
                signal["source"],
                signal["confidence"],
                signal["evidence_ref"],
            ),
        )


@router.post("/application/extract")
async def extract_application(payload: ExtractRequest, request: Request) -> dict[str, Any]:
    settings = request.app.state.settings
    session_id, application_id = _validate_extract_request(payload)
    payload.session_id = session_id
    payload.application_id = application_id

    async with database_transaction(settings.DATABASE_URL) as db:
        context = await _fetch_application_context(db, payload.application_id)
        if context is None or context["session_id"] != payload.session_id:
            raise api_error(404, "session_not_found", "Unknown application or session linkage.")

        transcript_rows = await _fetch_transcript_rows(db, payload.session_id)
        if not transcript_rows:
            raise api_error(
                409,
                "transcript_missing",
                "Transcript must be finalized before extraction.",
            )

        publish_progress(payload.session_id, "extraction", "started")
        extraction_bundle = extract_application_fields(transcript_rows)
        publish_progress(
            payload.session_id,
            "extraction",
            "stt_parsed",
            {"segment_count": len(transcript_rows)},
        )
        extracted = _merge_with_existing(extraction_bundle.extracted, context)
        if extracted.get("consent_status") == "granted" and extracted.get("consent_timestamp") is None:
            extracted["consent_timestamp"] = utc_now_iso()

        async with provider_audit_scope(
            session_id=payload.session_id,
            application_id=payload.application_id,
        ):
            cv_result = await _resolve_cv_result(payload, request)
        publish_progress(
            payload.session_id,
            "extraction",
            "cv_complete",
            {"estimated_age": cv_result.estimated_age},
        )
        llm_provider = (
            get_llm_provider(settings)
            if payload.extraction_options.run_llm_normalization
            else MockLLMProvider()
        )
        llm_context = {
            "application_id": payload.application_id,
            "session_id": payload.session_id,
            "regex_fields": extracted,
            "field_confidences": extraction_bundle.field_confidences,
            "frontend_signals": {
                "geo_permission_status": context["geo_permission_status"],
                "geo_accuracy_meters": context["geo_accuracy_meters"],
            },
            "cv_signal": cv_result.model_dump(),
        }
        async with provider_audit_scope(
            session_id=payload.session_id,
            application_id=payload.application_id,
        ):
            llm_classification = await llm_provider.classify(
                extraction_bundle.transcript_text,
                llm_context,
            )
        llm_payload = llm_classification.model_dump(mode="python")
        publish_progress(
            payload.session_id,
            "extraction",
            "llm_complete",
            {"persona": llm_payload.get("persona")},
        )
        extracted = _merge_llm_normalized_fields(extracted, llm_payload)
        age_mismatch = _should_flag_age_mismatch(
            extracted,
            cv_result,
            payload.extraction_options.run_age_mismatch_check,
        )

        required_fields_completed = [
            field
            for field in extraction_bundle.completed_required_fields
            if extraction_bundle.field_confidences.get(field) is not None
        ]
        autofill_confidence = round(len(required_fields_completed) / 4, 2)
        review_status = _build_review_status(
            autofill_confidence=autofill_confidence,
            age_mismatch=age_mismatch,
            llm_red_flags=llm_payload["red_flags"],
            llm_confidence=_confidence_indicators_to_dict(llm_payload),
        )

        signals: list[dict[str, Any]] = []
        if extracted.get("consent_text"):
            signals.append(
                _make_signal(
                    "consent",
                    {"status": "granted", "text": extracted["consent_text"]},
                    "stt",
                    extraction_bundle.field_confidences.get("consent"),
                    extraction_bundle.evidence_refs.get("consent"),
                )
            )
        if extracted.get("employment_type") or extracted.get("employer_name"):
            signals.append(
                _make_signal(
                    "employment",
                    {
                        "employment_type": extracted.get("employment_type"),
                        "employer_name": extracted.get("employer_name"),
                    },
                    "stt",
                    extraction_bundle.field_confidences.get("employment"),
                    extraction_bundle.evidence_refs.get("employment"),
                )
            )
        if extracted.get("monthly_income_declared") is not None:
            signals.append(
                _make_signal(
                    "income",
                    {"monthly_income_declared": extracted["monthly_income_declared"]},
                    "stt",
                    extraction_bundle.field_confidences.get("income"),
                    extraction_bundle.evidence_refs.get("income"),
                )
            )
        if extracted.get("loan_purpose") is not None:
            signals.append(
                _make_signal(
                    "purpose",
                    {"loan_purpose": extracted["loan_purpose"]},
                    "stt",
                    extraction_bundle.field_confidences.get("purpose"),
                    extraction_bundle.evidence_refs.get("purpose"),
                )
            )
        if extracted.get("declared_age") is not None:
            signals.append(
                _make_signal(
                    "declared_age",
                    {"declared_age": extracted["declared_age"]},
                    "stt",
                    extraction_bundle.field_confidences.get("declared_age"),
                    extraction_bundle.evidence_refs.get("declared_age"),
                )
            )
        if cv_result.estimated_age is not None:
            signals.append(
                _make_signal(
                    "estimated_age",
                    cv_result.model_dump(mode="python"),
                    "cv",
                    cv_result.confidence,
                    cv_result.frame_ref,
                )
            )
        if age_mismatch:
            signals.append(
                _make_signal(
                    "age_mismatch",
                    {
                        "declared_age": extracted.get("declared_age"),
                        "estimated_age": cv_result.estimated_age,
                    },
                    "system",
                    min(
                        extraction_bundle.field_confidences.get("declared_age") or 1.0,
                        cv_result.confidence or 1.0,
                    ),
                    cv_result.frame_ref or extraction_bundle.evidence_refs.get("declared_age"),
                )
            )
        for red_flag in llm_payload["red_flags"]:
            signals.append(
                _make_signal(
                    "llm_red_flag",
                    {"flag": red_flag},
                    "llm",
                    min(
                        [
                            value
                            for value in _confidence_indicators_to_dict(llm_payload).values()
                            if value is not None
                        ]
                        or [0.5]
                    ),
                    None,
                )
            )

        alternate_application = {
            **context,
            **extracted,
            "estimated_age": cv_result.estimated_age,
            "estimated_age_confidence": cv_result.confidence,
            "autofill_confidence": autofill_confidence,
            "manual_corrected_fields": [],
        }
        alternate_data = compute_alternate_data(
            application=alternate_application,
            transcript_segments=transcript_rows,
            signals=signals,
            bureau_profile=None,
        )
        for alternate_signal in alternate_data:
            signals.append(
                _make_signal(
                    alternate_signal["signal_type"],
                    alternate_signal["value_json"],
                    alternate_signal["source"],
                    alternate_signal["confidence"],
                    None,
                )
            )

        await _persist_signals(db, payload.application_id, signals)

        await db.execute(
            """
            UPDATE customer_application
            SET
                declared_age = ?,
                estimated_age = ?,
                estimated_age_confidence = ?,
                employment_type = ?,
                employer_name = ?,
                monthly_income_declared = ?,
                loan_purpose = ?,
                requested_amount = ?,
                requested_tenure_months = ?,
                consent_status = ?,
                consent_text = ?,
                consent_timestamp = ?,
                autofill_confidence = ?,
                review_status = ?
            WHERE application_id = ?
            """,
            (
                extracted.get("declared_age"),
                cv_result.estimated_age,
                cv_result.confidence,
                extracted.get("employment_type"),
                extracted.get("employer_name"),
                extracted.get("monthly_income_declared"),
                extracted.get("loan_purpose"),
                extracted.get("requested_amount"),
                extracted.get("requested_tenure_months"),
                extracted.get("consent_status"),
                extracted.get("consent_text"),
                extracted.get("consent_timestamp"),
                autofill_confidence,
                review_status,
                payload.application_id,
            ),
        )

        await db.execute(
            """
            INSERT INTO llm_classification (
                classification_id,
                application_id,
                persona,
                intent_summary,
                confidence_indicators_json,
                normalized_fields_json,
                model_name,
                prompt_version,
                response_schema_version
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(application_id) DO UPDATE SET
                persona = excluded.persona,
                intent_summary = excluded.intent_summary,
                confidence_indicators_json = excluded.confidence_indicators_json,
                normalized_fields_json = excluded.normalized_fields_json,
                model_name = excluded.model_name,
                prompt_version = excluded.prompt_version,
                response_schema_version = excluded.response_schema_version
            """,
            (
                generate_uuid(),
                payload.application_id,
                llm_payload["persona"],
                llm_payload["intent_summary"],
                canonical_json(llm_payload["confidence_indicators"]),
                canonical_json(llm_payload["normalized_fields"]),
                getattr(llm_provider, "model_name", llm_provider.provider_name),
                getattr(llm_provider, "prompt_version", "1.0"),
                "1.0",
            ),
        )

        if context["consent_status"] != "granted" and extracted.get("consent_status") == "granted":
            consent_prompt = await _fetch_latest_audit_event(
                db,
                payload.session_id,
                "consent_prompt_versioned",
            )
            await emit_event(
                event_type="consent_captured",
                session_id=payload.session_id,
                application_id=payload.application_id,
                actor_type="customer",
                payload={
                    "application_id": payload.application_id,
                    "session_id": payload.session_id,
                    "consent_timestamp": extracted.get("consent_timestamp"),
                    "transcript_segment_id": extraction_bundle.evidence_refs.get("consent"),
                    "prompt_version": (consent_prompt or {}).get("payload", {}).get("prompt_version"),
                },
            )

        if cv_result.estimated_age is not None:
            await emit_event(
                event_type="cv_age_estimated",
                session_id=payload.session_id,
                application_id=payload.application_id,
                actor_type="model",
                payload={
                    "application_id": payload.application_id,
                    "estimated_age": cv_result.estimated_age,
                    "confidence": cv_result.confidence,
                    "frame_ref": cv_result.frame_ref,
                },
            )

        await emit_event(
            event_type="llm_classified",
            session_id=payload.session_id,
            application_id=payload.application_id,
            actor_type="model",
            payload={
                "application_id": payload.application_id,
                "model_name": getattr(llm_provider, "model_name", llm_provider.provider_name),
                "prompt_version": getattr(llm_provider, "prompt_version", "1.0"),
                "persona": llm_payload["persona"],
                "response_schema_version": "1.0",
            },
        )
        await emit_event(
            event_type="application_extracted",
            session_id=payload.session_id,
            application_id=payload.application_id,
            actor_type="system",
            payload={
                "application_id": payload.application_id,
                "autofill_confidence": autofill_confidence,
                "fields_completed": required_fields_completed,
            },
        )
        await db.commit()
        publish_progress(
            payload.session_id,
            "extraction",
            "complete",
            {"autofill_confidence": autofill_confidence},
        )

    return {
        "application_id": payload.application_id,
        "application_draft": {
            "full_name": context["full_name"],
            "declared_age": extracted.get("declared_age"),
            "estimated_age": cv_result.estimated_age,
            "estimated_age_confidence": cv_result.confidence,
            "employment_type": extracted.get("employment_type"),
            "employer_name": extracted.get("employer_name"),
            "monthly_income_declared": extracted.get("monthly_income_declared"),
            "loan_purpose": extracted.get("loan_purpose"),
            "requested_amount": extracted.get("requested_amount"),
            "requested_tenure_months": extracted.get("requested_tenure_months"),
            "consent_status": extracted.get("consent_status"),
            "consent_text": extracted.get("consent_text"),
            "consent_timestamp": extracted.get("consent_timestamp"),
            "autofill_confidence": autofill_confidence,
            "review_status": review_status,
        },
        "extracted_signals": [
            {
                "signal_type": signal["signal_type"],
                "source": signal["source"],
                "confidence": signal["confidence"],
                "evidence_ref": signal["evidence_ref"],
            }
            for signal in signals
        ],
        "llm_classification": llm_payload,
    }


def _parse_policy_row(policy_row: dict[str, Any]) -> dict[str, Any]:
    parsed = dict(policy_row)
    defaults = {
        "eligible_purposes_json": [],
        "exclusion_rules_json": {},
        "amount_cap_rules_json": {},
        "tenure_rules_json": {},
        "rate_rules_json": {},
        "manual_review_rules_json": {},
    }
    for field, default in defaults.items():
        parsed[field.removesuffix("_json")] = load_json(parsed.pop(field, None), default)
    return parsed


def _decision_explanations(
    rejection_reasons: list[dict[str, Any]],
    policy_hits: list[dict[str, Any]],
    pricing_notes: list[str],
) -> list[str]:
    explanations = [reason["message"] for reason in rejection_reasons]
    explanations.extend(hit["message"] for hit in policy_hits if hit["message"] not in explanations)
    explanations.extend(note for note in pricing_notes if note not in explanations)
    return explanations or ["Application satisfied deterministic policy checks."]


def _ml_metadata_payload(
    *,
    ml_available: bool,
    ml_risk_probability: float | None,
    ml_propensity_probability: float | None,
    deterministic_risk_score: float | None,
    deterministic_propensity_score: float | None,
    blend_weight: float,
) -> dict[str, Any]:
    return {
        "model_available": ml_available,
        "ml_risk_probability": ml_risk_probability,
        "ml_propensity_probability": ml_propensity_probability,
        "deterministic_risk_score": deterministic_risk_score,
        "deterministic_propensity_score": deterministic_propensity_score,
        "blend_weight": blend_weight,
    }


def _fraud_flags(policy_hits: list[dict[str, Any]]) -> list[str]:
    suspicious_rules = {
        "AGE_MISMATCH_REVIEW",
        "GEO_SIGNAL_GAP",
        "LLM_RED_FLAG_ALLOWED",
        "LOW_CV_CONFIDENCE",
    }
    return [hit["rule_code"].lower() for hit in policy_hits if hit["rule_code"] in suspicious_rules]


async def _fetch_llm_record(db: Any, application_id: str) -> dict[str, Any] | None:
    cursor = await db.execute(
        "SELECT * FROM llm_classification WHERE application_id = ?",
        (application_id,),
    )
    row = row_to_dict(await cursor.fetchone())
    if row is None:
        return None
    row["confidence_indicators"] = load_json(row.pop("confidence_indicators_json", None), {})
    row["normalized_fields"] = load_json(row.pop("normalized_fields_json", None), {})
    return row


async def _fetch_signal_flags(db: Any, application_id: str) -> list[str]:
    cursor = await db.execute(
        "SELECT value_json FROM extracted_signal WHERE application_id = ? AND signal_type = 'llm_red_flag'",
        (application_id,),
    )
    rows = await cursor.fetchall()
    flags: list[str] = []
    for row in rows:
        value = load_json(row["value_json"], {})
        if value.get("flag"):
            flags.append(value["flag"])
    return flags


@router.post("/assessment/run")
async def run_assessment(payload: AssessmentRequest, request: Request) -> dict[str, Any]:
    settings = request.app.state.settings
    payload.application_id = _validate_assessment_request(payload)

    async with database_transaction(settings.DATABASE_URL) as db:
        application = await _fetch_application_context(db, payload.application_id)
        if application is None:
            raise api_error(404, "application_not_found", "Unknown application supplied.")
        if application["consent_status"] != "granted":
            raise api_error(409, "consent_missing", "Explicit consent must be captured first.")
        publish_progress(application["session_id"], "assessment", "started")

        if payload.policy_version:
            cursor = await db.execute(
                "SELECT * FROM policy_config WHERE policy_version = ?",
                (payload.policy_version,),
            )
        else:
            cursor = await db.execute(
                "SELECT * FROM policy_config ORDER BY effective_from DESC LIMIT 1"
            )
        policy_row = row_to_dict(await cursor.fetchone())
        if policy_row is None:
            raise api_error(422, "policy_evaluation_failed", "No policy configuration is available.")
        policy = _parse_policy_row(policy_row)

        llm_record = await _fetch_llm_record(db, payload.application_id)
        if llm_record is None:
            fallback_classifier = await MockLLMProvider().classify(
                "",
                {
                    "regex_fields": application,
                    "field_confidences": {},
                },
            )
            llm_record = fallback_classifier.model_dump(mode="python")

        existing_signals = await _fetch_signals(db, payload.application_id)
        try:
            bureau_profile = load_bureau_profile(
                application_id=payload.application_id,
                customer_ref=payload.bureau_request.customer_ref or application.get("customer_ref"),
                mode=payload.bureau_request.mode,
                provided_data=payload.bureau_request.provided_data,
            )
        except ValueError as exc:
            raise api_error(400, "invalid_request", str(exc)) from exc
        bureau_payload = bureau_profile.model_dump(mode="python")
        publish_progress(
            application["session_id"],
            "assessment",
            "bureau_loaded",
            {
                "source": bureau_payload.get("bureau_payload_json", {}).get("source", "synthetic"),
                "tier": bureau_payload["synthetic_profile_tier"],
            },
        )
        fraud_result = detect_fraud_signals(application, existing_signals, llm_record)
        if any(signal["signal_type"] == "consent" for signal in fraud_result.signals):
            await db.execute(
                """
                DELETE FROM extracted_signal
                WHERE application_id = ? AND signal_type = 'consent' AND source = 'system'
                """,
                (payload.application_id,),
            )
        await _replace_signal_types(
            db,
            payload.application_id,
            fraud_signal_types() - {"consent"},
            fraud_result.signals,
        )
        fraud_signal_payloads = [
            {
                "signal_type": signal["signal_type"],
                "source": signal["source"],
                "confidence": signal["confidence"],
                "evidence_ref": signal["evidence_ref"],
                "value": load_json(signal["value_json"], {}),
            }
            for signal in fraud_result.signals
        ]
        publish_progress(
            application["session_id"],
            "assessment",
            "fraud_complete",
            {"flags": fraud_result.fraud_flags},
        )
        ml_signals = list(existing_signals) + [
            {**signal, "value": load_json(signal.get("value_json"), {})}
            for signal in fraud_result.signals
        ]
        risk_scores = compute_risk_scores(
            application,
            bureau_payload,
            {
                "risk_penalty": fraud_result.risk_penalty,
                "fraud_flags": fraud_result.fraud_flags,
            },
            signals=ml_signals,
            llm_classification=llm_record,
        )
        publish_progress(
            application["session_id"],
            "assessment",
            "ml_scored",
            {"ml_available": risk_scores.ml_available},
        )
        llm_red_flags = await _fetch_signal_flags(db, payload.application_id)

        rule_payload = {
            "application": {
                "application_id": application["application_id"],
                "declared_age": application["declared_age"],
                "estimated_age": application["estimated_age"],
                "estimated_age_confidence": application["estimated_age_confidence"],
                "employment_type": application["employment_type"],
                "monthly_income_declared": application["monthly_income_declared"],
                "loan_purpose": application["loan_purpose"],
                "requested_amount": application["requested_amount"],
                "requested_tenure_months": application["requested_tenure_months"],
                "consent_status": application["consent_status"],
                "autofill_confidence": application["autofill_confidence"],
            },
            "bureau_profile": {
                key: value for key, value in bureau_payload.items() if key != "bureau_payload_json"
            },
            "cv_signal": {
                "estimated_age": application["estimated_age"],
                "confidence": application["estimated_age_confidence"],
            },
            "llm_classification": {
                "persona": llm_record["persona"],
                "confidence_indicators": llm_record.get("confidence_indicators", {}),
                "red_flags": llm_red_flags,
            },
            "frontend_signals": {
                "geo_permission_status": application["geo_permission_status"],
                "geo_accuracy_meters": application["geo_accuracy_meters"],
            },
            "fraud_signals": fraud_signal_payloads,
            "policy_config": {
                "policy_version": policy["policy_version"],
                "min_age": policy["min_age"],
                "max_age": policy["max_age"],
                "income_floor": policy["income_floor"],
                "eligible_purposes": policy["eligible_purposes"],
                "exclusion_rules": policy["exclusion_rules"],
                "amount_cap_rules": policy["amount_cap_rules"],
                "tenure_rules": policy["tenure_rules"],
                "rate_rules": policy["rate_rules"],
                "manual_review_rules": policy["manual_review_rules"],
            },
        }
        rule_result = evaluate_rules(rule_payload, risk_scores)
        rule_payload_out = rule_result.model_dump(mode="python")
        publish_progress(
            application["session_id"],
            "assessment",
            "rules_evaluated",
            {"decision": rule_payload_out["decision_status"]},
        )

        offers = (
            generate_offers(
                decision_status=rule_payload_out["decision_status"],
                offer_constraints=rule_result.offer_constraints,
                application_preferences={
                    "requested_amount": application["requested_amount"],
                    "requested_tenure_months": application["requested_tenure_months"],
                },
            )
            if payload.assessment_options.generate_offers
            else []
        )
        offer_payloads = [offer.model_dump(mode="python") for offer in offers]
        publish_progress(
            application["session_id"],
            "assessment",
            "offers_generated",
            {"count": len(offer_payloads)},
        )

        fraud_flags = fraud_result.fraud_flags
        decision_explanations = _decision_explanations(
            rejection_reasons=rule_payload_out["rejection_reasons"],
            policy_hits=rule_payload_out["policy_hits"],
            pricing_notes=rule_payload_out["offer_constraints"]["pricing_notes"],
        )

        await db.execute(
            """
            INSERT INTO bureau_profile (
                bureau_profile_id,
                application_id,
                bureau_score,
                delinquency_count,
                active_loan_count,
                historical_defaults,
                bureau_vintage_months,
                synthetic_profile_tier,
                bureau_payload_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(application_id) DO UPDATE SET
                bureau_score = excluded.bureau_score,
                delinquency_count = excluded.delinquency_count,
                active_loan_count = excluded.active_loan_count,
                historical_defaults = excluded.historical_defaults,
                bureau_vintage_months = excluded.bureau_vintage_months,
                synthetic_profile_tier = excluded.synthetic_profile_tier,
                bureau_payload_json = excluded.bureau_payload_json
            """,
            (
                generate_uuid(),
                payload.application_id,
                bureau_payload["bureau_score"],
                bureau_payload["delinquency_count"],
                bureau_payload["active_loan_count"],
                bureau_payload["historical_defaults"],
                bureau_payload["bureau_vintage_months"],
                bureau_payload["synthetic_profile_tier"],
                canonical_json(bureau_payload["bureau_payload_json"]),
            ),
        )

        await db.execute(
            """
            INSERT INTO risk_assessment (
                risk_assessment_id,
                application_id,
                policy_version,
                risk_score,
                propensity_score,
                risk_band,
                ml_available,
                ml_risk_probability,
                ml_propensity_probability,
                deterministic_risk_score,
                deterministic_propensity_score,
                fraud_flags_json,
                policy_hits_json,
                decision_status,
                decision_explanations_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(application_id) DO UPDATE SET
                policy_version = excluded.policy_version,
                risk_score = excluded.risk_score,
                propensity_score = excluded.propensity_score,
                risk_band = excluded.risk_band,
                ml_available = excluded.ml_available,
                ml_risk_probability = excluded.ml_risk_probability,
                ml_propensity_probability = excluded.ml_propensity_probability,
                deterministic_risk_score = excluded.deterministic_risk_score,
                deterministic_propensity_score = excluded.deterministic_propensity_score,
                fraud_flags_json = excluded.fraud_flags_json,
                policy_hits_json = excluded.policy_hits_json,
                decision_status = excluded.decision_status,
                decision_explanations_json = excluded.decision_explanations_json
            """,
            (
                generate_uuid(),
                payload.application_id,
                policy["policy_version"],
                risk_scores.risk_score,
                risk_scores.propensity_score,
                risk_scores.risk_band,
                1 if risk_scores.ml_available else 0,
                risk_scores.ml_risk_probability,
                risk_scores.ml_propensity_probability,
                risk_scores.deterministic_risk_score,
                risk_scores.deterministic_propensity_score,
                canonical_json(fraud_flags),
                canonical_json(rule_payload_out["policy_hits"]),
                rule_payload_out["decision_status"],
                canonical_json(decision_explanations),
            ),
        )

        await db.execute("DELETE FROM loan_offer WHERE application_id = ?", (payload.application_id,))
        offer_ids: list[str] = []
        for offer in offer_payloads:
            offer_id = generate_uuid()
            offer_ids.append(offer_id)
            await db.execute(
                """
                INSERT INTO loan_offer (
                    offer_id,
                    application_id,
                    offer_rank,
                    eligible_min_amount,
                    eligible_max_amount,
                    tenure_options_json,
                    interest_rate_range_json,
                    emi_options_json,
                    offer_rationale_json,
                    generated_at,
                    offer_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'generated')
                """,
                (
                    offer_id,
                    payload.application_id,
                    offer["offer_rank"],
                    offer["eligible_min_amount"],
                    offer["eligible_max_amount"],
                    canonical_json(offer["tenure_options"]),
                    canonical_json(offer["interest_rate_range"]),
                    canonical_json(offer["emi_options"]),
                    canonical_json(offer["offer_rationale"]),
                    utc_now_iso(),
                ),
            )
            offer["offer_id"] = offer_id

        await emit_event(
            event_type="bureau_profile_loaded",
            session_id=application["session_id"],
            application_id=payload.application_id,
            actor_type="model",
            payload={
                "application_id": payload.application_id,
                "bureau_score": bureau_payload["bureau_score"],
                "synthetic_profile_tier": bureau_payload["synthetic_profile_tier"],
                "bureau_source": (
                    bureau_payload.get("bureau_payload_json", {}).get("source", "synthetic")
                    if isinstance(bureau_payload.get("bureau_payload_json"), dict)
                    else "synthetic"
                ),
            },
        )
        await emit_event(
            event_type="risk_assessment_completed",
            session_id=application["session_id"],
            application_id=payload.application_id,
            actor_type="rule_engine",
            payload={
                "application_id": payload.application_id,
                "policy_version": policy["policy_version"],
                "decision_status": rule_payload_out["decision_status"],
                "risk_band": risk_scores.risk_band,
                "ml_available": risk_scores.ml_available,
                "policy_hits": rule_payload_out["policy_hits"],
                "fraud_flags": fraud_flags,
            },
        )
        if rule_payload_out["decision_status"] == "manual_review":
            await emit_event(
                event_type="manual_review_requested",
                session_id=application["session_id"],
                application_id=payload.application_id,
                actor_type="rule_engine",
                payload={
                    "application_id": payload.application_id,
                    "review_reasons": decision_explanations,
                    "policy_hits": rule_payload_out["policy_hits"],
                },
            )
        await emit_event(
            event_type="offer_generated",
            session_id=application["session_id"],
            application_id=payload.application_id,
            actor_type="rule_engine",
            payload={
                "application_id": payload.application_id,
                "offer_ids": offer_ids,
                "offer_count": len(offer_ids),
                "decision_status": rule_payload_out["decision_status"],
            },
        )
        await db.commit()
        publish_progress(
            application["session_id"],
            "assessment",
            "complete",
            {"decision_status": rule_payload_out["decision_status"]},
        )

    return {
        "application_id": payload.application_id,
        "bureau_profile": {
            key: value for key, value in bureau_payload.items() if key != "bureau_payload_json"
        },
        "risk_assessment": {
            "policy_version": policy["policy_version"],
            "risk_score": risk_scores.risk_score,
            "propensity_score": risk_scores.propensity_score,
            "risk_band": risk_scores.risk_band,
            "decision_status": rule_payload_out["decision_status"],
            "fraud_flags": fraud_flags,
            "policy_hits": rule_payload_out["policy_hits"],
            "decision_explanations": decision_explanations,
            "ml_metadata": _ml_metadata_payload(
                ml_available=risk_scores.ml_available,
                ml_risk_probability=risk_scores.ml_risk_probability,
                ml_propensity_probability=risk_scores.ml_propensity_probability,
                deterministic_risk_score=risk_scores.deterministic_risk_score,
                deterministic_propensity_score=risk_scores.deterministic_propensity_score,
                blend_weight=float(settings.ML_RISK_WEIGHT),
            ),
        },
        "offers": offer_payloads,
    }


@router.get("/application/{application_id}")
async def get_application_summary(application_id: str, request: Request) -> dict[str, Any]:
    settings = request.app.state.settings
    application_id = require_uuid_like(application_id, "application_id")
    async with database_transaction(settings.DATABASE_URL) as db:
        context = await _fetch_application_context(db, application_id)
        if context is None:
            raise api_error(404, "application_not_found", "No application exists for this ID.")

        transcript_segments = await _fetch_transcript_rows(db, context["session_id"])

        cursor = await db.execute(
            "SELECT * FROM extracted_signal WHERE application_id = ? ORDER BY rowid ASC",
            (application_id,),
        )
        signal_rows = [row_to_dict(row) for row in await cursor.fetchall()]

        cursor = await db.execute(
            "SELECT * FROM bureau_profile WHERE application_id = ?",
            (application_id,),
        )
        bureau_profile = row_to_dict(await cursor.fetchone()) or {}

        cursor = await db.execute(
            "SELECT * FROM llm_classification WHERE application_id = ?",
            (application_id,),
        )
        llm_classification = row_to_dict(await cursor.fetchone()) or {}

        cursor = await db.execute(
            "SELECT * FROM risk_assessment WHERE application_id = ?",
            (application_id,),
        )
        risk_assessment = row_to_dict(await cursor.fetchone()) or {}

        cursor = await db.execute(
            "SELECT * FROM loan_offer WHERE application_id = ? ORDER BY offer_rank ASC",
            (application_id,),
        )
        offer_rows = [row_to_dict(row) for row in await cursor.fetchall()]

        cursor = await db.execute(
            """
            SELECT * FROM artifact
            WHERE application_id = ? OR session_id = ?
            ORDER BY created_at ASC
            """,
            (application_id, context["session_id"]),
        )
        artifact_rows = [row_to_dict(row) for row in await cursor.fetchall()]

        cursor = await db.execute(
            """
            SELECT * FROM audit_event
            WHERE application_id = ? OR session_id = ?
            ORDER BY event_ts ASC
            """,
            (application_id, context["session_id"]),
        )
        audit_rows = [row_to_dict(row) for row in await cursor.fetchall()]
        await emit_event(
            event_type="application_summary_viewed",
            session_id=context["session_id"],
            application_id=application_id,
            actor_type="reviewer",
            payload={
                "application_id": application_id,
                "reviewer_id": "dashboard",
                "viewed_at": utc_now_iso(),
            },
        )
        await db.commit()

    if bureau_profile:
        bureau_profile["bureau_payload_json"] = load_json(
            bureau_profile.get("bureau_payload_json"),
            {},
        )

    signals = []
    llm_red_flags: list[str] = []
    for signal in signal_rows:
        signal["value"] = load_json(signal.pop("value_json", None), {})
        if signal["signal_type"] == "llm_red_flag" and signal["value"].get("flag"):
            llm_red_flags.append(signal["value"]["flag"])
        signals.append(signal)

    if llm_classification:
        llm_classification["confidence_indicators"] = load_json(
            llm_classification.pop("confidence_indicators_json", None),
            {},
        )
        llm_classification["normalized_fields"] = load_json(
            llm_classification.pop("normalized_fields_json", None),
            {},
        )
        llm_classification["red_flags"] = llm_red_flags

    if risk_assessment:
        risk_assessment["fraud_flags"] = load_json(risk_assessment.pop("fraud_flags_json", None), [])
        risk_assessment["policy_hits"] = load_json(risk_assessment.pop("policy_hits_json", None), [])
        risk_assessment["decision_explanations"] = load_json(
            risk_assessment.pop("decision_explanations_json", None),
            [],
        )
        risk_assessment["ml_available"] = bool(risk_assessment.get("ml_available"))
        risk_assessment["ml_metadata"] = _ml_metadata_payload(
            ml_available=risk_assessment["ml_available"],
            ml_risk_probability=risk_assessment.get("ml_risk_probability"),
            ml_propensity_probability=risk_assessment.get("ml_propensity_probability"),
            deterministic_risk_score=risk_assessment.get("deterministic_risk_score"),
            deterministic_propensity_score=risk_assessment.get("deterministic_propensity_score"),
            blend_weight=float(settings.ML_RISK_WEIGHT),
        )

    offers = []
    for offer in offer_rows:
        offer["tenure_options"] = load_json(offer.pop("tenure_options_json", None), [])
        offer["interest_rate_range"] = load_json(
            offer.pop("interest_rate_range_json", None),
            {},
        )
        offer["emi_options"] = load_json(offer.pop("emi_options_json", None), [])
        offer["offer_rationale"] = load_json(offer.pop("offer_rationale_json", None), [])
        offers.append(offer)

    audit_events = []
    for audit in audit_rows:
        audit["payload"] = load_json(audit.pop("payload_json", None), {})
        audit_events.append(audit)

    return {
        "application": {
            "application_id": context["application_id"],
            "session_id": context["session_id"],
            "full_name": context["full_name"],
            "declared_age": context["declared_age"],
            "estimated_age": context["estimated_age"],
            "estimated_age_confidence": context["estimated_age_confidence"],
            "employment_type": context["employment_type"],
            "employer_name": context["employer_name"],
            "monthly_income_declared": context["monthly_income_declared"],
            "loan_purpose": context["loan_purpose"],
            "requested_amount": context["requested_amount"],
            "requested_tenure_months": context["requested_tenure_months"],
            "consent_status": context["consent_status"],
            "consent_text": context["consent_text"],
            "consent_timestamp": context["consent_timestamp"],
            "autofill_confidence": context["autofill_confidence"],
            "review_status": context["review_status"],
            "campaign_name": context["campaign_name"],
            "channel": context["channel"],
        },
        "session": {
            "session_id": context["session_id"],
            "link_id": context["link_id"],
            "video_provider": context["video_provider"],
            "provider_room_id": context["provider_room_id"],
            "started_at": context["started_at"],
            "ended_at": context["ended_at"],
            "session_status": context["session_status"],
            "ip_address": context["ip_address"],
            "user_agent": context["user_agent"],
            "device_type": context["device_type"],
            "network_type": context["network_type"],
            "geo_permission_status": context["geo_permission_status"],
            "geo_lat": context["geo_lat"],
            "geo_lng": context["geo_lng"],
            "geo_accuracy_meters": context["geo_accuracy_meters"],
            "recording_uri": context["recording_uri"],
        },
        "transcript_segments": transcript_segments,
        "signals": signals,
        "bureau_profile": bureau_profile,
        "llm_classification": llm_classification,
        "risk_assessment": risk_assessment,
        "offers": offers,
        "artifacts": artifact_rows,
        "audit_events": audit_events,
    }
