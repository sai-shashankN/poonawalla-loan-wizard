from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, File, Form, Request, UploadFile
from pydantic import BaseModel, Field

from src.api.http import api_error, normalize_optional_text, require_non_empty, require_uuid_like
from src.models.database import (
    PROJECT_ROOT,
    compute_checksum,
    database_transaction,
    generate_uuid,
    hash_token,
    row_to_dict,
    utc_now_iso,
)
from src.api.routes.progress import publish_progress
from src.services.audit import emit_event
from src.services.provider_factory import get_stt_provider, get_video_provider
from src.services.providers.runtime import provider_audit_scope
router = APIRouter(tags=["session"])

ARTIFACT_ROOT = PROJECT_ROOT / "data" / "artifacts"
TRANSCRIPT_ROOT = ARTIFACT_ROOT / "transcripts"
AUDIO_ROOT = ARTIFACT_ROOT / "audio"
ALLOWED_AUDIO_TYPES = {
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/webm": ".webm",
    "audio/ogg": ".ogg",
    "audio/mpeg": ".mp3",
    "audio/mp3": ".mp3",
    "application/octet-stream": ".bin",
}
CONSENT_NOTICE = (
    "Please provide explicit verbal consent to Poonawalla Fincorp collecting your audio, "
    "video, location, and application details for loan onboarding, risk assessment, "
    "and offer generation."
)
CONSENT_PROMPT_VERSION = "v1-2026-04"


class CampaignContext(BaseModel):
    channel: Literal["sms", "whatsapp", "email", "campaign"] | None = None
    campaign_name: str | None = None
    customer_ref: str | None = None


class ClientContext(BaseModel):
    entry_url: str | None = None
    user_agent: str | None = None
    device_type: Literal["mobile", "desktop", "tablet", "unknown"] = "unknown"


class SessionStartRequest(BaseModel):
    secure_token: str
    campaign_context: CampaignContext = Field(default_factory=CampaignContext)
    client_context: ClientContext = Field(default_factory=ClientContext)


class GeoPayload(BaseModel):
    permission_status: Literal["prompted", "granted", "denied", "unavailable"]
    lat: float | None = None
    lng: float | None = None
    accuracy_meters: float | None = None


class DevicePayload(BaseModel):
    user_agent: str | None = None
    device_type: Literal["mobile", "desktop", "tablet", "unknown"] = "unknown"
    network_type: Literal["wifi", "cellular", "ethernet", "unknown"] = "unknown"


class ServerObservedPayload(BaseModel):
    ip_address: str | None = None
    received_at: str | None = None


class MetadataRequest(BaseModel):
    session_id: str
    captured_at: str | None = None
    geo: GeoPayload
    device: DevicePayload
    server_observed: ServerObservedPayload = Field(default_factory=ServerObservedPayload)


class TranscriptSegmentIn(BaseModel):
    segment_id: str | None = None
    speaker: Literal["customer", "agent", "system", "unknown"]
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    text: str
    confidence: float | None = Field(default=None, ge=0, le=1)
    source_audio_uri: str | None = None


class TranscriptFinalizeRequest(BaseModel):
    session_id: str
    transcript_provider: str = "mock"
    transcript_reference: str | None = None
    segments: list[TranscriptSegmentIn]


def _parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)


def _normalize_audio_content_type(audio: UploadFile) -> str:
    content_type = (audio.content_type or "application/octet-stream").lower()
    if content_type in ALLOWED_AUDIO_TYPES:
        return content_type
    if audio.filename:
        suffix = Path(audio.filename).suffix.lower()
        if suffix == ".wav":
            return "audio/wav"
        if suffix == ".webm":
            return "audio/webm"
        if suffix == ".ogg":
            return "audio/ogg"
        if suffix == ".mp3":
            return "audio/mpeg"
    raise api_error(
        400,
        "invalid_request",
        "Only WAV, WebM, OGG, and MP3 audio uploads are supported.",
    )


def _artifact_path(relative_path: str) -> Path:
    target = ARTIFACT_ROOT / relative_path
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def _artifact_uri(relative_path: str) -> str:
    return "local://artifacts/" + relative_path.replace("\\", "/")


def _serialize_segments(segments: list[TranscriptSegmentIn]) -> list[dict[str, object]]:
    return [segment.model_dump(mode="python") for segment in segments]


def _validate_segments(segments: list[TranscriptSegmentIn]) -> None:
    if not segments:
        raise api_error(400, "invalid_request", "At least one transcript segment is required.")

    for segment in segments:
        if segment.end_ms <= segment.start_ms:
            raise api_error(400, "invalid_request", "Transcript segment timings are invalid.")
        if not segment.text.strip():
            raise api_error(400, "invalid_request", "Transcript segment text cannot be empty.")


