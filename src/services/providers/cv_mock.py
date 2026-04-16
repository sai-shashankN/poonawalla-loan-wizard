from __future__ import annotations

from src.services.providers.base import CVProvider, CVResult


class MockCVProvider(CVProvider):
    provider_name = "mock"

    def __init__(self, estimated_age: float = 30.0, confidence: float = 0.82) -> None:
        self.estimated_age = estimated_age
        self.confidence = confidence

    async def estimate_age(self, image_data: bytes) -> CVResult:
        return CVResult(
            estimated_age=round(float(self.estimated_age), 1),
            confidence=round(float(self.confidence), 2),
            frame_ref="mock://cv/default-frame",
        )
