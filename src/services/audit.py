from __future__ import annotations

from typing import Any

from src.models.database import (
    canonical_json,
    compute_checksum,
    generate_uuid,
    get_current_connection,
    utc_now_iso,
)


async def emit_event(
    event_type: str,
    session_id: str | None,
    application_id: str | None,
    actor_type: str,
    payload: dict[str, Any],
    artifact_ref: str | None = None,
) -> dict[str, Any]:
    event_id = generate_uuid()
    event_ts = utc_now_iso()
    event_body = {
        "event_id": event_id,
        "application_id": application_id,
        "session_id": session_id,
        "event_type": event_type,
        "event_ts": event_ts,
        "actor_type": actor_type,
        "artifact_ref": artifact_ref,
        "payload": payload,
    }
    checksum = compute_checksum(event_body)

    db = get_current_connection()
    await db.execute(
        """
        INSERT INTO audit_event (
            event_id,
            application_id,
            session_id,
            event_type,
            event_ts,
            actor_type,
            artifact_ref,
            payload_json,
            checksum
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            event_id,
            application_id,
            session_id,
            event_type,
            event_ts,
            actor_type,
            artifact_ref,
            canonical_json(payload),
            checksum,
        ),
    )

    return {
        "event_id": event_id,
        "event_ts": event_ts,
        "checksum": checksum,
    }
