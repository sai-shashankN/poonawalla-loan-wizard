from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Mapping, Sequence


NUMBER_WORDS = {
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}

PURPOSE_KEYWORDS = {
    "home_improvement": ["home improvement", "furniture", "renovation", "repair"],
    "medical": ["medical", "hospital", "treatment", "surgery"],
    "education": ["education", "course", "college", "tuition"],
    "wedding": ["wedding", "marriage"],
    "consumer_durable": ["consumer durable", "appliance", "electronics"],
    "business_support": ["business", "working capital", "inventory"],
    "travel": ["travel", "trip", "vacation"],
    "debt_consolidation": ["debt", "consolidation", "credit card", "loan closure"],
}

REQUIRED_FIELDS = ("consent", "employment", "income", "purpose")


@dataclass(slots=True)
class ExtractionBundle:
    extracted: dict[str, Any]
    field_confidences: dict[str, float | None]
    evidence_refs: dict[str, str]
    completed_required_fields: list[str]
    transcript_text: str


def normalize_text_number(text: str) -> int | None:
    cleaned = text.lower().replace("-", " ")
    total = 0
    matched = False
    for word in cleaned.split():
        if word in NUMBER_WORDS:
            total += NUMBER_WORDS[word]
            matched = True
    return total if matched else None


def parse_number(text: str) -> float | None:
    match = re.search(r"(\d[\d,]*(?:\.\d+)?)", text)
    if match:
        return float(match.group(1).replace(",", ""))
    return None


def parse_rupee_amount(text: str) -> float | None:
    number = parse_number(text)
    if number is None:
        word_number = normalize_text_number(text)
        if word_number is None:
            return None
        number = float(word_number)

    lowered = text.lower()
    if "crore" in lowered:
        return number * 10000000
    if "lakh" in lowered or "lac" in lowered:
        return number * 100000
    return number


def parse_age_value(text: str) -> int | None:
    explicit_numeric = re.search(r"\b(\d{1,2})\s+years?\s+old\b", text, re.IGNORECASE)
    if explicit_numeric:
        return int(explicit_numeric.group(1))

    explicit_age = re.search(r"\bage\s+is\s+(\d{1,2})\b", text, re.IGNORECASE)
    if explicit_age:
        return int(explicit_age.group(1))

    explicit_words = re.search(
        r"\b([a-z-]+(?:\s+[a-z-]+)?)\s+years?\s+old\b",
        text,
        re.IGNORECASE,
    )
    if explicit_words:
        value = normalize_text_number(explicit_words.group(1))
        if value is not None:
            return int(value)
    return None


def parse_tenure_months(text: str) -> int | None:
    numeric_match = re.search(r"\b(\d{1,3})\s+months?\b", text, re.IGNORECASE)
    if numeric_match:
        return int(numeric_match.group(1))

    word_match = re.search(r"\b([a-z-]+(?:\s+[a-z-]+)?)\s+months?\b", text, re.IGNORECASE)
    if word_match:
        value = normalize_text_number(word_match.group(1))
        if value is not None:
            return int(value)
    return None


def normalize_employment(text: str) -> str | None:
    lowered = text.lower()
    if "salaried" in lowered:
        return "salaried"
    if "self-employed" in lowered or "self employed" in lowered:
        return "self_employed"
    if "business" in lowered:
        return "business_owner"
    if "freelancer" in lowered:
        return "freelancer"
    return None


