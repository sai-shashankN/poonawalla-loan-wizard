from __future__ import annotations

"""Standalone GCP provider smoke test.

Expected cost: typically <$0.01 when all three live calls execute once.
"""

import asyncio
import io
import json
import math
import os
from pathlib import Path
import struct
import sys
import wave
from collections.abc import Awaitable, Callable

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

try:
    from dotenv import load_dotenv
except Exception:  # pragma: no cover - optional dependency
    load_dotenv = None

from src.services.providers.base import LLMClassification
from src.services.providers.cv_google import GoogleCVProvider
from src.services.providers.llm_claude import SYSTEM_PROMPT as _LLM_SYSTEM_PROMPT  # noqa: F401
from src.services.providers.llm_gemini import (
    GeminiLLMProvider,
    _extract_json_object as extract_gemini_json,
)
from src.services.providers.stt_google import GoogleSTTProvider


CheckFn = Callable[[], Awaitable[str]]


async def main() -> int:
    if load_dotenv is not None:
        load_dotenv()

    results = {"PASS": 0, "FAIL": 0, "SKIP": 0}
    checks: list[tuple[str, CheckFn]] = [
        ("STT", run_stt),
        ("CV", run_cv),
        ("LLM", run_llm),
    ]

    for label, check in checks:
        print(f"[{label}] running...")
        try:
            summary = await check()
            print(f"[{label}] PASS: {summary}")
            results["PASS"] += 1
        except SkipCheck as exc:
            print(f"[{label}] SKIP: {exc}")
            results["SKIP"] += 1
        except Exception as exc:
            print(f"[{label}] FAIL: {exc}")
            results["FAIL"] += 1

    print(
        "SMOKE COMPLETE: "
        f"{results['PASS']} PASS, {results['FAIL']} FAIL, {results['SKIP']} SKIP"
    )
    return 1 if results["FAIL"] else 0


async def run_stt() -> str:
    project_id, region, credentials_path, gemini_model, language_code, alternatives = _google_env()
    _require_google_creds(project_id, credentials_path)
    provider = GoogleSTTProvider(
        project_id=project_id,
        language_code=language_code,
        alternative_language_codes=alternatives,
        credentials_path=credentials_path,
    )
    try:
        segments = await asyncio.to_thread(
            provider._transcribe_sync, _build_wav_bytes(), "audio/wav"
        )
    except RuntimeError as exc:
        # The synthetic fixture is a 1s 440Hz sine wave with no speech. A real
        # Speech-to-Text reply of "no transcript segments" means the call reached
        # Google, authenticated, and the API ran — which is exactly what this
        # smoke test is verifying. Any other RuntimeError is a genuine failure.
        if "no transcript segments" in str(exc).lower():
            return "API reached, empty result (expected for synthetic sine-wave fixture)"
        raise
    if not segments:
        return "API reached, empty result (expected for synthetic sine-wave fixture)"
    return f"{len(segments)} segment(s), first='{segments[0].text[:48]}'"


async def run_cv() -> str:
    project_id, region, credentials_path, gemini_model, _, _ = _google_env()
    _require_google_creds(project_id, credentials_path)
    provider = GoogleCVProvider(
        project_id=project_id,
        region=region,
        gemini_model=gemini_model,
        credentials_path=credentials_path,
    )
    image_data = _build_jpeg_bytes()
    try:
        vision_confidence = await asyncio.to_thread(
            provider._detect_face_confidence_sync, image_data
        )
    except RuntimeError as exc:
        # Synthetic 8x8 grey square has no face. Vision correctly returning zero
        # faces proves the Vision API is reachable and authenticated, which is
        # the smoke test's goal. Real usage goes through MockCVProvider fallback.
        if "no faces" in str(exc).lower():
            return "Vision API reached, no face in synthetic fixture (expected). Gemini age-estimate path not exercised."
        raise
    payload = await provider._estimate_age_with_gemini(image_data)
    confidence = round(min(vision_confidence, float(payload["confidence"])), 2)
    return f"estimated_age={payload['estimated_age']}, confidence={confidence}"


