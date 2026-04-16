from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel

from src.api.http import api_error, normalize_optional_text, require_non_empty, require_uuid_like
from src.models.database import (
    PROJECT_ROOT,
    compute_checksum,
    database_transaction,
    generate_uuid,
    row_to_dict,
    utc_now_iso,
)
from src.services.alternate_data import compute_alternate_data
from src.services.audit import emit_event
from src.services.campaign_delivery import send_resend_email
from src.services.form_pdf import generate_application_pdf


router = APIRouter(tags=["form"])
ARTIFACT_ROOT = PROJECT_ROOT / "data" / "artifacts"

EDITABLE_FIELD_NAMES = {
    "full_name",
    "declared_age",
    "employment_type",
    "employer_name",
    "monthly_income_declared",
    "loan_purpose",
    "requested_amount",
    "requested_tenure_months",
    "customer_email",
    "consent_status",
    "consent_text",
    "consent_timestamp",
}
EMPLOYMENT_TYPES = {
    "salaried",
    "self_employed",
    "business_owner",
    "freelancer",
    "homemaker",
    "retired",
    "student",
    "unemployed",
    "other",
}
CONSENT_STATUSES = {"pending", "granted", "declined", "revoked"}


class FieldCorrectionRequest(BaseModel):
    field_name: str
    old_value: Any = None
    new_value: Any = None


class FormEmailRequest(BaseModel):
    recipient_email: str | None = None


def _load_json(value: str | None, default: Any) -> Any:
    if not value:
        return default
    return json.loads(value)


def _artifact_path(relative_path: str) -> Path:
    target = ARTIFACT_ROOT / relative_path
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def _artifact_uri(relative_path: str) -> str:
    return "local://artifacts/" + relative_path.replace("\\", "/")


async def _fetch_form_context(db: Any, session_id: str) -> dict[str, Any] | None:
    cursor = await db.execute(
        """
        SELECT
            a.application_id,
            a.session_id,
            a.full_name,
            a.declared_age,
            a.estimated_age,
            a.estimated_age_confidence,
            a.employment_type,
            a.employer_name,
            a.monthly_income_declared,
            a.loan_purpose,
            a.requested_amount,
            a.requested_tenure_months,
            a.consent_status,
            a.consent_text,
            a.consent_timestamp,
            a.form_status,
            a.confirmed_at,
            a.submitted_at,
            a.autofill_confidence,
            a.review_status,
            s.link_id,
            s.started_at,
            s.ended_at,
            s.session_status,
            s.ip_address,
            s.user_agent,
            s.device_type,
            s.network_type,
            s.geo_lat,
            s.geo_lng,
            s.geo_accuracy_meters,
            s.geo_permission_status,
            c.channel,
            c.campaign_name,
            c.customer_ref,
            c.customer_name,
            c.customer_email,
            c.delivered_at,
            c.delivery_ref,
            c.status AS link_status
        FROM customer_application a
        JOIN onboarding_session s ON s.session_id = a.session_id
        JOIN campaign_link c ON c.link_id = s.link_id
        WHERE a.session_id = ?
        """,
        (session_id,),
    )
    return row_to_dict(await cursor.fetchone())


async def _fetch_signals(db: Any, application_id: str) -> list[dict[str, Any]]:
    cursor = await db.execute(
        "SELECT * FROM extracted_signal WHERE application_id = ? ORDER BY rowid ASC",
        (application_id,),
    )
    rows = [row_to_dict(row) for row in await cursor.fetchall()]
    for row in rows:
        row["value"] = _load_json(row.get("value_json"), {})
    return rows


async def _fetch_transcript_segments(db: Any, session_id: str) -> list[dict[str, Any]]:
    cursor = await db.execute(
        "SELECT * FROM transcript_segment WHERE session_id = ? ORDER BY start_ms ASC",
        (session_id,),
    )
    return [row_to_dict(row) for row in await cursor.fetchall()]


