from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

from src.config.settings import Settings
from src.services.providers import (
    CVProvider,
    DeepgramSTTProvider,
    DailyVideoProvider,
    LLMProvider,
    MockCVProvider,
    MockLLMProvider,
    MockSTTProvider,
    MockVideoProvider,
    RekognitionCVProvider,
    STTProvider,
    VideoProvider,
    WhisperSTTProvider,
)
from src.services.providers.cv_google import GoogleCVProvider
from src.services.providers.llm_claude import ClaudeLLMProvider
from src.services.providers.llm_gemini import GeminiLLMProvider
from src.services.providers.stt_google import GoogleSTTProvider


def get_stt_provider(settings: Settings) -> STTProvider:
    if settings.STT_PROVIDER == "deepgram":
        if settings.DEEPGRAM_API_KEY:
            return DeepgramSTTProvider(
                api_key=settings.DEEPGRAM_API_KEY,
                model=settings.DEEPGRAM_MODEL,
            )
        return WhisperSTTProvider(model_size=settings.WHISPER_MODEL_SIZE)
    if settings.STT_PROVIDER == "whisper":
        return WhisperSTTProvider(model_size=settings.WHISPER_MODEL_SIZE)
    if settings.STT_PROVIDER == "google":
        reason = _google_provider_unavailable_reason(
            project_id=settings.GCP_PROJECT_ID,
            credentials_path=settings.GOOGLE_APPLICATION_CREDENTIALS,
            required_modules=["google.cloud.speech"],
        )
        if reason is None:
            return GoogleSTTProvider(
                project_id=settings.GCP_PROJECT_ID or "",
                language_code=settings.GCP_SPEECH_LANGUAGE,
                alternative_language_codes=_split_csv(
                    settings.GCP_SPEECH_ALTERNATIVE_LANGUAGES
                ),
                credentials_path=settings.GOOGLE_APPLICATION_CREDENTIALS,
            )
        return _with_degraded_reason(MockSTTProvider(), reason)
    return MockSTTProvider()


def get_cv_provider(settings: Settings) -> CVProvider:
    if settings.CV_PROVIDER == "rekognition":
        if settings.AWS_REGION and settings.AWS_ACCESS_KEY_ID and settings.AWS_SECRET_ACCESS_KEY:
            return RekognitionCVProvider(
                region=settings.AWS_REGION,
                access_key_id=settings.AWS_ACCESS_KEY_ID,
                secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                session_token=settings.AWS_SESSION_TOKEN,
            )
    mock_provider = MockCVProvider(
        estimated_age=settings.MOCK_CV_ESTIMATED_AGE,
        confidence=settings.MOCK_CV_CONFIDENCE,
    )
    if settings.CV_PROVIDER == "google":
        reason = _google_provider_unavailable_reason(
            project_id=settings.GCP_PROJECT_ID,
            credentials_path=settings.GOOGLE_APPLICATION_CREDENTIALS,
            required_modules=["google.cloud.vision", "google.genai"],
        )
        if reason is None:
            return GoogleCVProvider(
                project_id=settings.GCP_PROJECT_ID or "",
                region=settings.GCP_REGION,
                gemini_model=settings.GCP_GEMINI_MODEL,
                credentials_path=settings.GOOGLE_APPLICATION_CREDENTIALS,
            )
        return _with_degraded_reason(mock_provider, reason)
    return mock_provider


def get_video_provider(settings: Settings) -> VideoProvider:
    if settings.VIDEO_PROVIDER == "daily" and settings.DAILY_API_KEY:
        return DailyVideoProvider(api_key=settings.DAILY_API_KEY)
    return MockVideoProvider()


def get_llm_provider(settings: Settings) -> LLMProvider:
    if settings.LLM_PROVIDER == "claude" and settings.ANTHROPIC_API_KEY:
        return ClaudeLLMProvider(
            api_key=settings.ANTHROPIC_API_KEY,
            model_name=settings.ANTHROPIC_MODEL,
        )
    if settings.LLM_PROVIDER == "gemini":
        reason = _google_provider_unavailable_reason(
            project_id=settings.GCP_PROJECT_ID,
            credentials_path=settings.GOOGLE_APPLICATION_CREDENTIALS,
            required_modules=["google.genai"],
        )
        if reason is None:
            return GeminiLLMProvider(
                project_id=settings.GCP_PROJECT_ID or "",
                region=settings.GCP_REGION,
                model_name=settings.GCP_GEMINI_MODEL,
                credentials_path=settings.GOOGLE_APPLICATION_CREDENTIALS,
            )
        return _with_degraded_reason(MockLLMProvider(), reason)
    return MockLLMProvider()


def describe_provider_modes(settings: Settings) -> dict[str, dict[str, Any]]:
    providers = {
        "video": (settings.VIDEO_PROVIDER, get_video_provider(settings)),
        "stt": (settings.STT_PROVIDER, get_stt_provider(settings)),
        "cv": (settings.CV_PROVIDER, get_cv_provider(settings)),
        "llm": (settings.LLM_PROVIDER, get_llm_provider(settings)),
    }
    described: dict[str, dict[str, Any]] = {}
    for capability, (requested, provider) in providers.items():
        mode = {
            "requested": requested,
            "active": provider.provider_name,
            "mode": _provider_mode(provider.provider_name),
            "degraded": requested != provider.provider_name,
        }
        degraded_reason = getattr(provider, "degraded_reason", None)
        if degraded_reason:
            mode["reason"] = degraded_reason
        described[capability] = mode
    return described


def _provider_mode(provider_name: str) -> str:
    if provider_name == "mock":
        return "mock"
    if provider_name == "whisper":
        return "local"
    return "real"


def _google_provider_unavailable_reason(
    *,
    project_id: str | None,
    credentials_path: str | None,
    required_modules: list[str],
) -> str | None:
    if not project_id:
        return "project_id_missing"
    if not credentials_path or not Path(credentials_path).exists():
        return "credentials_file_missing"
    if not all(importlib.util.find_spec(module_name) for module_name in required_modules):
        return "sdk_not_installed"
    return None


def _split_csv(raw_value: str) -> list[str]:
    return [item.strip() for item in raw_value.split(",") if item.strip()]


def _with_degraded_reason(provider: Any, reason: str) -> Any:
    setattr(provider, "degraded_reason", reason)
    return provider
