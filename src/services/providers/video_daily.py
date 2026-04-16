from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import structlog

from src.services.providers.base import VideoProvider, VideoRoomConfig
from src.services.providers.runtime import record_provider_fallback
from src.services.providers.video_mock import MockVideoProvider, mock_expiry_iso


logger = structlog.get_logger(__name__)


class DailyVideoProvider(VideoProvider):
    provider_name = "daily"
    base_url = "https://api.daily.co/v1"

    def __init__(self, api_key: str, domain: str | None = None) -> None:
        self.api_key = api_key
        self.domain = domain
        self._fallback = MockVideoProvider()
        self._room_expiries: dict[str, int] = {}

    async def create_room(self, session_id: str, expires_at: str) -> VideoRoomConfig:
        if not self.api_key:
            return await self._fallback.create_room(session_id, expires_at or mock_expiry_iso())

        room_name = f"ps3-{session_id[:12]}".lower()
        expiry_ts = self._to_epoch_seconds(expires_at)
        payload = {
            "name": room_name,
            "privacy": "private",
            "properties": {
                "exp": expiry_ts,
                "enable_prejoin_ui": True,
                "enable_chat": False,
                "enable_screenshare": False,
                "start_video_off": False,
                "start_audio_off": False,
            },
        }

        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.post(
                    f"{self.base_url}/rooms",
                    headers=self._headers(),
                    json=payload,
                )
                response.raise_for_status()
                room_payload = response.json()

            room_url = str(room_payload.get("url") or self._room_url(room_name))
            self._room_expiries[room_name] = expiry_ts
            room_token = await self.get_room_token(
                room_name=room_name,
                participant_name=f"Applicant {session_id[:6]}",
            )
            return VideoRoomConfig(
                provider="daily",
                room_name=str(room_payload.get("name") or room_name),
                room_url=room_url,
                room_token=room_token,
                expires_at=expires_at or mock_expiry_iso(),
                mock_mode=False,
                simulate_interview=False,
            )
        except Exception as exc:
            await record_provider_fallback(
                provider_name=self.provider_name,
                fallback_provider=self._fallback.provider_name,
                operation="create_room",
                exc=exc,
            )
            return await self._fallback.create_room(session_id, expires_at or mock_expiry_iso())

    async def get_room_token(self, room_name: str, participant_name: str) -> str:
        if not self.api_key:
            return await self._fallback.get_room_token(room_name, participant_name)

        exp = self._room_expiries.get(room_name, self._to_epoch_seconds(None))
        payload = {
            "properties": {
                "room_name": room_name,
                "user_name": participant_name,
                "exp": exp,
                "eject_at_token_exp": True,
                "is_owner": False,
                "enable_recording": "cloud",
            }
        }

        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.post(
                    f"{self.base_url}/meeting-tokens",
                    headers=self._headers(),
                    json=payload,
                )
                response.raise_for_status()
                data = response.json()
            token = data.get("token")
            if not isinstance(token, str) or not token.strip():
                raise RuntimeError("Daily meeting token response did not include a token.")
            return token
        except Exception as exc:
            await record_provider_fallback(
                provider_name=self.provider_name,
                fallback_provider=self._fallback.provider_name,
                operation="get_room_token",
                exc=exc,
            )
            return await self._fallback.get_room_token(room_name, participant_name)

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def _room_url(self, room_name: str) -> str:
        if self.domain:
            return f"https://{self.domain}/{room_name}"
        return f"https://{room_name}.daily.co"

    def _to_epoch_seconds(self, value: str | None) -> int:
        if not value:
            return int((datetime.now(UTC) + timedelta(hours=1)).timestamp())
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)
        return int(parsed.timestamp())