async def _fetch_session_context(db: object, session_id: str) -> dict[str, object] | None:
    cursor = await db.execute(
        """
        SELECT s.*, a.application_id
        FROM onboarding_session s
        LEFT JOIN customer_application a ON a.session_id = s.session_id
        WHERE s.session_id = ?
        """,
        (session_id,),
    )
    return row_to_dict(await cursor.fetchone())


async def _persist_transcript(
    db: object,
    payload: TranscriptFinalizeRequest,
    session: dict[str, object],
) -> dict[str, object]:
    publish_progress(payload.session_id, "transcript", "started")
    _validate_segments(payload.segments)

    cursor = await db.execute(
        "SELECT COUNT(*) AS count FROM transcript_segment WHERE session_id = ?",
        (payload.session_id,),
    )
    transcript_row = await cursor.fetchone()
    if transcript_row is not None and int(transcript_row["count"]) > 0:
        raise api_error(
            409,
            "transcript_already_finalized",
            "Transcript has already been finalized for this session.",
        )

    segment_rows: list[dict[str, object]] = []
    for segment in payload.segments:
        raw_segment_id = segment.segment_id or generate_uuid()
        segment_id = (
            raw_segment_id
            if str(raw_segment_id).startswith(payload.session_id)
            else f"{payload.session_id}-{raw_segment_id}"
        )
        segment_row = {
            "segment_id": segment_id,
            "speaker": segment.speaker,
            "start_ms": segment.start_ms,
            "end_ms": segment.end_ms,
            "text": segment.text.strip(),
            "confidence": segment.confidence,
            "source_audio_uri": segment.source_audio_uri,
        }
        segment_rows.append(segment_row)
        await db.execute(
            """
            INSERT INTO transcript_segment (
                segment_id,
                session_id,
                speaker,
                start_ms,
                end_ms,
                text,
                confidence,
                source_audio_uri
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                segment_id,
                payload.session_id,
                segment.speaker,
                segment.start_ms,
                segment.end_ms,
                segment.text.strip(),
                segment.confidence,
                segment.source_audio_uri,
            ),
        )

    created_at = utc_now_iso()
    if payload.transcript_reference:
        storage_uri = payload.transcript_reference
    else:
        relative_path = f"transcripts/{payload.session_id}.json"
        disk_path = _artifact_path(relative_path)
        disk_path.write_text(
            json.dumps(
                {
                    "session_id": payload.session_id,
                    "provider": payload.transcript_provider,
                    "segments": segment_rows,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        storage_uri = _artifact_uri(relative_path)

    artifact_id = generate_uuid()
    artifact_checksum = compute_checksum(
        {
            "session_id": payload.session_id,
            "provider": payload.transcript_provider,
            "segments": segment_rows,
        }
    )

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
        ) VALUES (?, ?, ?, 'transcript', ?, 'application/json', ?, 'audit_90d', ?)
        """,
        (
            artifact_id,
            session["application_id"],
            payload.session_id,
            storage_uri,
            created_at,
            artifact_checksum,
        ),
    )

    await db.execute(
        """
        UPDATE onboarding_session
        SET ended_at = ?, session_status = 'completed'
        WHERE session_id = ?
        """,
        (created_at, payload.session_id),
    )

    await emit_event(
        event_type="artifact_created",
        session_id=payload.session_id,
        application_id=session["application_id"],
        actor_type="system",
        payload={
            "artifact_id": artifact_id,
            "artifact_type": "transcript",
            "storage_uri": storage_uri,
            "checksum": artifact_checksum,
        },
        artifact_ref=artifact_id,
    )
    await emit_event(
        event_type="transcript_completed",
        session_id=payload.session_id,
        application_id=session["application_id"],
        actor_type="model",
        payload={
            "session_id": payload.session_id,
            "provider": payload.transcript_provider,
            "segment_count": len(segment_rows),
            "artifact_id": artifact_id,
        },
        artifact_ref=artifact_id,
    )
    publish_progress(
        payload.session_id,
        "transcript",
        "complete",
        {"segment_count": len(segment_rows)},
    )

    return {
        "artifact_id": artifact_id,
        "segment_count": len(segment_rows),
        "storage_uri": storage_uri,
        "segments": segment_rows,
    }


