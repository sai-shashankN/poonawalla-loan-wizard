from __future__ import annotations

import json
import os
import re
from typing import Any

from src.services.providers.base import LLMClassification, LLMProvider
from src.services.providers.llm_claude import SYSTEM_PROMPT
from src.services.providers.llm_mock import MockLLMProvider
from src.services.providers.runtime import record_provider_fallback

try:
    from google import genai
    from google.genai import types as genai_types
except Exception as exc:  # pragma: no cover - import guard for optional SDK
    genai = None
    genai_types = None
    _GENAI_IMPORT_ERROR = exc
else:
    _GENAI_IMPORT_ERROR = None


class GeminiLLMProvider(LLMProvider):
    provider_name = "gemini"
    prompt_version = "phase6-gemini-v2-genai"

    def __init__(
        self,
        project_id: str,
        region: str,
        model_name: str = "gemini-2.5-flash",
        credentials_path: str | None = None,
    ) -> None:
        self.project_id = project_id
        self.region = region
        self.model_name = model_name
        self.credentials_path = credentials_path
        if credentials_path:
            os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = credentials_path
        self._fallback = MockLLMProvider()
        self._client: Any = None
        self._client_init_error: Exception | None = None
        if genai is not None:
            try:
                self._client = genai.Client(
                    vertexai=True,
                    project=project_id,
                    location=region,
                )
            except Exception as exc:  # pragma: no cover - depends on environment
                self._client_init_error = exc

    async def classify(
        self,
        transcript_text: str,
        application_context: dict[str, Any],
    ) -> LLMClassification:
        try:
            client = self._require_client()
            user_message = (
                "Application context:\n"
                f"{json.dumps(application_context, indent=2, sort_keys=True)}\n\n"
                "Transcript:\n"
                f"{transcript_text}"
            )
            raw_text = await self._generate_json_response(client, user_message)
            payload = json.loads(_extract_json_object(raw_text))
            return LLMClassification.model_validate(payload)
        except Exception as exc:
            await record_provider_fallback(
                provider_name=self.provider_name,
                fallback_provider=self._fallback.provider_name,
                operation="classify",
                exc=exc,
            )
            return await self._fallback.classify(transcript_text, application_context)

    def _require_client(self) -> Any:
        if genai is None or genai_types is None:
            raise RuntimeError("google-genai is not installed.") from _GENAI_IMPORT_ERROR
        if self._client_init_error is not None:
            raise RuntimeError("google-genai Client init failed.") from self._client_init_error
        if self._client is None:
            raise RuntimeError("google-genai client is unavailable.")
        return self._client

    # Backwards-compat shim for the smoke test, which used to call _build_model().
    def _build_model(self) -> Any:
        return self._require_client()

    async def _generate_json_response(self, client: Any, user_message: str) -> str:
        try:
            config = genai_types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                temperature=0.2,
                response_mime_type="application/json",
            )
            response = await client.aio.models.generate_content(
                model=self.model_name,
                contents=user_message,
                config=config,
            )
        except Exception as exc:
            if "response_mime_type" not in str(exc):
                raise
            config = genai_types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                temperature=0.2,
            )
            response = await client.aio.models.generate_content(
                model=self.model_name,
                contents=user_message,
                config=config,
            )
        return _response_text(response)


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
    fenced_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", raw_text, flags=re.DOTALL)
    if fenced_match:
        return fenced_match.group(1)
    brace_match = re.search(r"(\{.*\})", raw_text, flags=re.DOTALL)
    if brace_match:
        return brace_match.group(1)
    return raw_text
