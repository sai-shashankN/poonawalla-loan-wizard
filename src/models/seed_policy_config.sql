INSERT INTO policy_config (
    policy_version,
    effective_from,
    effective_to,
    min_age,
    max_age,
    income_floor,
    eligible_purposes_json,
    exclusion_rules_json,
    amount_cap_rules_json,
    tenure_rules_json,
    rate_rules_json,
    manual_review_rules_json
) VALUES (
    'PL_IN_PF_2026_V1',
    '2026-04-01T00:00:00Z',
    NULL,
    21,
    58,
    25000,
    '[
        "debt_consolidation",
        "medical",
        "education",
        "home_improvement",
        "wedding",
        "consumer_durable",
        "business_support",
        "travel"
    ]',
    '{
        "unsupported_purposes": ["gambling", "speculative_investment", "crypto_trading", "illegal_activity"],
        "hard_reject": {
            "historical_defaults_min": 1,
            "bureau_score_max_if_defaulted": 900,
            "minimum_bureau_score_without_default": 580
        },
        "max_delinquency_count": 3,
        "consent_required": true
    }',
    '{
        "absolute_cap": 600000,
        "income_multiplier_by_employment": {
            "salaried": 16,
            "self_employed": 12,
            "business_owner": 12,
            "freelancer": 10,
            "other": 8
        },
        "bureau_cap_by_score": [
            {"min_score": 780, "max_amount": 600000},
            {"min_score": 720, "max_amount": 450000},
            {"min_score": 650, "max_amount": 300000},
            {"min_score": 580, "max_amount": 150000}
        ]
    }',
    '{
        "default_options": [12, 18, 24, 36],
        "restricted_by_risk_band": {
            "low": [12, 18, 24, 36],
            "medium": [12, 18, 24],
            "high": [12, 18],
            "very_high": []
        }
    }',
    '{
        "base_range": {"min_apr": 12.99, "max_apr": 24.99},
        "band_adjustments": {
            "low": {"min_apr": 12.99, "max_apr": 16.49},
            "medium": {"min_apr": 16.50, "max_apr": 20.99},
            "high": {"min_apr": 21.00, "max_apr": 24.99}
        }
    }',
    '{
        "age_mismatch_years": 6,
        "min_cv_confidence": 0.65,
        "low_stt_field_confidence": 0.70,
        "geo_accuracy_meters_max": 5000,
        "manual_review_red_flags": [
            "income_uncertain",
            "purpose_inconsistent",
            "script_non_cooperation",
            "multi_speaker_detected"
        ]
    }'
);