async def run_llm() -> str:
    project_id, region, credentials_path, gemini_model, _, _ = _google_env()
    _require_google_creds(project_id, credentials_path)
    provider = GeminiLLMProvider(
        project_id=project_id,
        region=region,
        model_name=gemini_model,
        credentials_path=credentials_path,
    )
    application_context = {
        "regex_fields": {
            "employment_type": "salaried",
            "monthly_income_declared": 60000,
            "loan_purpose": "home renovation",
        },
        "field_confidences": {
            "income": 0.96,
            "purpose": 0.95,
            "employment": 0.92,
            "consent": 0.5,
        },
    }
    transcript = (
        "Hello, my name is Priya. I am 28 years old and work as a software engineer "
        "earning 60000 rupees per month. I need a personal loan for home renovation."
    )
    # Call the internal method directly so any real-API error surfaces as FAIL
    # rather than being masked by the public classify()'s mock fallback.
    client = provider._require_client()
    user_message = (
        "Application context:\n"
        f"{json.dumps(application_context, indent=2, sort_keys=True)}\n\n"
        "Transcript:\n"
        f"{transcript}"
    )
    raw_text = await provider._generate_json_response(client, user_message)
    result = LLMClassification.model_validate(json.loads(extract_gemini_json(raw_text)))
    return f"persona={result.persona}, intent='{result.intent_summary[:48]}'"


def _google_env() -> tuple[str, str, str, str, str, list[str]]:
    project_id = (os.getenv("GCP_PROJECT_ID") or "").strip()
    region = (os.getenv("GCP_REGION") or "asia-south1").strip()
    credentials_path = (os.getenv("GOOGLE_APPLICATION_CREDENTIALS") or "").strip()
    gemini_model = (os.getenv("GCP_GEMINI_MODEL") or "gemini-2.5-flash").strip()
    language_code = (os.getenv("GCP_SPEECH_LANGUAGE") or "en-IN").strip()
    alternatives = [
        item.strip()
        for item in (os.getenv("GCP_SPEECH_ALTERNATIVE_LANGUAGES") or "hi-IN").split(",")
        if item.strip()
    ]
    return project_id, region, credentials_path, gemini_model, language_code, alternatives


def _require_google_creds(project_id: str, credentials_path: str) -> None:
    if not project_id:
        raise SkipCheck("project_id_missing")
    if not credentials_path:
        raise SkipCheck("credentials_file_missing")
    if not os.path.exists(credentials_path):
        raise SkipCheck("credentials_file_missing")


def _build_wav_bytes() -> bytes:
    buffer = io.BytesIO()
    sample_rate = 16_000
    duration_seconds = 1.0
    frequency = 440.0
    amplitude = 10_000
    total_frames = int(sample_rate * duration_seconds)

    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        for frame_index in range(total_frames):
            sample = int(
                amplitude * math.sin(2.0 * math.pi * frequency * frame_index / sample_rate)
            )
            wav_file.writeframes(struct.pack("<h", sample))
    return buffer.getvalue()


def _build_jpeg_bytes() -> bytes:
    try:
        from PIL import Image
    except Exception:
        return (
            b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
            b"\xff\xdb\x00C\x00"
            + b"\x08" * 64
            + b"\xff\xc0\x00\x11\x08\x00\x01\x00\x01\x03\x01\x11\x00\x02\x11\x01\x03\x11\x01"
            b"\xff\xc4\x00\x14\x00\x01\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00"
            b"\xff\xda\x00\x0c\x03\x01\x00\x02\x11\x03\x11\x00?\x00\xd2\xcf \xff\xd9"
        )

    image = Image.new("RGB", (8, 8), color=(210, 210, 210))
    output = io.BytesIO()
    image.save(output, format="JPEG")
    return output.getvalue()


class SkipCheck(RuntimeError):
    pass


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
