from __future__ import annotations

import asyncio
import os
from typing import Any

from src.services.providers.base import STTProvider, TranscriptSegment
from src.services.providers.runtime import record_provider_fallback
from src.services.providers.stt_mock import MockSTTProvider

try:
    from google.cloud import speech
except Exception as exc:  # pragma: no cover - import guard for optional SDK
    speech = None
    _SPEECH_IMPORT_ERROR = exc
else:
    _SPEECH_IMPORT_ERROR = None


class GoogleSTTProvider(STTProvider):
    provider_name = "google"

    def __init__(
        self,
        project_id: str,
        language_code: str,
        alternative_language_codes: list[str],
        credentials_path: str | None = None,
    ) -> None:
        self.project_id = project_id
        self.language_code = language_code
        self.alternative_language_codes = alternative_language_codes
        self.credentials_path = credentials_path
        if credentials_path:
            os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = credentials_path
        self._fallback = MockSTTProvider()

    async def transcribe(self, audio_data: bytes, mime_type: str) -> list[TranscriptSegment]:
        try:
            return await asyncio.to_thread(self._transcribe_sync, audio_data, mime_type)
        except Exception as exc:
            await record_provider_fallback(
                provider_name=self.provider_name,
                fallback_provider=self._fallback.provider_name,
                operation="transcribe",
                exc=exc,
            )
            return await self._fallback.transcribe(audio_data, mime_type)

    def _transcribe_sync(
        self,
        audio_data: bytes,
        mime_type: str,
    ) -> list[TranscriptSegment]:
        if speech is None:
            raise RuntimeError("google-cloud-speech is not installed.") from _SPEECH_IMPORT_ERROR

        client = speech.SpeechClient()
        config_kwargs: dict[str, Any] = {
            "language_code": self.language_code,
            "alternative_language_codes": self.alternative_language_codes,
            "enable_automatic_punctuation": True,
            "enable_word_confidence": True,
            "model": "latest_long" if len(audio_data) > 1_000_000 else "latest_short",
        }
        encoding = _encoding_from_mime(mime_type)
        if encoding is not None:
            config_kwargs["encoding"] = encoding

        response = client.recognize(
            config=speech.RecognitionConfig(**config_kwargs),
            audio=speech.RecognitionAudio(content=audio_data),
        )

        segments: list[TranscriptSegment] = []
        for index, result in enumerate(getattr(response, "results", []), start=1):
            alternatives = getattr(result, "alternatives", [])
            if not alternatives:
                continue
            top_alternative = alternatives[0]
            transcript = str(getattr(top_alternative, "transcript", "")).strip()
            if not transcript:
                continue
            start_ms, end_ms = _word_window_ms(getattr(top_alternative, "words", []))
            segments.append(
                TranscriptSegment(
                    segment_id=f"google-seg-{index}",
                    speaker="customer",
                    start_ms=start_ms,
                    end_ms=end_ms,
                    text=transcript,
                    confidence=_safe_float(getattr(top_alternative, "confidence", None)),
                )
            )

        if not segments:
            raise RuntimeError("Google Speech-to-Text returned no transcript segments.")
        return segments


def _encoding_from_mime(mime_type: str) -> Any | None:
    if speech is None:
        return None
    normalized = mime_type.lower()
    if "wav" in normalized:
        return speech.RecognitionConfig.AudioEncoding.LINEAR16
    if "webm" in normalized:
        return speech.RecognitionConfig.AudioEncoding.WEBM_OPUS
    if "ogg" in normalized:
        return speech.RecognitionConfig.AudioEncoding.OGG_OPUS
    if "flac" in normalized:
        return speech.RecognitionConfig.AudioEncoding.FLAC
    return None


def _word_window_ms(words: Any) -> tuple[int, int]:
    if not words:
        return 0, 1
    first_word = words[0]
    last_word = words[-1]
    start_ms = _duration_to_ms(getattr(first_word, "start_time", None))
    end_ms = _duration_to_ms(getattr(last_word, "end_time", None))
    return start_ms, max(start_ms + 1, end_ms)


def _duration_to_ms(duration: Any) -> int:
    if duration is None:
        return 0
    seconds = float(getattr(duration, "seconds", 0))
    nanos = float(getattr(duration, "nanos", 0))
    return max(0, int(seconds * 1000 + nanos / 1_000_000))


def _safe_float(value: Any) -> float | None:
    try:
        if value is None:
            return None
        return round(float(value), 2)
    except (TypeError, ValueError):
        return None
