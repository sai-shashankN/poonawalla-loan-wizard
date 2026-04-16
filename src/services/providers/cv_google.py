"""Google CV provider.

Google Cloud Vision confirms face presence, but it does not expose age estimation natively.
This provider therefore uses Vision API for face detection and Gemini Vision (via the
unified google-genai SDK with Vertex AI mode) for the approximate age estimate. Any
failure degrades to the mock CV provider.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
from typing import Any

from src.services.providers.base import CVProvider, CVResult
from src.services.providers.cv_mock import MockCVProvider
from src.services.providers.runtime import record_provider_fallback

try:
    from google.cloud import vision
except Exception as exc:  # pragma: no cover - import guard for optional SDK
    vision = None
    _VISION_IMPORT_ERROR = exc
else:
    _VISION_IMPORT_ERROR = None

try:
    from google import genai
    from google.genai import types as genai_types
except Exception as exc:  # pragma: no cover - import guard for optional SDK
    genai = None
    genai_types = None
    _GENAI_IMPORT_ERROR = exc
else:
    _GENAI_IMPORT_ERROR = None


GEMINI_AGE_PROMPT = """
Estimate the approximate age of the primary person in this image. Respond with ONLY a compact JSON object: {"estimated_age": <integer>, "confidence": <float between 0 and 1>}. No explanation, no markdown, no code fences.
""".strip()


class GoogleCVProvider(CVProvider):
    provider_name = "google"

    def __init__(
        self,
        project_id: str,
        region: str,
        gemini_model: str,
        credentials_path: str | None = None,
    ) -> None:
        self.project_id = project_id
        self.region = region
        self.gemini_model = gemini_model
        self.credentials_path = credentials_path
        if credentials_path:
            os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = credentials_path
        self._fallback = MockCVProvider()
        self._genai_client: Any = None
        self._genai_init_error: Exception | None = None
        if genai is not None:
            try:
                self._genai_client = genai.Client(
                    vertexai=True,
                    project=project_id,
                    location=region,
                )
            except Exception as exc:  # pragma: no cover - depends on environment
                self._genai_init_error = exc

    async def estimate_age(self, image_data: bytes) -> CVResult:
        try:
            vision_confidence = await asyncio.to_thread(
                self._detect_face_confidence_sync,
                image_data,
            )
            gemini_payload = await self._estimate_age_with_gemini(image_data)
            gemini_confidence = float(gemini_payload["confidence"])
            return CVResult(
                estimated_age=int(gemini_payload["estimated_age"]),
                confidence=round(min(vision_confidence, gemini_confidence), 2),
                frame_ref=None,
            )
        except Exception as exc:
            await record_provider_fallback(
                provider_name=self.provider_name,
                fallback_provider=self._fallback.provider_name,
                operation="estimate_age",
                exc=exc,
            )
            return await self._fallback.estimate_age(image_data)

    def _detect_face_confidence_sync(self, image_data: bytes) -> float:
        if vision is None:
            raise RuntimeError("google-cloud-vision is not installed.") from _VISION_IMPORT_ERROR

        client = vision.ImageAnnotatorClient()
        response = client.face_detection(image=vision.Image(content=image_data))
        if getattr(response, "error", None) and getattr(response.error, "message", ""):
            raise RuntimeError(response.error.message)

        faces = list(getattr(response, "face_annotations", []))
        if not faces:
            raise RuntimeError("Vision face_detection returned no faces.")

        return round(float(getattr(faces[0], "detection_confidence", 0.0) or 0.0), 2)

    async def _estimate_age_with_gemini(self, image_data: bytes) -> dict[str, Any]:
        if genai is None or genai_types is None:
            raise RuntimeError("google-genai is not installed.") from _GENAI_IMPORT_ERROR
        if self._genai_init_error is not None:
            raise RuntimeError("google-genai Client init failed.") from self._genai_init_error
        if self._genai_client is None:
            raise RuntimeError("google-genai client is unavailable.")

        image_part = genai_types.Part.from_bytes(
            data=image_data,
            mime_type="image/jpeg",
        )
        config = genai_types.GenerateContentConfig(
            temperature=0.1,
            response_mime_type="application/json",
        )
        response = await self._genai_client.aio.models.generate_content(
            model=self.gemini_model,
            contents=[image_part, GEMINI_AGE_PROMPT],
            config=config,
        )
        payload = json.loads(_extract_json_object(_response_text(response)))
        return {
            "estimated_age": int(payload["estimated_age"]),
            "confidence": max(0.0, min(1.0, float(payload["confidence"]))),
        }


def _response_text(response: Any) -> str:
    text = getattr(response, "text", None)
    if text:
        return text.strip()

    chunks: list[str] = []
    for candidate in getattr(response, "candidates", []) or []:
        content = getattr(candidate, "content", None)
        for part in getattr(content, "parts", []) or []:
            part_text = getattr(part, "text", None)
            if part_text:
                chunks.append(part_text)
    return "\n".join(chunks).strip()


def _extract_json_object(raw_text: str) -> str:
    cleaned = raw_text.strip()
    fenced_match = re.search(
        r"```(?:json)?\s*(\{.*\})\s*```",
        cleaned,
        flags=re.DOTALL,
    )
    if fenced_match:
        return fenced_match.group(1)
    brace_match = re.search(r"(\{.*\})", cleaned, flags=re.DOTALL)
    if brace_match:
        return brace_match.group(1)
    return cleaned
