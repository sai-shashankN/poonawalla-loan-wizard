from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, File, Form, Request, UploadFile

from src.api.http import api_error, require_uuid_like
from src.models.database import (
    PROJECT_ROOT,
    compute_checksum,
    database_transaction,
    generate_uuid,
    row_to_dict,
    utc_now_iso,
)
from src.services.audit import emit_event


router = APIRouter(tags=["video"])

ARTIFACT_ROOT = PROJECT_ROOT / "data" / "artifacts"
ALLOWED_VIDEO_TYPES = {
    "video/webm": ".webm",
    "video/mp4": ".mp4",
    "application/octet-stream": ".webm",
}


def _artifact_path(relative_path: str) -> Path:
    target = ARTIFACT_ROOT / relative_path
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def _artifact_uri(relative_path: str) -> str:
    return "local://artifacts/" + relative_path.replace("\\", "/")


def _normalize_video_content_type(video: UploadFile) -> tuple[str, str]:
    content_type = (video.content_type or "application/octet-stream").lower()
    if content_type in ALLOWED_VIDEO_TYPES:
        return content_type, ALLOWED_VIDEO_TYPES[content_type]
    if video.filename:
        suffix = Path(video.filename).suffix.lower()
        if suffix == ".mp4":
            return "video/mp4", ".mp4"
        if suffix == ".webm":
            return "video/webm", ".webm"
    return "video/webm", ".webm"


@router.post("/session/video/upload")
async def upload_video(
    request: Request,
    session_id: str = Form(...),
    video: UploadFile = File(...),
    duration_hint: str | None = Form(default=None),
) -> dict[str, object]:
    settings = request.app.state.settings
    session_id = require_uuid_like(session_id, "session_id")
    content_type, extension = _normalize_video_content_type(video)
    video_bytes = await video.read()
    if not video_bytes:
        raise api_error(400, "invalid_request", "Uploaded video file is empty.")

    disk_path: Path | None = None
    artifact_id: str | None = None
    storage_uri = ""
    checksum = ""
    committed = False

    try:
        async with database_transaction(settings.DATABASE_URL) as db:
            cursor = await db.execute(
                """
                SELECT s.session_id, a.application_id
                FROM onboarding_session s
                LEFT JOIN customer_application a ON a.session_id = s.session_id
                WHERE s.session_id = ?
                """,
                (session_id,),
            )
            session = row_to_dict(await cursor.fetchone())
            if session is None:
                raise api_error(404, "session_not_found", "Unknown session supplied.")

            relative_path = f"video/{session_id}-{generate_uuid()}{extension}"
            disk_path = _artifact_path(relative_path)
            disk_path.write_bytes(video_bytes)
            storage_uri = _artifact_uri(relative_path)
            artifact_id = generate_uuid()
            checksum = compute_checksum(video_bytes)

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
                ) VALUES (?, ?, ?, 'video_recording', ?, ?, datetime('now'), 'audit_90d', ?)
                """,
                (
                    artifact_id,
                    session["application_id"],
                    session_id,
                    storage_uri,
                    content_type,
                    utc_now_iso(),
                    checksum,
                ),
            )

            await emit_event(
                event_type="video_uploaded",
                session_id=session_id,
                application_id=session["application_id"],
                actor_type="system",
                payload={
                    "session_id": session_id,
                    "artifact_id": artifact_id,
                    "file_size": len(video_bytes),
                    "mime_type": content_type,
                    "duration_hint": duration_hint,
                },
                artifact_ref=artifact_id,
            )
            await emit_event(
                event_type="artifact_created",
                session_id=session_id,
                application_id=session["application_id"],
                actor_type="system",
                payload={
                    "artifact_id": artifact_id,
                    "artifact_type": "video_recording",
                    "storage_uri": storage_uri,
                    "checksum": checksum,
                },
                artifact_ref=artifact_id,
            )
            await db.commit()
            committed = True
    except Exception:
        if disk_path is not None and disk_path.exists() and not committed:
            disk_path.unlink(missing_ok=True)
        raise

    return {
        "artifact_id": artifact_id,
        "storage_uri": storage_uri,
        "checksum": checksum,
        "status": "stored",
    }