async def _fetch_llm_classification(db: Any, application_id: str) -> dict[str, Any]:
    cursor = await db.execute(
        "SELECT * FROM llm_classification WHERE application_id = ?",
        (application_id,),
    )
    row = row_to_dict(await cursor.fetchone()) or {}
    if row:
        row["confidence_indicators"] = _load_json(row.pop("confidence_indicators_json", None), {})
        row["normalized_fields"] = _load_json(row.pop("normalized_fields_json", None), {})
    return row


async def _fetch_bureau_profile(db: Any, application_id: str) -> dict[str, Any]:
    cursor = await db.execute(
        "SELECT * FROM bureau_profile WHERE application_id = ?",
        (application_id,),
    )
    row = row_to_dict(await cursor.fetchone()) or {}
    if row:
        row["bureau_payload"] = _load_json(row.pop("bureau_payload_json", None), {})
    return row


async def _fetch_risk_assessment(db: Any, application_id: str) -> dict[str, Any]:
    cursor = await db.execute(
        "SELECT * FROM risk_assessment WHERE application_id = ?",
        (application_id,),
    )
    row = row_to_dict(await cursor.fetchone()) or {}
    if row:
        row["fraud_flags"] = _load_json(row.pop("fraud_flags_json", None), [])
        row["policy_hits"] = _load_json(row.pop("policy_hits_json", None), [])
        row["decision_explanations"] = _load_json(row.pop("decision_explanations_json", None), [])
    return row


async def _fetch_offers(db: Any, application_id: str) -> list[dict[str, Any]]:
    cursor = await db.execute(
        "SELECT * FROM loan_offer WHERE application_id = ? ORDER BY offer_rank ASC",
        (application_id,),
    )
    rows = [row_to_dict(row) for row in await cursor.fetchall()]
    offers: list[dict[str, Any]] = []
    for row in rows:
        row["tenure_options"] = _load_json(row.pop("tenure_options_json", None), [])
        row["interest_rate_range"] = _load_json(row.pop("interest_rate_range_json", None), {})
        row["emi_options"] = _load_json(row.pop("emi_options_json", None), [])
        row["offer_rationale"] = _load_json(row.pop("offer_rationale_json", None), [])
        offers.append(row)
    return offers


async def _fetch_audit_events(db: Any, session_id: str, application_id: str) -> list[dict[str, Any]]:
    cursor = await db.execute(
        """
        SELECT * FROM audit_event
        WHERE session_id = ? OR application_id = ?
        ORDER BY event_ts ASC
        """,
        (session_id, application_id),
    )
    rows = [row_to_dict(row) for row in await cursor.fetchall()]
    for row in rows:
        row["payload"] = _load_json(row.pop("payload_json", None), {})
    return rows


def _find_signal(signals: list[dict[str, Any]], signal_type: str) -> dict[str, Any] | None:
    for signal in signals:
        if signal.get("signal_type") == signal_type:
            return signal
    return None


def _manual_corrected_fields(audit_events: list[dict[str, Any]]) -> set[str]:
    corrected = set()
    for event in audit_events:
        if event.get("event_type") == "field_corrected":
            field_name = event.get("payload", {}).get("field_name")
            if field_name:
                corrected.add(str(field_name))
    return corrected


def _llm_red_flags(signals: list[dict[str, Any]]) -> list[str]:
    red_flags: list[str] = []
    for signal in signals:
        if signal.get("signal_type") == "llm_red_flag":
            flag = signal.get("value", {}).get("flag")
            if flag:
                red_flags.append(flag)
    return red_flags


def _bureau_source(bureau_profile: dict[str, Any]) -> str:
    payload = bureau_profile.get("bureau_payload") or {}
    if payload.get("source"):
        return str(payload["source"])
    if bureau_profile:
        return "synthetic"
    return "unavailable"


