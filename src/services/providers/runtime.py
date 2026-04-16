from __future__ import annotations

from contextlib import asynccontextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import AsyncIterator

import structlog

from src.models.database import peek_current_connection
from src.services.audit import emit_event


logger = structlog.get_logger(__name__)


@dataclass(slots=True)
class ProviderAuditContext:
    session_id: str | None
    application_id: str | None


_provider_context: ContextVar[ProviderAuditContext | None] = ContextVar(
    "provider_audit_context",
    default=None,
)


@asynccontextmanager
async def provider_audit_scope(
    session_id: str | None,
    application_id: str | None,
) -> AsyncIterator[None]:
    token = _provider_context.set(
        ProviderAuditContext(session_id=session_id, application_id=application_id)
    )
    try:
        yield
    finally:
        _provider_context.reset(token)


async def record_provider_fallback(
    provider_name: str,
    fallback_provider: str,
    operation: str,
    exc: BaseException,
) -> None:
    logger.warning(
        "provider_fallback",
        provider_name=provider_name,
        fallback_provider=fallback_provider,
        operation=operation,
        error=str(exc),
    )

    if peek_current_connection() is None:
        return

    context = _provider_context.get()
    if context is None:
        return

    try:
        await emit_event(
            event_type="provider_fallback",
            session_id=context.session_id,
            application_id=context.application_id,
            actor_type="system",
            payload={
                "provider_name": provider_name,
                "fallback_provider": fallback_provider,
                "operation": operation,
                "error": str(exc),
            },
        )
    except Exception as audit_exc:
        logger.warning(
            "provider_fallback_audit_failed",
            provider_name=provider_name,
            operation=operation,
            error=str(audit_exc),
        )
