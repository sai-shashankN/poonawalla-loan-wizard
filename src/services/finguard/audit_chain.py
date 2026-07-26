from __future__ import annotations

from typing import Any

from src.models.database import (
    ResilientConnection,
    canonical_json,
    compute_checksum,
    generate_uuid,
    utc_now_iso,
)


def event_checksum(
    *,
    review_run_id: str,
    sequence_no: int,
    event_type: str,
    actor_type: str,
    actor_id: str | None,
    payload: dict[str, Any],
    previous_checksum: str | None,
    event_ts: str,
) -> str:
    return compute_checksum(
        {
            "review_run_id": review_run_id,
            "sequence_no": sequence_no,
            "event_type": event_type,
            "actor_type": actor_type,
            "actor_id": actor_id,
            "payload": payload,
            "previous_checksum": previous_checksum,
            "event_ts": event_ts,
        }
    )


async def append_event(
    db: ResilientConnection,
    *,
    review_run_id: str,
    event_type: str,
    actor_type: str,
    payload: dict[str, Any],
    actor_id: str | None = None,
) -> dict[str, Any]:
    cursor = await db.execute(
        """
        SELECT sequence_no, checksum
        FROM finguard_audit_event
        WHERE review_run_id = ?
        ORDER BY sequence_no DESC
        LIMIT 1
        """,
        (review_run_id,),
    )
    previous = await cursor.fetchone()
    sequence_no = int(previous["sequence_no"]) + 1 if previous is not None else 1
    previous_checksum = str(previous["checksum"]) if previous is not None else None
    event_ts = utc_now_iso()
    checksum = event_checksum(
        review_run_id=review_run_id,
        sequence_no=sequence_no,
        event_type=event_type,
        actor_type=actor_type,
        actor_id=actor_id,
        payload=payload,
        previous_checksum=previous_checksum,
        event_ts=event_ts,
    )
    event_id = generate_uuid()
    await db.execute(
        """
        INSERT INTO finguard_audit_event (
            event_id, review_run_id, sequence_no, event_type, actor_type,
            actor_id, payload_json, previous_checksum, checksum, event_ts
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            event_id,
            review_run_id,
            sequence_no,
            event_type,
            actor_type,
            actor_id,
            canonical_json(payload),
            previous_checksum,
            checksum,
            event_ts,
        ),
    )
    return {
        "event_id": event_id,
        "review_run_id": review_run_id,
        "sequence_no": sequence_no,
        "event_type": event_type,
        "actor_type": actor_type,
        "actor_id": actor_id,
        "payload": payload,
        "previous_checksum": previous_checksum,
        "checksum": checksum,
        "event_ts": event_ts,
    }


def verify_chain(events: list[dict[str, Any]]) -> bool:
    previous_checksum: str | None = None
    for expected_sequence, event in enumerate(events, start=1):
        if int(event["sequence_no"]) != expected_sequence:
            return False
        if event.get("previous_checksum") != previous_checksum:
            return False
        expected = event_checksum(
            review_run_id=event["review_run_id"],
            sequence_no=expected_sequence,
            event_type=event["event_type"],
            actor_type=event["actor_type"],
            actor_id=event.get("actor_id"),
            payload=event["payload"],
            previous_checksum=previous_checksum,
            event_ts=event["event_ts"],
        )
        if expected != event["checksum"]:
            return False
        previous_checksum = event["checksum"]
    return True