def _consent_evidence(
    audit_events: list[dict[str, Any]],
    application: dict[str, Any],
    signals: list[dict[str, Any]],
) -> dict[str, Any]:
    prompt_event = next(
        (event for event in reversed(audit_events) if event.get("event_type") == "consent_prompt_versioned"),
        None,
    )
    captured_event = next(
        (event for event in reversed(audit_events) if event.get("event_type") == "consent_captured"),
        None,
    )
    consent_signal = _find_signal(signals, "consent")
    return {
        "prompt_version": (prompt_event or {}).get("payload", {}).get("prompt_version"),
        "prompt_text_hash": (prompt_event or {}).get("payload", {}).get("prompt_text_hash"),
        "transcript_segment_id": (
            (captured_event or {}).get("payload", {}).get("transcript_segment_id")
            or (consent_signal or {}).get("evidence_ref")
        ),
        "timestamp": (
            (captured_event or {}).get("payload", {}).get("consent_timestamp")
            or application.get("consent_timestamp")
        ),
        "checksum": (captured_event or {}).get("checksum"),
    }


def _editable_fields(application: dict[str, Any]) -> dict[str, Any]:
    return {
        "full_name": application.get("full_name") or application.get("customer_name"),
        "declared_age": application.get("declared_age"),
        "employment_type": application.get("employment_type"),
        "employer_name": application.get("employer_name"),
        "monthly_income_declared": application.get("monthly_income_declared"),
        "loan_purpose": application.get("loan_purpose"),
        "requested_amount": application.get("requested_amount"),
        "requested_tenure_months": application.get("requested_tenure_months"),
        "customer_email": application.get("customer_email"),
        "customer_mobile": None,
        "consent_status": application.get("consent_status"),
        "consent_text": application.get("consent_text"),
        "consent_timestamp": application.get("consent_timestamp"),
    }


def _autofill_sources(
    application: dict[str, Any],
    editable_fields: dict[str, Any],
    signals: list[dict[str, Any]],
    llm_classification: dict[str, Any],
    audit_events: list[dict[str, Any]],
) -> dict[str, str | None]:
    corrected_fields = _manual_corrected_fields(audit_events)
    signal_lookup = {signal["signal_type"]: signal for signal in signals}
    normalized_fields = llm_classification.get("normalized_fields", {})
    sources: dict[str, str | None] = {}

    for field_name, value in editable_fields.items():
        if value in {None, ""}:
            sources[field_name] = None
            continue
        if field_name in corrected_fields:
            sources[field_name] = "manual_input"
            continue
        if field_name in {"full_name", "customer_email"} and application.get(
            "customer_name" if field_name == "full_name" else "customer_email"
        ):
            sources[field_name] = "campaign_metadata"
            continue
        if field_name == "declared_age" and signal_lookup.get("declared_age"):
            sources[field_name] = "stt_extraction"
            continue
        if field_name == "employer_name" and signal_lookup.get("employment"):
            sources[field_name] = "stt_extraction"
            continue
        if field_name == "employment_type":
            employment_signal = signal_lookup.get("employment", {}).get("value", {})
            if employment_signal.get("employment_type") == value:
                sources[field_name] = "stt_extraction"
            elif normalized_fields.get("employment_type") == value:
                sources[field_name] = "llm_normalization"
            else:
                sources[field_name] = "manual_input"
            continue
        if field_name == "monthly_income_declared" and signal_lookup.get("income"):
            sources[field_name] = "stt_extraction"
            continue
        if field_name == "loan_purpose":
            if signal_lookup.get("purpose", {}).get("value", {}).get("loan_purpose") == value:
                sources[field_name] = "stt_extraction"
            elif normalized_fields.get("loan_purpose") == value:
                sources[field_name] = "llm_normalization"
            else:
                sources[field_name] = "manual_input"
            continue
        if field_name in {"requested_amount", "requested_tenure_months"}:
            if normalized_fields.get(field_name) == value:
                sources[field_name] = "llm_normalization"
            else:
                sources[field_name] = "stt_extraction"
            continue
        if field_name in {"consent_status", "consent_text", "consent_timestamp"}:
            sources[field_name] = "stt_extraction"
            continue
        sources[field_name] = "manual_input"
    return sources


