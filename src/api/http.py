from __future__ import annotations

import uuid
from typing import Any

from fastapi import HTTPException


def api_error(
    status_code: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> HTTPException:
    return HTTPException(
        status_code=status_code,
        detail={
            "code": code,
            "message": message,
            "details": details or {},
        },
    )


def require_non_empty(value: str, field_name: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise api_error(400, "invalid_request", f"{field_name} cannot be empty.")
    return normalized


def normalize_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.strip()
    return normalized or None


def require_uuid_like(value: str, field_name: str) -> str:
    normalized = require_non_empty(value, field_name)
    try:
        return str(uuid.UUID(normalized))
    except ValueError as exc:
        raise api_error(400, "invalid_request", f"{field_name} is not a valid ID.") from exc