@router.post("/session/start")
async def start_session(payload: SessionStartRequest, request: Request) -> dict[str, object]:
    settings = request.app.state.settings
    secure_token = require_non_empty(payload.secure_token, "secure_token")

    async with database_transaction(settings.DATABASE_URL) as db:
        cursor = await db.execute(
            "SELECT * FROM campaign_link WHERE token_hash = ?",
            (hash_token(secure_token),),
        )
        link = row_to_dict(await cursor.fetchone())
        if link is None:
            raise api_error(401, "invalid_token", "Token does not match an issued link.")

        now = utc_now_iso()
        if _parse_iso(link["expires_at"]) <= _parse_iso(now):
            await db.execute(
                "UPDATE campaign_link SET status = 'expired' WHERE link_id = ?",
                (link["link_id"],),
            )
            await db.commit()
            raise api_error(410, "link_expired", "This secure link has expired.")

        if link["status"] in {"joined", "expired", "revoked"}:
            raise api_error(410, "link_expired", "This secure link is no longer usable.")

        session_id = generate_uuid()
        application_id = generate_uuid()
        user_agent = normalize_optional_text(payload.client_context.user_agent) or request.headers.get(
            "user-agent"
        )
        video_provider = get_video_provider(settings)
        async with provider_audit_scope(session_id=session_id, application_id=application_id):
            room_config = await video_provider.create_room(session_id, str(link["expires_at"]))

        await db.execute(
            """
            INSERT INTO onboarding_session (
                session_id,
                link_id,
                video_provider,
                provider_room_id,
                started_at,
                session_status,
                user_agent,
                device_type
            ) VALUES (?, ?, ?, ?, ?, 'started', ?, ?)
            """,
            (
                session_id,
                link["link_id"],
                room_config.provider,
                room_config.room_name,
                now,
                user_agent,
                payload.client_context.device_type,
            ),
        )

        await db.execute(
            """
            INSERT INTO customer_application (
                application_id,
                session_id,
                full_name,
                consent_status,
                form_status,
                review_status
            ) VALUES (?, ?, ?, 'pending', 'draft', 'draft')
            """,
            (application_id, session_id, normalize_optional_text(link.get("customer_name"))),
        )

        await db.execute(
            "UPDATE campaign_link SET status = 'joined' WHERE link_id = ?",
            (link["link_id"],),
        )

        await emit_event(
            event_type="link_opened",
            session_id=session_id,
            application_id=application_id,
            actor_type="customer",
            payload={
                "link_id": link["link_id"],
                "opened_at": now,
                "entry_url": payload.client_context.entry_url or "/static/index.html",
            },
        )
        await emit_event(
            event_type="consent_prompted",
            session_id=session_id,
            application_id=application_id,
            actor_type="system",
            payload={
                "session_id": session_id,
                "prompt_version": CONSENT_PROMPT_VERSION,
                "display_text": CONSENT_NOTICE,
            },
        )
        await emit_event(
            event_type="consent_prompt_versioned",
            session_id=session_id,
            application_id=application_id,
            actor_type="system",
            payload={
                "prompt_version": CONSENT_PROMPT_VERSION,
                "prompt_text_hash": compute_checksum(CONSENT_NOTICE),
                "displayed_at": now,
            },
        )
        await emit_event(
            event_type="session_started",
            session_id=session_id,
            application_id=application_id,
            actor_type="system",
            payload={
                "session_id": session_id,
                "link_id": link["link_id"],
                "video_provider": room_config.provider,
                "provider_room_id": room_config.room_name,
            },
        )
        await emit_event(
            event_type="session_joined",
            session_id=session_id,
            application_id=application_id,
            actor_type="customer",
            payload={
                "session_id": session_id,
                "joined_at": now,
                "device_type": payload.client_context.device_type,
            },
        )
        if getattr(video_provider, "provider_name", "") == "daily" and room_config.provider == "mock":
            await emit_event(
                event_type="provider_fallback",
                session_id=session_id,
                application_id=application_id,
                actor_type="system",
                payload={
                    "provider_name": "daily",
                    "fallback_provider": "mock",
                    "operation": "create_room",
                    "error": "Daily room bootstrap degraded to mock mode.",
                },
            )
        await db.commit()

    return {
        "session_id": session_id,
        "link_id": link["link_id"],
        "application_id": application_id,
        "room_token": room_config.room_token,
        "room_config": room_config.model_dump(mode="python"),
        "consent_notice": {
            "display_text": CONSENT_NOTICE,
            "verbal_statement_required": True,
        },
        "feature_flags": {
            "capture_geo": True,
            "capture_recording": True,
            "age_confirmation_enabled": True,
        },
    }


