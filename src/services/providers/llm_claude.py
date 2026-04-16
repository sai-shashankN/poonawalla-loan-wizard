from __future__ import annotations

import asyncio
import json
import re
from typing import Any

import structlog

from src.services.providers.base import LLMClassification, LLMProvider
from src.services.providers.llm_mock import MockLLMProvider
from src.services.providers.runtime import record_provider_fallback


logger = structlog.get_logger(__name__)

SYSTEM_PROMPT = """You normalize a transcript from a loan-onboarding video call.
Return JSON only. Do not wrap the JSON in markdown.
The JSON must exactly match this schema:
{
  "persona": "one of: stable_salaried, cashflow_sensitive, credit_rebuilder, thin_file_emerging, self_employed_growth, unclear",
  "intent_summary": "string",
  "confidence_indicators": {
    "income_confidence": 0.0-1.0,
    "purpose_confidence": 0.0-1.0,
    "employment_confidence": 0.0-1.0,
    "consent_confidence": 0.0-1.0
  },
  "normalized_fields": {
    "employment_type": "string or null",
    "loan_purpose": "string or null",
    "requested_amount": "number or null",
    "requested_tenure_months": "number or null"
  },
  "red_flags": ["list of strings if any"]
}
Only use values grounded in the transcript or provided context.
"""


class ClaudeLLMProvider(LLMProvider):
    provider_name = "claude"
    prompt_version = "phase3-claude-v1"

    def __init__(self, api_key: str, model_name: str) -> None:
        self.api_key = api_key
        self.model_name = model_name
        self._fallback = MockLLMProvider()

    async def classify(
        self,
        transcript_text: str,
        application_context: dict[str, Any],
    ) -> LLMClassification:
        try:
            raw_text = await asyncio.to_thread(
                self._classify_sync,
                transcript_text,
                application_context,
            )
            candidate = _extract_json_object(raw_text)
            payload = json.loads(candidate)
            return LLMClassification.model_validate(payload)
        except Exception as exc:
            await record_provider_fallback(
                provider_name=self.provider_name,
                fallback_provider=self._fallback.provider_name,
                operation="classify",
                exc=exc,
            )
            return await self._fallback.classify(transcript_text, application_context)

    def _classify_sync(self, transcript_text: str, application_context: dict[str, Any]) -> str:
        try:
            from anthropic import Anthropic
        except ImportError as exc:
            raise RuntimeError("anthropic SDK is not installed.") from exc

        client = Anthropic(api_key=self.api_key)
        response = client.messages.create(
            model=self.model_name,
            max_tokens=1024,
            temperature=0,
            system=SYSTEM_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        "Application context:\n"
                        f"{json.dumps(application_context, indent=2, sort_keys=True)}\n\n"
                        "Transcript:\n"
                        f"{transcript_text}"
                    ),
                }
            ],
        )
        blocks = getattr(response, "content", [])
        return "\n".join(
            block.text for block in blocks if getattr(block, "type", None) == "text"
        ).strip()


def _extract_json_object(raw_text: str) -> str:
    fenced_match = re.search(r"```json\s*(\{.*\})\s*```", raw_text, flags=re.DOTALL)
    if fenced_match:
        return fenced_match.group(1)
    brace_match = re.search(r"(\{.*\})", raw_text, flags=re.DOTALL)
    if brace_match:
        return brace_match.group(1)
    return raw_text
