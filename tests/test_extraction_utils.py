from src.services.extraction_utils import extract_application_fields, parse_rupee_amount


def test_parse_rupee_amount_supports_lakh_suffix() -> None:
    assert parse_rupee_amount("I need 3.5 lakh for a renovation loan.") == 350000.0


def test_parse_rupee_amount_supports_plain_numeric_values() -> None:
    assert parse_rupee_amount("My monthly income is 75,000 rupees.") == 75000.0


def test_extract_application_fields_captures_required_signals() -> None:
    transcript_rows = [
        {
            "segment_id": "seg-1",
            "text": "Hello, I am 31 years old.",
            "confidence": 0.98,
        },
        {
            "segment_id": "seg-2",
            "text": "I am salaried and I work for Infosys.",
            "confidence": 0.96,
        },
        {
            "segment_id": "seg-3",
            "text": "My monthly income is 75,000 rupees.",
            "confidence": 0.94,
        },
        {
            "segment_id": "seg-4",
            "text": "I need this loan for medical treatment.",
            "confidence": 0.91,
        },
        {
            "segment_id": "seg-5",
            "text": "I consent to this onboarding and recording.",
            "confidence": 0.99,
        },
        {
            "segment_id": "seg-6",
            "text": "I am looking for 2 lakh over 24 months.",
            "confidence": 0.89,
        },
    ]

    bundle = extract_application_fields(transcript_rows)

    assert bundle.extracted["declared_age"] == 31
    assert bundle.extracted["employment_type"] == "salaried"
    assert bundle.extracted["employer_name"] == "Infosys"
    assert bundle.extracted["monthly_income_declared"] == 75000.0
    assert bundle.extracted["loan_purpose"] == "medical"
    assert bundle.extracted["requested_amount"] == 200000.0
    assert bundle.extracted["requested_tenure_months"] == 24
    assert bundle.extracted["consent_status"] == "granted"
    assert bundle.extracted["consent_text"] == "I consent to this onboarding and recording."
    assert bundle.completed_required_fields == ["consent", "employment", "income", "purpose"]
    assert bundle.evidence_refs["consent"] == "seg-5"
    assert "medical treatment" in bundle.transcript_text
