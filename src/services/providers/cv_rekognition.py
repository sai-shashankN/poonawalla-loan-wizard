from __future__ import annotations

import asyncio

import structlog

from src.services.providers.base import CVProvider, CVResult
from src.services.providers.cv_mock import MockCVProvider
from src.services.providers.runtime import record_provider_fallback


logger = structlog.get_logger(__name__)


class RekognitionCVProvider(CVProvider):
    provider_name = "rekognition"

    def __init__(
        self,
        region: str,
        access_key_id: str | None = None,
        secret_access_key: str | None = None,
        session_token: str | None = None,
    ) -> None:
        self.region = region
        self.access_key_id = access_key_id
        self.secret_access_key = secret_access_key
        self.session_token = session_token
        self._fallback = MockCVProvider()

    async def estimate_age(self, image_data: bytes) -> CVResult:
        try:
            return await asyncio.to_thread(self._estimate_age_sync, image_data)
        except Exception as exc:
            await record_provider_fallback(
                provider_name=self.provider_name,
                fallback_provider=self._fallback.provider_name,
                operation="estimate_age",
                exc=exc,
            )
            return await self._fallback.estimate_age(image_data)

    def _estimate_age_sync(self, image_data: bytes) -> CVResult:
        try:
            import boto3
        except ImportError as exc:
            raise RuntimeError("boto3 is not installed.") from exc

        client_kwargs = {"service_name": "rekognition", "region_name": self.region}
        if self.access_key_id and self.secret_access_key:
            client_kwargs.update(
                {
                    "aws_access_key_id": self.access_key_id,
                    "aws_secret_access_key": self.secret_access_key,
                }
            )
        if self.session_token:
            client_kwargs["aws_session_token"] = self.session_token

        client = boto3.client(**client_kwargs)
        response = client.detect_faces(Image={"Bytes": image_data}, Attributes=["ALL"])
        face_details = response.get("FaceDetails") or []
        if not face_details:
            return CVResult(estimated_age=None, confidence=None, frame_ref=None)

        primary_face = face_details[0]
        age_range = primary_face.get("AgeRange") or {}
        low = age_range.get("Low")
        high = age_range.get("High")
        if low is None or high is None:
            return CVResult(estimated_age=None, confidence=None, frame_ref=None)

        width = max(0, float(high) - float(low))
        midpoint = (float(low) + float(high)) / 2
        confidence = round(max(0.3, min(0.98, 1 - min(width, 40.0) / 50.0)), 2)
        return CVResult(
            estimated_age=round(midpoint, 1),
            confidence=confidence,
            frame_ref="rekognition://face/0",
        )
