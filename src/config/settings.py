from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    DATABASE_URL: str = Field(default="sqlite:///./data/app.db")
    VIDEO_PROVIDER: Literal["daily", "twilio", "mock"] = "mock"
    STT_PROVIDER: Literal["mock", "deepgram", "whisper", "google"] = "mock"
    CV_PROVIDER: Literal["mock", "rekognition", "google"] = "mock"
    LLM_PROVIDER: Literal["mock", "claude", "gemini"] = "mock"
    DAILY_API_KEY: str | None = None
    DEEPGRAM_API_KEY: str | None = None
    ANTHROPIC_API_KEY: str | None = None
    AWS_REGION: str | None = None
    AWS_ACCESS_KEY_ID: str | None = None
    AWS_SECRET_ACCESS_KEY: str | None = None
    AWS_SESSION_TOKEN: str | None = None
    RESEND_API_KEY: str | None = None
    RESEND_FROM_EMAIL: str = "onboarding@example.com"
    DEEPGRAM_MODEL: str = "nova-2"
    WHISPER_MODEL_SIZE: str = "tiny"
    ANTHROPIC_MODEL: str = "claude-3-5-sonnet-latest"
    GCP_PROJECT_ID: str | None = None
    GCP_REGION: str = "asia-south1"
    GCP_SPEECH_LANGUAGE: str = "en-IN"
    GCP_SPEECH_ALTERNATIVE_LANGUAGES: str = "hi-IN"
    GCP_GEMINI_MODEL: str = "gemini-2.5-flash"
    GOOGLE_APPLICATION_CREDENTIALS: str | None = None
    MOCK_CV_ESTIMATED_AGE: float = 30.0
    MOCK_CV_CONFIDENCE: float = 0.82
    ML_MODELS_DIR: str = "models"
    ML_ENABLED: bool = True
    ML_RISK_WEIGHT: float = Field(default=0.7, ge=0.0, le=1.0)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
