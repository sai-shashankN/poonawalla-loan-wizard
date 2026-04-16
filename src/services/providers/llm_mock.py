from __future__ import annotations

from typing import Any

from src.services.extraction_utils import (
    build_intent_summary,
    derive_persona,
    detect_purpose_keywords,
)
from src.services.providers.base import (
    ConfidenceIndicators,
    LLMClassification,
    LLMProvider,
    NormalizedFields,
)


class MockLLMProvider(LLMProvider):
    provider_name = "mock"
    model_name = "mock-llm-classifier"
    prompt_version = "phase3-mock-v1"

    async def classify(
        self,
        transcript_text: str,
        application_context: dict[str, Any],
    ) -> LLMClassification:
        regex_fields = application_context.get("regex_fields", {})
        field_confidences = application_context.get("field_confidences", {})
        persona = derive_persona(
            regex_fields.get("employment_type"),
            regex_fields.get("monthly_income_declared"),
        )

        red_flags: list[str] = []
        lowered = transcript_text.lower()
        if any(marker in lowered for marker in ("not sure", "maybe", "roughly")):
            red_flags.append("income_uncertain")

        purpose_hits = detect_purpose_keywords(transcript_text)
        if not regex_fields.get("loan_purpose") or len(set(purpose_hits)) > 1:
            red_flags.append("purpose_inconsistent")

        if field_confidences.get("income") is not None and field_confidences["income"] < 0.7:
            if "income_uncertain" not in red_flags:
                red_flags.append("income_uncertain")

        if persona == "unclear" and regex_fields.get("employment_type") is None:
            persona = "thin_file_emerging" if regex_fields.get("monthly_income_declared") else "unclear"

        return LLMClassification(
            persona=persona,
            intent_summary=build_intent_summary(regex_fields),
            confidence_indicators=ConfidenceIndicators(
                income_confidence=field_confidences.get("income"),
                purpose_confidence=field_confidences.get("purpose"),
                employment_confidence=field_confidences.get("employment"),
                consent_confidence=field_confidences.get("consent"),
            ),
            normalized_fields=NormalizedFields(
                employment_type=regex_fields.get("employment_type"),
                loan_purpose=regex_fields.get("loan_purpose"),
                requested_amount=regex_fields.get("requested_amount"),
                requested_tenure_months=regex_fields.get("requested_tenure_months"),
            ),
            red_flags=red_flags,
        )
