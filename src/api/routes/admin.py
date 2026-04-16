from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from src.api.http import api_error, normalize_optional_text, require_non_empty
from src.models.database import (
    PROJECT_ROOT,
    database_transaction,
    generate_uuid,
    hash_token,
    initialize_database,
    resolve_database_path,
)
from src.services.audit import emit_event
from src.services.campaign_delivery import send_campaign_email
from src.services.demo_fixtures import clear_demo_data, seed_demo_data, seed_demo_edge_cases


router = APIRouter(tags=["admin"])
ARTIFACT_ROOT = PROJECT_ROOT / "data" / "artifacts"


class GenerateLinkRequest(BaseModel):
    channel: str
    campaign_name: str
    customer_ref: str | None = None
    customer_name: str | None = None
    customer_email: str | None = None
    deliver: bool = False
    expires_in_minutes: int = Field(default=60, ge=1, le=1440)


class SeedDemoRequest(BaseModel):
    include_edge_cases: bool = True


@router.post("/admin/generate-link")
async def generate_link(payload: GenerateLinkRequest, request: Request) -> dict[str, object]:
    settings = request.app.state.settings
    channel = require_non_empty(payload.channel, "channel").lower()
    if channel not in {"sms", "whatsapp", "email", "campaign"}:
        raise api_error(400, "invalid_request", "Unsupported channel supplied.")
    campaign_name = require_non_empty(payload.campaign_name, "campaign_name")
    customer_name = normalize_optional_text(payload.customer_name)
    customer_email = normalize_optional_text(payload.customer_email)
    if payload.deliver and not customer_email:
        raise api_error(400, "invalid_request", "customer_email is required when deliver=true.")

    link_id = generate_uuid()
    raw_token = secrets.token_urlsafe(24)
    issued_at = datetime.now(UTC).replace(microsecond=0)
    expires_at = (issued_at + timedelta(minutes=payload.expires_in_minutes)).isoformat().replace(
        "+00:00",
        "Z",
    )
    onboarding_url = f"{str(request.base_url).rstrip('/')}/static/index.html?token={raw_token}"
    delivery_result: dict[str, object] = {"status": "not_requested"}

    async with database_transaction(settings.DATABASE_URL) as db:
        await db.execute(
            """
            INSERT INTO campaign_link (
                link_id,
                channel,
                campaign_name,
                issued_at,
                expires_at,
                token_hash,
                customer_ref,
                customer_name,
                customer_email,
                status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'issued')
            """,
            (
                link_id,
                channel,
                campaign_name,
                issued_at.isoformat().replace("+00:00", "Z"),
                expires_at,
                hash_token(raw_token),
                normalize_optional_text(payload.customer_ref),
                customer_name,
                customer_email,
            ),
        )
        await emit_event(
            event_type="link_issued",
            session_id=None,
            application_id=None,
            actor_type="system",
            payload={
                "link_id": link_id,
                "channel": channel,
                "campaign_name": campaign_name,
                "expires_at": expires_at,
            },
        )

        if payload.deliver and customer_email:
            await emit_event(
                event_type="link_delivery_requested",
                session_id=None,
                application_id=None,
                actor_type="system",
                payload={
                    "link_id": link_id,
                    "channel": channel,
                    "campaign_name": campaign_name,
                    "customer_name": customer_name,
                    "customer_email": customer_email,
                    "onboarding_url": onboarding_url,
                },
            )
            delivery_result = await send_campaign_email(
                customer_name=customer_name or "Customer",
                customer_email=customer_email,
                onboarding_url=onboarding_url,
                campaign_name=campaign_name,
            )
            if delivery_result["status"] == "delivered":
                await db.execute(
                    """
                    UPDATE campaign_link
                    SET status = 'delivered', delivered_at = ?, delivery_ref = ?
                    WHERE link_id = ?
                    """,
                    (
                        delivery_result.get("delivered_at"),
                        delivery_result.get("message_id"),
                        link_id,
                    ),
                )
                await emit_event(
                    event_type="link_delivered",
                    session_id=None,
                    application_id=None,
                    actor_type="system",
                    payload={
                        "link_id": link_id,
                        "customer_email": customer_email,
                        "delivered_at": delivery_result.get("delivered_at"),
                        "delivery_ref": delivery_result.get("message_id"),
                    },
                )
            else:
                await emit_event(
                    event_type="link_delivery_failed",
                    session_id=None,
                    application_id=None,
                    actor_type="system",
                    payload={
                        "link_id": link_id,
                        "customer_email": customer_email,
                        "status": delivery_result.get("status"),
                        "error": delivery_result.get("error"),
                        "reason": delivery_result.get("reason"),
                    },
                )
        await db.commit()

    return {
        "link_id": link_id,
        "token": raw_token,
        "full_url_path": f"/static/index.html?token={raw_token}",
        "onboarding_url": onboarding_url,
        "delivery": delivery_result,
    }


@router.post("/admin/reset")
async def reset_demo_state(request: Request) -> dict[str, object]:
    settings = request.app.state.settings
    if ARTIFACT_ROOT.exists():
        for child in ARTIFACT_ROOT.rglob("*"):
            if child.is_file():
                child.unlink(missing_ok=True)

    db_target = resolve_database_path(settings.DATABASE_URL)
    if db_target != ":memory:":
        db_path = Path(db_target)
        if db_path.exists():
            db_path.unlink()

    await initialize_database(settings.DATABASE_URL)

    return {
        "status": "reset",
        "database": "recreated",
        "policy_config_preserved": True,
    }


@router.post("/admin/seed-demo")
async def seed_demo(payload: SeedDemoRequest, request: Request) -> dict[str, object]:
    settings = request.app.state.settings
    async with database_transaction(settings.DATABASE_URL) as db:
        await clear_demo_data(db)
        happy_path = await seed_demo_data(db)
        edge_cases = await seed_demo_edge_cases(db) if payload.include_edge_cases else {}
        await db.commit()

    return {
        "status": "seeded",
        "demo_application_id": happy_path["application_id"],
        "summary_path": happy_path["summary_path"],
        "edge_cases": edge_cases,
    }