def _coerce_field_value(field_name: str, value: Any) -> Any:
    if field_name in {"full_name", "employer_name", "loan_purpose", "customer_email", "consent_text"}:
        return normalize_optional_text(value)
    if field_name in {"declared_age", "requested_tenure_months"}:
        if value in {None, ""}:
            return None
        return int(value)
    if field_name in {"monthly_income_declared", "requested_amount"}:
        if value in {None, ""}:
            return None
        return float(value)
    if field_name == "employment_type":
        normalized = normalize_optional_text(value)
        if normalized is None or normalized not in EMPLOYMENT_TYPES:
            raise api_error(400, "invalid_request", "Unsupported employment_type supplied.")
        return normalized
    if field_name == "consent_status":
        normalized = normalize_optional_text(value)
        if normalized is None or normalized not in CONSENT_STATUSES:
            raise api_error(400, "invalid_request", "Unsupported consent_status supplied.")
        return normalized
    if field_name == "consent_timestamp":
        return normalize_optional_text(value)
    return value


async def _load_form_bundle(db: Any, session_id: str, *, blend_weight: float) -> dict[str, Any]:
    application = await _fetch_form_context(db, session_id)
    if application is None:
        raise api_error(404, "session_not_found", "Unknown session supplied.")

    signals = await _fetch_signals(db, application["application_id"])
    transcript_segments = await _fetch_transcript_segments(db, session_id)
    llm_classification = await _fetch_llm_classification(db, application["application_id"])
    bureau_profile = await _fetch_bureau_profile(db, application["application_id"])
    risk_assessment = await _fetch_risk_assessment(db, application["application_id"])
    offers = await _fetch_offers(db, application["application_id"])
    audit_events = await _fetch_audit_events(db, session_id, application["application_id"])

    editable_fields = _editable_fields(application)
    application["manual_corrected_fields"] = sorted(_manual_corrected_fields(audit_events))
    alternate_data = compute_alternate_data(
        application=application,
        transcript_segments=transcript_segments,
        signals=signals,
        bureau_profile=bureau_profile or None,
    )
    income_signal = _find_signal(signals, "income")
    employment_signal = _find_signal(signals, "employment")
    purpose_signal = _find_signal(signals, "purpose")
    consent_signal = _find_signal(signals, "consent")
    evidence_panel = {
        "cv_age": {
            "estimated_age": application.get("estimated_age"),
            "confidence": application.get("estimated_age_confidence"),
        },
        "stt_confidences": {
            "income": (income_signal or {}).get("confidence"),
            "employment": (employment_signal or {}).get("confidence"),
            "purpose": (purpose_signal or {}).get("confidence"),
            "consent": (consent_signal or {}).get("confidence"),
        },
        "llm_classification": {
            "persona": llm_classification.get("persona"),
            "intent_summary": llm_classification.get("intent_summary"),
            "red_flags": _llm_red_flags(signals),
        },
        "fraud_flags": risk_assessment.get("fraud_flags", []),
        "bureau_summary": {
            "score": bureau_profile.get("bureau_score"),
            "tier": bureau_profile.get("synthetic_profile_tier"),
            "source": _bureau_source(bureau_profile),
        },
        "risk_assessment": {
            "risk_score": risk_assessment.get("risk_score"),
            "risk_band": risk_assessment.get("risk_band"),
            "decision_status": risk_assessment.get("decision_status"),
            "ml_metadata": {
                "model_available": bool(risk_assessment.get("ml_available")),
                "ml_risk_probability": risk_assessment.get("ml_risk_probability"),
                "ml_propensity_probability": risk_assessment.get("ml_propensity_probability"),
                "deterministic_risk_score": risk_assessment.get("deterministic_risk_score"),
                "deterministic_propensity_score": risk_assessment.get("deterministic_propensity_score"),
                "blend_weight": blend_weight,
            },
        },
        "offers": offers,
        "alternate_data": alternate_data,
        "geo_device": {
            "geo_lat": application.get("geo_lat"),
            "geo_lng": application.get("geo_lng"),
            "geo_accuracy_meters": application.get("geo_accuracy_meters"),
            "ip_address": application.get("ip_address"),
            "device_type": application.get("device_type"),
        },
        "consent_evidence": _consent_evidence(audit_events, application, signals),
    }
    return {
        "application": application,
        "editable_fields": editable_fields,
        "evidence_panel": evidence_panel,
        "form_status": application.get("form_status", "draft"),
        "autofill_sources": _autofill_sources(
            application=application,
            editable_fields=editable_fields,
            signals=signals,
            llm_classification=llm_classification,
            audit_events=audit_events,
        ),
    }


