from __future__ import annotations

import asyncio
import logging
import math
import tempfile
from pathlib import Path

from src.services.providers.base import STTProvider, TranscriptSegment


logger = logging.getLogger(__name__)


class WhisperSTTProvider(STTProvider):
    provider_name = "whisper"
    _model_cache: dict[str, object] = {}

    def __init__(self, model_size: str = "tiny") -> None:
        self.model_size = model_size

    def _get_model(self) -> object:
        if self.model_size in self._model_cache:
            return self._model_cache[self.model_size]
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise RuntimeError("faster-whisper is not installed.") from exc

        model = WhisperModel(self.model_size, device="cpu", compute_type="int8")
        self._model_cache[self.model_size] = model
        return model

    async def transcribe(self, audio_data: bytes, mime_type: str) -> list[TranscriptSegment]:
        try:
            model = await asyncio.to_thread(self._get_model)
            suffix = _suffix_from_mime(mime_type)
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as handle:
                handle.write(audio_data)
                temp_path = Path(handle.name)

            try:
                segments, _ = await asyncio.to_thread(
                    model.transcribe,
                    str(temp_path),
                    vad_filter=True,
                )
                transcript_segments: list[TranscriptSegment] = []
                for index, segment in enumerate(segments, start=1):
                    confidence = _resolve_confidence(
                        getattr(segment, "no_speech_prob", None),
                        getattr(segment, "avg_logprob", None),
                    )
                    transcript_segments.append(
                        TranscriptSegment(
                            segment_id=f"whisper-seg-{index}",
                            speaker="customer",
                            start_ms=max(0, int(float(segment.start) * 1000)),
                            end_ms=max(1, int(float(segment.end) * 1000)),
                            text=segment.text.strip(),
                            confidence=confidence,
                            source_audio_uri=str(temp_path),
                        )
                    )
                return transcript_segments
            finally:
                temp_path.unlink(missing_ok=True)
        except Exception:
            logger.exception("whisper_transcription_failed")
            return []


def _suffix_from_mime(mime_type: str) -> str:
    normalized = mime_type.lower()
    if "wav" in normalized:
        return ".wav"
    if "mpeg" in normalized or "mp3" in normalized:
        return ".mp3"
    if "ogg" in normalized:
        return ".ogg"
    if "webm" in normalized:
        return ".webm"
    return ".bin"


def _resolve_confidence(
    no_speech_prob: float | None,
    avg_log_prob: float | None,
) -> float | None:
    if no_speech_prob is not None:
        return round(max(0.0, min(1.0, 1 - float(no_speech_prob))), 2)
    if avg_log_prob is not None:
        return round(max(0.0, min(1.0, math.exp(min(0.0, float(avg_log_prob))))), 2)
    return None
