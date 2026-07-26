from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Header, Request
from pydantic import BaseModel, Field

from src.api.http import api_error, require_non_empty, require_uuid_like
from src.models.database import (
    PROJECT_ROOT,
    database_transaction,
    generate_uuid,
    row_to_dict,
    utc_now_iso,
)
from src.services.finguard.audit_chain import append_event, verify_chain
from src.services.finguard.approval import evaluate_approval
from src.services.finguard.reviewer import create_review, load_review


router = APIRouter(prefix="/finguard", tags=["finguard"])
EVAL_ARTIFACT = PROJECT_ROOT / "artifacts" / "finguard_eval_report.json"


class ReviewDecisionRequest(BaseModel):
    reviewer_id: str = Field(min_length=2, max_length=255)
    decision: Literal["approve", "reject", "request_information"]
    notes: str = Field(min_length=3, max_length=2000)
    evidence_snapshot_checksum: str = Field(min_length=64, max_length=64)


@router.post("/reviews/{application_id}", status_code=201)
async def start_review(
    application_id: str,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict[str, Any]:
    application_id = require_uuid_like(application_id, "application_id")
    idempotency_key = require_non_empty(idempotency_key, "Idempotency-Key")
    if len(idempotency_key) > 255:
        raise api_error(400, "invalid_idempotency_key", "Idempotency-Key is too long.")
    async with database_transaction(request.app.state.settings.DATABASE_URL) as db:
        review = await create_review(
            db,
            application_id=application_id,
            idempotency_key=idempotency_key,
        )
    if review is None:
        raise api_error(404, "application_not_found", "No application exists for this ID.")
    return review


@router.get("/reviews/{review_run_id}")
async def get_review(review_run_id: str, request: Request) -> dict[str, Any]:
    review_run_id = require_uuid_like(review_run_id, "review_run_id")
    async with database_transaction(request.app.state.settings.DATABASE_URL) as db:
        review = await load_review(db, review_run_id)
    if review is None:
        raise api_error(404, "review_not_found", "No FinGuard review exists for this ID.")
    return review


@router.post("/reviews/{review_run_id}/decision")
async def decide_review(
    review_run_id: str,
    payload: ReviewDecisionRequest,
    request: Request,
) -> dict[str, Any]:
    review_run_id = require_uuid_like(review_run_id, "review_run_id")
    async with database_transaction(request.app.state.settings.DATABASE_URL) as db:
        review = await load_review(db, review_run_id)
        if review is None:
            raise api_error(404, "review_not_found", "No FinGuard review exists for this ID.")
        approval_check = evaluate_approval(
            current_status=review["status"],
            expected_checksum=review["evidence_snapshot_checksum"],
            provided_checksum=payload.evidence_snapshot_checksum,
            decision=payload.decision,
        )
        if approval_check["error"] == "review_not_awaiting_approval":
            raise api_error(409, "review_not_awaiting_approval", "Review already has a final decision.")
        if approval_check["error"] == "stale_evidence_snapshot":
            raise api_error(
                409,
                "stale_evidence_snapshot",
                "The reviewed evidence snapshot no longer matches the approval request.",
            )

        approval_id = generate_uuid()
        decided_at = utc_now_iso()
        await db.execute(
            """
            INSERT INTO finguard_approval (
                approval_id, review_run_id, reviewer_id, decision, notes,
                evidence_snapshot_checksum, decided_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                approval_id,
                review_run_id,
                payload.reviewer_id,
                payload.decision,
                payload.notes,
                payload.evidence_snapshot_checksum,
                decided_at,
            ),
        )
        await db.execute(
            "UPDATE finguard_review_run SET status = ?, completed_at = ? WHERE review_run_id = ?",
            (approval_check["status"], decided_at, review_run_id),
        )
        await append_event(
            db,
            review_run_id=review_run_id,
            event_type="reviewer.decision",
            actor_type="reviewer",
            actor_id=payload.reviewer_id,
            payload={
                "decision": payload.decision,
                "notes": payload.notes,
                "evidence_snapshot_checksum": payload.evidence_snapshot_checksum,
            },
        )
        await db.commit()
        updated = await load_review(db, review_run_id)
    return updated or {}


@router.get("/reviews/{review_run_id}/audit")
async def get_review_audit(review_run_id: str, request: Request) -> dict[str, Any]:
    review_run_id = require_uuid_like(review_run_id, "review_run_id")
    async with database_transaction(request.app.state.settings.DATABASE_URL) as db:
        exists = await load_review(db, review_run_id)
        if exists is None:
            raise api_error(404, "review_not_found", "No FinGuard review exists for this ID.")
        cursor = await db.execute(
            """
            SELECT * FROM finguard_audit_event
            WHERE review_run_id = ?
            ORDER BY sequence_no
            """,
            (review_run_id,),
        )
        events = []
        for row in await cursor.fetchall():
            event = row_to_dict(row) or {}
            event["payload"] = json.loads(event.pop("payload_json"))
            events.append(event)
    return {"review_run_id": review_run_id, "chain_valid": verify_chain(events), "events": events}


@router.get("/evaluations/latest")
async def latest_evaluation() -> dict[str, Any]:
    if not EVAL_ARTIFACT.exists():
        raise api_error(404, "evaluation_not_generated", "Run scripts/run_finguard_evals.py first.")
    return json.loads(EVAL_ARTIFACT.read_text(encoding="utf-8"))
