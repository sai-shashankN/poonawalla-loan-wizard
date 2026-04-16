from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from src.models.database import utc_now_iso


router = APIRouter(tags=["progress"])
_progress_queues: dict[str, asyncio.Queue[dict[str, Any]]] = {}


@router.get("/session/{session_id}/progress/stream")
async def stream_progress(session_id: str, request: Request) -> StreamingResponse:
    queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=64)
    _progress_queues[session_id] = queue

    async def event_generator():
        yield _sse_message(
            {
                "type": "connected",
                "session_id": session_id,
                "timestamp": utc_now_iso(),
            }
        )
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=30.0)
                    yield _sse_message(event)
                    if event.get("type") == "complete":
                        break
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            if _progress_queues.get(session_id) is queue:
                _progress_queues.pop(session_id, None)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


def publish_progress(
    session_id: str,
    stage: str,
    status: str,
    detail: dict[str, Any] | None = None,
) -> None:
    queue = _progress_queues.get(session_id)
    if queue is None:
        return

    event_type = "complete" if stage == "assessment" and status == "complete" else "progress"
    event = {
        "type": event_type,
        "session_id": session_id,
        "stage": stage,
        "status": status,
        "timestamp": utc_now_iso(),
        "detail": detail or {},
    }
    try:
        queue.put_nowait(event)
    except asyncio.QueueFull:
        return


def _sse_message(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload)}\n\n"