async def _store_file_artifact(
    db: Any,
    *,
    application_id: str,
    session_id: str,
    artifact_type: str,
    relative_path: str,
    mime_type: str,
    content: bytes,
    retention_class: str = "audit_90d",
) -> dict[str, str]:
    disk_path = _artifact_path(relative_path)
    disk_path.write_bytes(content)
    storage_uri = _artifact_uri(relative_path)
    artifact_id = generate_uuid()
    checksum = compute_checksum(content)

    await db.execute(
        """
        INSERT INTO artifact (
            artifact_id,
            application_id,
            session_id,
            artifact_type,
            storage_uri,
            mime_type,
            created_at,
            retention_class,
            checksum
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            artifact_id,
            application_id,
            session_id,
            artifact_type,
            storage_uri,
            mime_type,
            utc_now_iso(),
            retention_class,
            checksum,
        ),
    )
    await emit_event(
        event_type="artifact_created",
        session_id=session_id,
        application_id=application_id,
        actor_type="system",
        payload={
            "artifact_id": artifact_id,
            "artifact_type": artifact_type,
            "storage_uri": storage_uri,
            "checksum": checksum,
        },
        artifact_ref=artifact_id,
    )
    return {
        "artifact_id": artifact_id,
        "storage_uri": storage_uri,
        "checksum": checksum,
        "disk_path": str(disk_path),
    }


def _form_pdf_payload(session_id: str, bundle: dict[str, Any]) -> dict[str, Any]:
    return {
        "session_id": session_id,
        "application_id": bundle["application"]["application_id"],
        "editable_fields": bundle["editable_fields"],
        "evidence_panel": bundle["evidence_panel"],
        "form_status": bundle["form_status"],
    }


def _form_email_html(customer_name: str, session_id: str) -> str:
    safe_name = customer_name or "Customer"
    return (
        "<html><body style=\"font-family:Segoe UI,Trebuchet MS,sans-serif;color:#10213c;\">"
        f"<p>Dear {safe_name},</p>"
        "<p>Please find attached the latest copy of your Poonawalla Fincorp application form "
        "generated from your video onboarding session.</p>"
        f"<p>Session ID: <strong>{session_id}</strong></p>"
        "<p>This copy is for your records.</p>"
        "</body></html>"
    )


@router.get("/session/{session_id}/form/data")
async def get_form_data(session_id: str, request: Request) -> dict[str, Any]:
    settings = request.app.state.settings
    session_id = require_uuid_like(session_id, "session_id")

    async with database_transaction(settings.DATABASE_URL) as db:
        bundle = await _load_form_bundle(db, session_id, blend_weight=float(settings.ML_RISK_WEIGHT))
        application = bundle["application"]

        await emit_event(
            event_type="form_opened",
            session_id=session_id,
            application_id=application["application_id"],
            actor_type="customer",
            payload={
                "session_id": session_id,
                "application_id": application["application_id"],
                "opened_at": utc_now_iso(),
            },
        )
        await db.commit()

    return {
        "editable_fields": bundle["editable_fields"],
        "evidence_panel": bundle["evidence_panel"],
        "form_status": bundle["form_status"],
        "autofill_sources": bundle["autofill_sources"],
    }


@router.get("/session/{session_id}/form/pdf")
async def download_form_pdf(session_id: str, request: Request) -> FileResponse:
    settings = request.app.state.settings
    session_id = require_uuid_like(session_id, "session_id")

    async with database_transaction(settings.DATABASE_URL) as db:
        bundle = await _load_form_bundle(db, session_id, blend_weight=float(settings.ML_RISK_WEIGHT))
        application = bundle["application"]
        pdf_payload = _form_pdf_payload(session_id, bundle)
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as handle:
            temp_path = handle.name
        generate_application_pdf(pdf_payload, temp_path)
        pdf_bytes = Path(temp_path).read_bytes()
        relative_path = f"forms/{session_id}-{generate_uuid()}.pdf"
        artifact = await _store_file_artifact(
            db,
            application_id=application["application_id"],
            session_id=session_id,
            artifact_type="application_form_pdf",
            relative_path=relative_path,
            mime_type="application/pdf",
            content=pdf_bytes,
        )
        await db.commit()

    Path(temp_path).unlink(missing_ok=True)
    filename = f"poonawalla-application-{session_id}.pdf"
    return FileResponse(
        artifact["disk_path"],
        media_type="application/pdf",
        filename=filename,
    )


@router.post("/session/{session_id}/form/email")
async def email_form_copy(
    session_id: str,
    payload: FormEmailRequest,
    request: Request,
) -> dict[str, Any]:
    settings = request.app.state.settings
    session_id = require_uuid_like(session_id, "session_id")

    async with database_transaction(settings.DATABASE_URL) as db:
        bundle = await _load_form_bundle(db, session_id, blend_weight=float(settings.ML_RISK_WEIGHT))
        application = bundle["application"]
        recipient_email = normalize_optional_text(payload.recipient_email) or normalize_optional_text(
            application.get("customer_email")
        )
        if recipient_email is None:
            raise api_error(
                400,
                "invalid_request",
                "Recipient email is required when campaign metadata does not include one.",
            )
        recipient_email = require_non_empty(recipient_email, "recipient_email")

        pdf_payload = _form_pdf_payload(session_id, bundle)
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as handle:
            temp_path = handle.name
        generate_application_pdf(pdf_payload, temp_path)
        pdf_bytes = Path(temp_path).read_bytes()

        pdf_artifact = await _store_file_artifact(
            db,
            application_id=application["application_id"],
            session_id=session_id,
            artifact_type="application_form_pdf",
            relative_path=f"forms/{session_id}-{generate_uuid()}.pdf",
            mime_type="application/pdf",
            content=pdf_bytes,
        )

        delivery = await send_resend_email(
            to=[recipient_email],
            subject="Your Poonawalla Fincorp Application Form Copy",
            html=_form_email_html(application.get("customer_name") or application.get("full_name"), session_id),
            attachments=[
                {
                    "filename": f"poonawalla-application-{session_id}.pdf",
                    "content": pdf_bytes,
                    "content_type": "application/pdf",
                }
            ],
        )

        email_receipt = {
            "session_id": session_id,
            "application_id": application["application_id"],
            "recipient_email": recipient_email,
            "pdf_artifact_id": pdf_artifact["artifact_id"],
            "delivery": delivery,
        }
        email_artifact = await _store_file_artifact(
            db,
            application_id=application["application_id"],
            session_id=session_id,
            artifact_type="campaign_email",
            relative_path=f"email/{session_id}-{generate_uuid()}.json",
            mime_type="application/json",
            content=json.dumps(email_receipt, indent=2).encode("utf-8"),
        )
        await db.commit()

    Path(temp_path).unlink(missing_ok=True)
    return {
        "status": delivery.get("status"),
        "recipient_email": recipient_email,
        "reason": delivery.get("reason"),
        "message_id": delivery.get("message_id"),
        "pdf_artifact_id": pdf_artifact["artifact_id"],
        "email_artifact_id": email_artifact["artifact_id"],
    }


@router.post("/session/{session_id}/form/correct")
async def correct_form_field(
    session_id: str,
    payload: FieldCorrectionRequest,
    request: Request,
) -> dict[str, Any]:
    settings = request.app.state.settings
    session_id = require_uuid_like(session_id, "session_id")
    field_name = payload.field_name.strip()
    if field_name not in EDITABLE_FIELD_NAMES:
        raise api_error(400, "invalid_request", "Field is not editable.")

    new_value = _coerce_field_value(field_name, payload.new_value)

    async with database_transaction(settings.DATABASE_URL) as db:
        application = await _fetch_form_context(db, session_id)
        if application is None:
            raise api_error(404, "session_not_found", "Unknown session supplied.")

        current_value = (
            application.get("customer_email")
            if field_name == "customer_email"
            else application.get(field_name)
        )
        if field_name == "customer_email":
            await db.execute(
                "UPDATE campaign_link SET customer_email = ? WHERE link_id = ?",
                (new_value, application["link_id"]),
            )
        else:
            await db.execute(
                f"UPDATE customer_application SET {field_name} = ? WHERE application_id = ?",
                (new_value, application["application_id"]),
            )

        await emit_event(
            event_type="field_corrected",
            session_id=session_id,
            application_id=application["application_id"],
            actor_type="customer",
            payload={
                "field_name": field_name,
                "old_value": current_value if payload.old_value is None else payload.old_value,
                "new_value": new_value,
                "actor": "customer_form",
                "corrected_at": utc_now_iso(),
            },
        )
        await db.commit()

    return {
        "status": "corrected",
        "field_name": field_name,
        "value": new_value,
    }


@router.post("/session/{session_id}/form/confirm")
async def confirm_form(session_id: str, request: Request) -> dict[str, Any]:
    settings = request.app.state.settings
    session_id = require_uuid_like(session_id, "session_id")
    confirmed_at = utc_now_iso()

    async with database_transaction(settings.DATABASE_URL) as db:
        application = await _fetch_form_context(db, session_id)
        if application is None:
            raise api_error(404, "session_not_found", "Unknown session supplied.")
        if application.get("form_status") == "submitted":
            raise api_error(409, "invalid_state", "Submitted applications cannot be reconfirmed.")

        await db.execute(
            """
            UPDATE customer_application
            SET form_status = 'confirmed', confirmed_at = ?
            WHERE application_id = ?
            """,
            (confirmed_at, application["application_id"]),
        )
        await emit_event(
            event_type="form_confirmed",
            session_id=session_id,
            application_id=application["application_id"],
            actor_type="customer",
            payload={
                "form_status": "confirmed",
                "confirmed_at": confirmed_at,
            },
        )
        await db.commit()

    return {"status": "confirmed", "form_status": "confirmed", "confirmed_at": confirmed_at}


@router.post("/session/{session_id}/form/submit")
async def submit_form(session_id: str, request: Request) -> dict[str, Any]:
    settings = request.app.state.settings
    session_id = require_uuid_like(session_id, "session_id")
    submitted_at = utc_now_iso()

    async with database_transaction(settings.DATABASE_URL) as db:
        application = await _fetch_form_context(db, session_id)
        if application is None:
            raise api_error(404, "session_not_found", "Unknown session supplied.")
        if application.get("form_status") != "confirmed":
            raise api_error(409, "invalid_state", "Application must be confirmed before submission.")

        await db.execute(
            """
            UPDATE customer_application
            SET form_status = 'submitted', submitted_at = ?
            WHERE application_id = ?
            """,
            (submitted_at, application["application_id"]),
        )
        await emit_event(
            event_type="application_submitted",
            session_id=session_id,
            application_id=application["application_id"],
            actor_type="customer",
            payload={
                "form_status": "submitted",
                "submitted_at": submitted_at,
            },
        )
        await db.commit()

    return {"status": "submitted", "form_status": "submitted", "submitted_at": submitted_at}
