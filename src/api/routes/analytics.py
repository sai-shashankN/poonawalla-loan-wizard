from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from src.models.database import database_connection
from src.services.analytics import get_funnel_metrics, get_operational_metrics


router = APIRouter(tags=["analytics"])


@router.get("/analytics/funnel")
async def analytics_funnel(request: Request) -> dict[str, Any]:
    settings = request.app.state.settings
    async with database_connection(settings.DATABASE_URL) as db:
        return await get_funnel_metrics(db)


@router.get("/analytics/metrics")
async def analytics_metrics(request: Request) -> dict[str, Any]:
    settings = request.app.state.settings
    async with database_connection(settings.DATABASE_URL) as db:
        return await get_operational_metrics(db)