@router.post("/session/metadata")
async def capture_metadata(payload: MetadataRequest, request: Request) -> dict[str, object]:
    settings = request.app.state.settings
    session_id = require_uuid_like(payload.session_id, "session_id")

    if payload.geo.permission_status == "granted" and (
        payload.geo.lat is None or payload.geo.lng is None
    ):
        raise api_error(
            400,
            "invalid_request",
            "Latitude and longitude are required when geo permission is granted.",
        )
    if payload.geo.accuracy_meters is not None and payload.geo.accuracy_meters < 0:
        raise api_error(400, "invalid_request", "geo.accuracy_meters cannot be negative.")

    async with database_transaction(settings.DATABASE_URL) as db:
        session = await _fetch_session_context(db, session_id)
        if session is None:
            raise api_error(404, "session_not_found", "Unknown session supplied.")

        if session["session_status"] in {"completed", "abandoned", "failed"}:
            raise api_error(409, "session_closed", "This session is already closed.")

        ip_address = payload.server_observed.ip_address or (
            request.client.host if request.client else None
        )
        received_at = payload.server_observed.received_at or utc_now_iso()

        await db.execute(
            """
            UPDATE onboarding_session
            SET
                ip_address = ?,
                user_agent = ?,
                device_type = ?,
                network_type = ?,
                geo_lat = ?,
                geo_lng = ?,
                geo_accuracy_meters = ?,
                geo_permission_status = ?,
                session_status = 'in_progress'
            WHERE session_id = ?
            """,
            (
                ip_address,
                payload.device.user_agent or session["user_agent"],
                payload.device.device_type,
                payload.device.network_type,
                payload.geo.lat,
                payload.geo.lng,
                payload.geo.accuracy_meters,
                payload.geo.permission_status,
                session_id,
            ),
        )

        await emit_event(
            event_type="metadata_captured",
            session_id=payload.session_id,
            application_id=session["application_id"],
            actor_type="system",
            payload={
                "session_id": session_id,
                "ip_address": ip_address,
                "geo_permission_status": payload.geo.permission_status,
                "device_type": payload.device.device_type,
                "network_type": payload.device.network_type,
                "captured_at": payload.captured_at or received_at,
                "received_at": received_at,
            },
        )

        if payload.geo.permission_status == "granted":
            await emit_event(
                event_type="geo_permission_granted",
                session_id=session_id,
                application_id=session["application_id"],
                actor_type="customer",
                payload={
                    "session_id": session_id,
                    "lat": payload.geo.lat,
                    "lng": payload.geo.lng,
                    "accuracy_meters": payload.geo.accuracy_meters,
                },
            )
        else:
            await emit_event(
                event_type="geo_permission_denied",
                session_id=session_id,
                application_id=session["application_id"],
                actor_type="customer",
                payload={
                    "session_id": session_id,
                    "reason": payload.geo.permission_status,
                },
            )

        await db.commit()

    return {
        "session_id": session_id,
        "session_status": "in_progress",
        "metadata_status": "stored",
        "fraud_signal_hints": (
            ["geo_captured"]
            if payload.geo.permission_status == "granted"
            else ["geo_signal_gap"]
        ),
    }


