from __future__ import annotations

from datetime import UTC, datetime, timedelta

from src.services.providers.base import VideoProvider, VideoRoomConfig


class MockVideoProvider(VideoProvider):
    provider_name = "mock"

    async def create_room(self, session_id: str, expires_at: str) -> VideoRoomConfig:
        room_name = f"mock-room-{session_id[:8]}"
        room_token = await self.get_room_token(room_name, f"Applicant-{session_id[:6]}")
        return VideoRoomConfig(
            provider="mock",
            room_name=room_name,
            room_url=f"mock://interview/{room_name}",
            room_token=room_token,
            expires_at=expires_at,
            mock_mode=True,
            simulate_interview=True,
        )

    async def get_room_token(self, room_name: str, participant_name: str) -> str:
        safe_name = participant_name.strip().lower().replace(" ", "-") or "participant"
        timestamp = int(datetime.now(UTC).timestamp())
        return f"mock-room-token-{room_name}-{safe_name}-{timestamp}"


def mock_expiry_iso(hours_from_now: int = 1) -> str:
    return (
        (datetime.now(UTC) + timedelta(hours=hours_from_now))
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )
