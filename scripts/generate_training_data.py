from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = PROJECT_ROOT / "data" / "ml_training.csv"
EMPLOYMENT_TYPES = [
    "salaried",
    "self_employed",
    "business_owner",
    "freelancer",
    "homemaker",
    "retired",
    "student",
    "unemployed",
    "other",
]
LOAN_PURPOSES = [
    "home_renovation",
    "education",
    "medical",
    "business",
    "vehicle",
    "debt_consolidation",
    "other",
]
PROFILE_TIERS = [
    "thin_file",
    "new_to_credit",
    "near_prime",
    "prime",
    "stressed",
]


def generate_training_dataset(n_samples: int = 8000, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    tiers = rng.choice(
        PROFILE_TIERS,
        size=n_samples,
        p=np.array([0.12, 0.16, 0.27, 0.31, 0.14]),
    )

    bureau_score = np.empty(n_samples)
    delinquency_count = np.empty(n_samples, dtype=int)
    active_loan_count = np.empty(n_samples, dtype=int)
    historical_defaults = np.empty(n_samples, dtype=int)
    bureau_vintage_months = np.empty(n_samples, dtype=int)

    tier_params = {
        "prime": {"score_mean": 790, "score_std": 35, "vintage": (36, 220), "delinq": 0.2, "loans": 2.4, "defaults": 0.01},
        "near_prime": {"score_mean": 720, "score_std": 28, "vintage": (18, 120), "delinq": 0.6, "loans": 1.9, "defaults": 0.03},
        "new_to_credit": {"score_mean": 675, "score_std": 26, "vintage": (1, 30), "delinq": 0.3, "loans": 1.0, "defaults": 0.02},
        "thin_file": {"score_mean": 640, "score_std": 24, "vintage": (0, 20), "delinq": 0.5, "loans": 0.9, "defaults": 0.04},
        "stressed": {"score_mean": 590, "score_std": 42, "vintage": (6, 96), "delinq": 2.2, "loans": 2.8, "defaults": 0.18},
    }

    for idx, tier in enumerate(tiers):
        params = tier_params[tier]
        bureau_score[idx] = np.clip(rng.normal(params["score_mean"], params["score_std"]), 300, 900)
        delinquency_count[idx] = int(np.clip(rng.poisson(params["delinq"]), 0, 10))
        active_loan_count[idx] = int(np.clip(rng.poisson(params["loans"]), 0, 8))
        historical_defaults[idx] = int(np.clip(rng.binomial(5, params["defaults"]), 0, 5))
        bureau_vintage_months[idx] = int(rng.integers(params["vintage"][0], params["vintage"][1] + 1))

    employment_type = rng.choice(
        EMPLOYMENT_TYPES,
        size=n_samples,
        p=np.array([0.46, 0.14, 0.08, 0.1, 0.05, 0.05, 0.05, 0.04, 0.03]),
    )
    loan_purpose = rng.choice(
        LOAN_PURPOSES,
        size=n_samples,
        p=np.array([0.2, 0.12, 0.1, 0.14, 0.16, 0.12, 0.16]),
    )

    income_bases = {
        "salaried": 11.0,
        "self_employed": 10.9,
        "business_owner": 11.15,
        "freelancer": 10.7,
        "homemaker": 9.9,
        "retired": 10.3,
        "student": 9.7,
        "unemployed": 9.5,
        "other": 10.2,
    }
    monthly_income_declared = np.array(
        [
            np.clip(rng.lognormal(mean=income_bases[employment], sigma=0.48), 15000, 300000)
            for employment in employment_type
        ]
    )
    declared_age = np.clip(rng.normal(37, 11, size=n_samples).round(), 18, 75).astype(int)
    requested_tenure_months = rng.choice(
        [6, 12, 18, 24, 36, 48, 60, 72, 84],
        size=n_samples,
        p=np.array([0.08, 0.15, 0.12, 0.2, 0.18, 0.11, 0.08, 0.05, 0.03]),
    )

    income_multiplier = rng.uniform(2.0, 18.0, size=n_samples)
    requested_amount = np.clip(
        monthly_income_declared * income_multiplier + rng.normal(0, 70000, size=n_samples),
        50000,
        5000000,
    )
    geo_accuracy_meters = np.clip(rng.lognormal(mean=4.1, sigma=1.05, size=n_samples), 1, 50000)
    age_delta = np.clip(rng.poisson(1.8, size=n_samples) + rng.binomial(6, 0.08, size=n_samples), 0, 20)
    stt_confidence_mean = np.clip(rng.normal(0.87, 0.08, size=n_samples), 0.5, 1.0)
    llm_red_flag_count = np.clip(rng.poisson(0.5, size=n_samples), 0, 5)
    fraud_signal_count = np.clip(rng.poisson(0.6, size=n_samples) + (geo_accuracy_meters > 5000).astype(int), 0, 6)

    risk_logit = (
        -1.85
        + 2.8 * np.clip((700 - bureau_score) / 260, 0, 1.8)
        + 0.42 * delinquency_count
        + 0.8 * historical_defaults
        + 0.34 * np.clip((requested_tenure_months - 24) / 60, 0, 1)
        + 0.4 * fraud_signal_count
        + 0.22 * llm_red_flag_count
        + 0.18 * np.clip((60000 - monthly_income_declared) / 60000, 0, 1.4)
        + 0.14 * np.clip(age_delta / 10, 0, 2)
    )
    p_default = _sigmoid(risk_logit)
    defaulted = rng.binomial(1, p_default)
    default_noise = rng.random(n_samples) < rng.uniform(0.05, 0.10, size=n_samples)
    defaulted = np.where(default_noise, 1 - defaulted, defaulted).astype(int)

    implied_apr = (
        11.5
        + 8.5 * p_default
        + 2.2 * np.clip(requested_amount / (monthly_income_declared * 12) - 1.0, 0, 2.5)
        + 0.5 * np.clip((requested_tenure_months - 36) / 48, 0, 1)
    )
    income_stability = np.select(
        [
            employment_type == "salaried",
            employment_type == "business_owner",
            employment_type == "self_employed",
            employment_type == "freelancer",
        ],
        [0.95, 0.82, 0.78, 0.62],
        default=0.45,
    )
    amount_fit = np.clip(1.15 - np.abs(requested_amount / (monthly_income_declared * 10) - 1.0), 0, 1.1)
    accept_logit = (
        -0.2
        + 1.15 * np.clip((bureau_score - 610) / 220, 0, 1.2)
        + 0.9 * income_stability
        + 0.7 * amount_fit
        - 0.12 * np.clip(implied_apr - 14, 0, 14)
        - 0.15 * fraud_signal_count
        - 0.08 * llm_red_flag_count
    )
    p_accept = _sigmoid(accept_logit)
    accepted_offer = rng.binomial(1, p_accept)
    accept_noise = rng.random(n_samples) < rng.uniform(0.10, 0.15, size=n_samples)
    accepted_offer = np.where(accept_noise, 1 - accepted_offer, accepted_offer).astype(int)

    return pd.DataFrame(
        {
            "bureau_score": bureau_score.round().astype(int),
            "delinquency_count": delinquency_count.astype(int),
            "active_loan_count": active_loan_count.astype(int),
            "historical_defaults": historical_defaults.astype(int),
            "bureau_vintage_months": bureau_vintage_months.astype(int),
            "synthetic_profile_tier": tiers,
            "monthly_income_declared": monthly_income_declared.round(2),
            "declared_age": declared_age.astype(int),
            "employment_type": employment_type,
            "loan_purpose": loan_purpose,
            "requested_amount": requested_amount.round(2),
            "requested_tenure_months": requested_tenure_months.astype(int),
            "geo_accuracy_meters": geo_accuracy_meters.round(2),
            "age_delta": age_delta.astype(int),
            "stt_confidence_mean": stt_confidence_mean.round(4),
            "llm_red_flag_count": llm_red_flag_count.astype(int),
            "fraud_signal_count": fraud_signal_count.astype(int),
            "defaulted": defaulted,
            "accepted_offer": accepted_offer,
        }
    )


def _sigmoid(value: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-value))


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic training data for ML scoring.")
    parser.add_argument("--samples", type=int, default=8000)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    dataset = generate_training_dataset(n_samples=args.samples, seed=args.seed)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    dataset.to_csv(OUTPUT_PATH, index=False)
    print(f"Saved {len(dataset)} rows to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
