from __future__ import annotations

import asyncio
from typing import Any

import structlog

from src.services.providers.base import STTProvider, TranscriptSegment
from src.services.providers.runtime import record_provider_fallback
from src.services.providers.stt_mock import MockSTTProvider


logger = structlog.get_logger(__name__)


class DeepgramSTTProvider(STTProvider):
    provider_name = "deepgram"

    def __init__(self, api_key: str, model: str = "nova-2") -> None:
        self.api_key = api_key
        self.model = model
        self._fallback = MockSTTProvider()

    async def transcribe(self, audio_data: bytes, mime_type: str) -> list[TranscriptSegment]:
        try:
            payload = await asyncio.to_thread(self._transcribe_sync, audio_data, mime_type)
            parsed = _parse_deepgram_payload(payload)
            if not parsed:
                raise RuntimeError("Deepgram returned no transcript segments.")
            return parsed
        except Exception as exc:
            await record_provider_fallback(
                provider_name=self.provider_name,
                fallback_provider=self._fallback.provider_name,
                operation="transcribe",
                exc=exc,
            )
            return await self._fallback.transcribe(audio_data, mime_type)

    def _transcribe_sync(self, audio_data: bytes, mime_type: str) -> dict[str, Any]:
        try:
            from deepgram import DeepgramClient, PrerecordedOptions
        except ImportError as exc:
            raise RuntimeError("deepgram-sdk is not installed.") from exc

        client = DeepgramClient(self.api_key)
        source = {"buffer": audio_data, "mimetype": mime_type}
        options = PrerecordedOptions(
            model=self.model,
            smart_format=True,
            punctuate=True,
            diarize=True,
            utterances=True,
        )
        response = client.listen.prerecorded.v("1").transcribe_file(source, options)
        if hasattr(response, "to_dict"):
            return response.to_dict()
        if isinstance(response, dict):
            return response
        raise RuntimeError("Unexpected Deepgram response format.")


def _parse_deepgram_payload(payload: dict[str, Any]) -> list[TranscriptSegment]:
    results = payload.get("results", {})
    utterances = results.get("utterances") or []
    if utterances:
        parsed_segments: list[TranscriptSegment] = []
        for index, utterance in enumerate(utterances, start=1):
            text = str(utterance.get("transcript", "")).strip()
            if not text:
                continue
            parsed_segments.append(
                TranscriptSegment(
                    segment_id=f"deepgram-seg-{index}",
                    speaker=_map_speaker(utterance.get("speaker")),
                    start_ms=max(0, int(float(utterance.get("start", 0)) * 1000)),
                    end_ms=max(1, int(float(utterance.get("end", 0)) * 1000)),
                    text=text,
                    confidence=_safe_float(utterance.get("confidence")),
                )
            )
        return parsed_segments

    alternatives = (
        results.get("channels", [{}])[0].get("alternatives", [{}])
        if results.get("channels")
        else [{}]
    )
    primary_alternative = alternatives[0] if alternatives else {}
    transcript_text = str(primary_alternative.get("transcript", "")).strip()
    if not transcript_text:
        return []
    confidence = _safe_float(primary_alternative.get("confidence"))
    return [
        TranscriptSegment(
            segment_id="deepgram-seg-1",
            speaker="customer",
            start_ms=0,
            end_ms=max(1, int(float(results.get("duration", 1)) * 1000)),
            text=transcript_text,
            confidence=confidence,
        )
    ]


def _map_speaker(raw_speaker: Any) -> str:
    if raw_speaker in (0, "0", "customer"):
        return "customer"
    if raw_speaker in (1, "1", "agent"):
        return "agent"
    return "unknown"


def _safe_float(value: Any) -> float | None:
    try:
        if value is None:
            return None
        return round(float(value), 2)
    except (TypeError, ValueError):
        return None
