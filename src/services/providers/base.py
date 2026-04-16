from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Literal

from pydantic import BaseModel, Field


PersonaType = Literal[
    "stable_salaried",
    "cashflow_sensitive",
    "credit_rebuilder",
    "thin_file_emerging",
    "self_employed_growth",
    "unclear",
]


class TranscriptSegment(BaseModel):
    segment_id: str | None = None
    speaker: Literal["customer", "agent", "system", "unknown"] = "unknown"
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    text: str
    confidence: float | None = Field(default=None, ge=0, le=1)
    source_audio_uri: str | None = None


class CVResult(BaseModel):
    estimated_age: float | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    frame_ref: str | None = None


class ConfidenceIndicators(BaseModel):
    income_confidence: float | None = Field(default=None, ge=0, le=1)
    purpose_confidence: float | None = Field(default=None, ge=0, le=1)
    employment_confidence: float | None = Field(default=None, ge=0, le=1)
    consent_confidence: float | None = Field(default=None, ge=0, le=1)


class NormalizedFields(BaseModel):
    employment_type: str | None = None
    loan_purpose: str | None = None
    requested_amount: float | None = None
    requested_tenure_months: int | None = None


class LLMClassification(BaseModel):
    persona: PersonaType
    intent_summary: str
    confidence_indicators: ConfidenceIndicators = Field(
        default_factory=ConfidenceIndicators
    )
    normalized_fields: NormalizedFields = Field(default_factory=NormalizedFields)
    red_flags: list[str] = Field(default_factory=list)


class VideoRoomConfig(BaseModel):
    provider: Literal["daily", "mock"]
    room_name: str
    room_url: str
    room_token: str
    expires_at: str
    mock_mode: bool = False
    simulate_interview: bool = False


class STTProvider(ABC):
    provider_name = "base-stt"

    @abstractmethod
    async def transcribe(self, audio_data: bytes, mime_type: str) -> list[TranscriptSegment]:
        raise NotImplementedError


class CVProvider(ABC):
    provider_name = "base-cv"

    @abstractmethod
    async def estimate_age(self, image_data: bytes) -> CVResult:
        raise NotImplementedError


class LLMProvider(ABC):
    provider_name = "base-llm"
    model_name = "unknown"
    prompt_version = "1.0"

    @abstractmethod
    async def classify(
        self,
        transcript_text: str,
        application_context: dict[str, Any],
    ) -> LLMClassification:
        raise NotImplementedError


class VideoProvider(ABC):
    provider_name = "base-video"

    @abstractmethod
    async def create_room(self, session_id: str, expires_at: str) -> VideoRoomConfig:
        raise NotImplementedError

    @abstractmethod
    async def get_room_token(self, room_name: str, participant_name: str) -> str:
        raise NotImplementedError