def extract_employer_name(text: str) -> str | None:
    patterns = [
        r"(?:i work at|my employer is|i work for)\s+([a-z0-9&.,' -]+)",
        r"(?:my business is|my company is)\s+([a-z0-9&.,' -]+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(1).strip(" .")
    return None


def normalize_purpose(text: str) -> str | None:
    lowered = text.lower()
    for purpose, keywords in PURPOSE_KEYWORDS.items():
        if any(keyword in lowered for keyword in keywords):
            return purpose
    if "loan for" in lowered:
        return lowered.split("loan for", maxsplit=1)[1].strip().replace(" ", "_")
    return None


def derive_persona(employment_type: str | None, income: float | None) -> str:
    if employment_type == "salaried" and income and income >= 50000:
        return "stable_salaried"
    if employment_type in {"self_employed", "business_owner"}:
        return "self_employed_growth"
    if income and income < 40000:
        return "cashflow_sensitive"
    return "unclear"


def calculate_emi(principal: float, tenure_months: int, annual_rate: float) -> float:
    monthly_rate = annual_rate / 12 / 100
    if monthly_rate == 0:
        return round(principal / tenure_months, 2)
    factor = (1 + monthly_rate) ** tenure_months
    emi = principal * monthly_rate * factor / (factor - 1)
    return round(emi, 2)


def extract_application_fields(transcript_rows: Sequence[Mapping[str, Any]]) -> ExtractionBundle:
    extracted: dict[str, Any] = {
        "employment_type": None,
        "employer_name": None,
        "monthly_income_declared": None,
        "loan_purpose": None,
        "requested_amount": None,
        "requested_tenure_months": None,
        "declared_age": None,
        "consent_status": "pending",
        "consent_text": None,
        "consent_timestamp": None,
    }
    confidences: dict[str, float | None] = {}
    evidence_refs: dict[str, str] = {}
    transcript_text = "\n".join(str(segment["text"]).strip() for segment in transcript_rows).strip()

    for segment in transcript_rows:
        text = str(segment["text"])
        lowered = text.lower()
        confidence = segment.get("confidence")
        segment_id = str(segment["segment_id"])

        if extracted["consent_text"] is None and "i consent" in lowered:
            extracted["consent_status"] = "granted"
            extracted["consent_text"] = text
            confidences["consent"] = confidence or 0.99
            evidence_refs["consent"] = segment_id

        if extracted["employment_type"] is None:
            employment_type = normalize_employment(text)
            if employment_type:
                extracted["employment_type"] = employment_type
                confidences["employment"] = confidence or 0.93
                evidence_refs["employment"] = segment_id

        if extracted["employer_name"] is None:
            employer_name = extract_employer_name(text)
            if employer_name:
                extracted["employer_name"] = employer_name

        if extracted["monthly_income_declared"] is None and any(
            keyword in lowered for keyword in ("income", "salary", "take-home", "take home")
        ):
            amount = parse_rupee_amount(text)
            if amount is not None:
                extracted["monthly_income_declared"] = amount
                confidences["income"] = confidence or 0.95
                evidence_refs["income"] = segment_id

        if extracted["loan_purpose"] is None and "loan" in lowered:
            purpose = normalize_purpose(text)
            if purpose:
                extracted["loan_purpose"] = purpose
                confidences["purpose"] = confidence or 0.88
                evidence_refs["purpose"] = segment_id

        if extracted["requested_amount"] is None and any(
            keyword in lowered for keyword in ("around", "looking for", "amount", "lakh", "lac")
        ):
            amount = parse_rupee_amount(text)
            if amount is not None and amount >= 50000:
                extracted["requested_amount"] = amount

        if extracted["requested_tenure_months"] is None and re.search(
            r"\bmonths?\b",
            lowered,
        ):
            tenure = parse_tenure_months(text)
            if tenure:
                extracted["requested_tenure_months"] = int(tenure)

        if extracted["declared_age"] is None and ("years old" in lowered or "age" in lowered):
            age = parse_age_value(text) or normalize_text_number(text)
            if age:
                extracted["declared_age"] = int(age)
                confidences["declared_age"] = confidence or 0.9
                evidence_refs["declared_age"] = segment_id

    completed_required_fields = [
        field for field in REQUIRED_FIELDS if confidences.get(field) is not None
    ]
    return ExtractionBundle(
        extracted=extracted,
        field_confidences=confidences,
        evidence_refs=evidence_refs,
        completed_required_fields=completed_required_fields,
        transcript_text=transcript_text,
    )


def build_intent_summary(fields: Mapping[str, Any]) -> str:
    purpose = fields.get("loan_purpose") or "personal"
    employment = fields.get("employment_type") or "undetermined"
    requested_amount = fields.get("requested_amount")
    if requested_amount:
        return (
            f"Customer seeks a {purpose} loan, appears {employment}, "
            f"and referenced about INR {int(float(requested_amount))}."
        )
    return f"Customer seeks a {purpose} loan and appears {employment}."


def detect_purpose_keywords(text: str) -> list[str]:
    lowered = text.lower()
    return [
        purpose
        for purpose, keywords in PURPOSE_KEYWORDS.items()
        if any(keyword in lowered for keyword in keywords)
    ]