@router.post("/session/audio/upload")
async def upload_audio(
    request: Request,
    session_id: str = Form(...),
    audio: UploadFile = File(...),
    participant_name: str = Form(default="Applicant"),
    recording_started_at: str | None = Form(default=None),
    recording_stopped_at: str | None = Form(default=None),
    duration_ms: int | None = Form(default=None),
) -> dict[str, object]:
    settings = request.app.state.settings
    session_id = require_uuid_like(session_id, "session_id")
    content_type = _normalize_audio_content_type(audio)
    audio_bytes = await audio.read()
    if not audio_bytes:
        raise api_error(400, "invalid_request", "Uploaded audio file is empty.")

    started_at = recording_started_at or utc_now_iso()
    stopped_at = recording_stopped_at or utc_now_iso()
    duration_ms = max(int(duration_ms or 0), 0)
    stt_provider = get_stt_provider(settings)
    disk_path: Path | None = None
    audio_artifact_id: str | None = None
    transcript_result: dict[str, object] | None = None
    finalize_payload: TranscriptFinalizeRequest | None = None

    try:
        async with database_transaction(settings.DATABASE_URL) as db:
            session = await _fetch_session_context(db, session_id)
            if session is None:
                raise api_error(404, "session_not_found", "Unknown session supplied.")

            cursor = await db.execute(
                "SELECT COUNT(*) AS count FROM transcript_segment WHERE session_id = ?",
                (session_id,),
            )
            transcript_row = await cursor.fetchone()
            if transcript_row is not None and int(transcript_row["count"]) > 0:
                raise api_error(
                    409,
                    "transcript_already_finalized",
                    "Audio has already been processed for this session.",
                )

            extension = ALLOWED_AUDIO_TYPES[content_type]
            relative_path = f"audio/{session_id}-{generate_uuid()}{extension}"
            disk_path = _artifact_path(relative_path)
            disk_path.write_bytes(audio_bytes)
            storage_uri = _artifact_uri(relative_path)
            audio_artifact_id = generate_uuid()
            checksum = compute_checksum(audio_bytes)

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
                ) VALUES (?, ?, ?, 'recording', ?, ?, ?, 'audit_90d', ?)
                """,
                (
                    audio_artifact_id,
                    session["application_id"],
                    session_id,
                    storage_uri,
                    content_type,
                    stopped_at,
                    checksum,
                ),
            )
            await db.execute(
                """
                UPDATE onboarding_session
                SET recording_uri = ?, session_status = 'in_progress'
                WHERE session_id = ?
                """,
                (storage_uri, session_id),
            )

            await emit_event(
                event_type="recording_started",
                session_id=session_id,
                application_id=session["application_id"],
                actor_type="system",
                payload={
                    "session_id": session_id,
                    "recording_mode": "browser_media_recorder",
                    "recording_uri": storage_uri,
                    "started_at": started_at,
                    "participant_name": participant_name,
                },
                artifact_ref=audio_artifact_id,
            )
            await emit_event(
                event_type="recording_stopped",
                session_id=session_id,
                application_id=session["application_id"],
                actor_type="system",
                payload={
                    "session_id": session_id,
                    "recording_uri": storage_uri,
                    "duration_ms": duration_ms,
                    "stopped_at": stopped_at,
                },
                artifact_ref=audio_artifact_id,
            )
            await emit_event(
                event_type="artifact_created",
                session_id=session_id,
                application_id=session["application_id"],
                actor_type="system",
                payload={
                    "artifact_id": audio_artifact_id,
                    "artifact_type": "recording",
                    "storage_uri": storage_uri,
                    "checksum": checksum,
                },
                artifact_ref=audio_artifact_id,
            )

            async with provider_audit_scope(
                session_id=session_id,
                application_id=session["application_id"],
            ):
                transcript_segments = await stt_provider.transcribe(audio_bytes, content_type)
            if not transcript_segments:
                raise api_error(
                    422,
                    "transcription_failed",
                    "The STT provider did not return any transcript segments.",
                )

            finalize_payload = TranscriptFinalizeRequest(
                session_id=session_id,
                transcript_provider=getattr(stt_provider, "provider_name", "unknown"),
                transcript_reference=None,
                segments=[
                    TranscriptSegmentIn(
                        segment_id=segment.segment_id,
                        speaker=segment.speaker,
                        start_ms=segment.start_ms,
                        end_ms=segment.end_ms,
                        text=segment.text,
                        confidence=segment.confidence,
                        source_audio_uri=storage_uri,
                    )
                    for segment in transcript_segments
                ],
            )
            transcript_result = await _persist_transcript(db, finalize_payload, session)
            await db.commit()
    except Exception:
        if disk_path is not None and disk_path.exists() and transcript_result is None:
            disk_path.unlink(missing_ok=True)
        raise

    return {
        "session_id": session_id,
        "artifact_id": audio_artifact_id,
        "transcript_artifact_id": transcript_result["artifact_id"] if transcript_result else None,
        "transcript_segments": _serialize_segments(finalize_payload.segments),
        "segment_count": transcript_result["segment_count"] if transcript_result else 0,
    }


@router.post("/session/transcript/finalize")
async def finalize_transcript(
    payload: TranscriptFinalizeRequest,
    request: Request,
) -> dict[str, object]:
    settings = request.app.state.settings
    payload.session_id = require_uuid_like(payload.session_id, "session_id")
    payload.transcript_provider = require_non_empty(payload.transcript_provider, "transcript_provider")

    async with database_transaction(settings.DATABASE_URL) as db:
        session = await _fetch_session_context(db, payload.session_id)
        if session is None:
            raise api_error(404, "session_not_found", "Unknown session supplied.")

        result = await _persist_transcript(db, payload, session)
        await db.commit()

    return {
        "session_id": payload.session_id,
        "segment_count": result["segment_count"],
        "transcript_status": "finalized",
        "artifact_id": result["artifact_id"],
    }
