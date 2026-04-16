from src.services.bureau import generate_synthetic_bureau_profile, load_bureau_profile


def test_generate_synthetic_bureau_profile_is_stable_for_same_input() -> None:
    first = generate_synthetic_bureau_profile(
        application_id="app-123",
        customer_ref="CUST-STABLE-001",
    )
    second = generate_synthetic_bureau_profile(
        application_id="app-123",
        customer_ref="CUST-STABLE-001",
    )

    assert first.bureau_score == second.bureau_score
    assert first.synthetic_profile_tier == second.synthetic_profile_tier
    assert first.bureau_payload_json["seed_hash_prefix"] == second.bureau_payload_json["seed_hash_prefix"]


def test_load_bureau_profile_uses_fixture_data_when_available() -> None:
    profile = load_bureau_profile(
        application_id="app-fixture",
        customer_ref="CUST-PRIME-001",
        mode="fixture",
    )

    assert profile.bureau_score == 782
    assert profile.bureau_payload_json["source"] == "fixture"
    assert profile.bureau_payload_json["customer_ref"] == "CUST-PRIME-001"


def test_load_bureau_profile_uses_provided_data_when_requested() -> None:
    profile = load_bureau_profile(
        application_id="app-provided",
        customer_ref="CUST-PROVIDED-001",
        mode="provided",
        provided_data={
            "bureau_score": 735,
            "delinquency_count": 1,
            "active_loan_count": 2,
            "historical_defaults": 0,
            "bureau_vintage_months": 48,
        },
    )

    assert profile.bureau_score == 735
    assert profile.synthetic_profile_tier == "prime"
    assert profile.bureau_payload_json["source"] == "provided"
    assert profile.bureau_payload_json["raw_profile"]["bureau_score"] == 735


def test_load_bureau_profile_falls_back_to_synthetic_when_fixture_missing() -> None:
    profile = load_bureau_profile(
        application_id="app-fallback",
        customer_ref="CUST-MISSING-001",
        mode="fixture",
    )

    assert profile.bureau_payload_json["source"] == "synthetic"
    assert profile.bureau_payload_json["requested_mode"] == "fixture"
