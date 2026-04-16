from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path
from typing import Literal

from pydantic import BaseModel


SyntheticProfileTier = Literal[
    "thin_file",
    "new_to_credit",
    "near_prime",
    "prime",
    "stressed",
]


class BureauProfile(BaseModel):
    bureau_score: int
    delinquency_count: int
    active_loan_count: int
    historical_defaults: int
    bureau_vintage_months: int
    synthetic_profile_tier: SyntheticProfileTier
    bureau_payload_json: dict[str, object]


FIXTURE_PATH = Path(__file__).resolve().parents[2] / "data" / "bureau_fixtures.json"
REQUIRED_PROFILE_FIELDS = (
    "bureau_score",
    "delinquency_count",
    "active_loan_count",
    "historical_defaults",
    "bureau_vintage_months",
)


def generate_synthetic_bureau_profile(
    application_id: str,
    customer_ref: str | None = None,
) -> BureauProfile:
    seed_material = customer_ref or application_id
    seed_value = int(hashlib.sha256(seed_material.encode("utf-8")).hexdigest()[:16], 16)
    rng = random.Random(seed_value)

    band = rng.choices(
        population=["stressed", "thin_file", "new_to_credit", "near_prime", "prime"],
        weights=[8, 12, 15, 30, 35],
        k=1,
    )[0]
    bureau_score = _score_for_band(rng, band)
    tier = _tier_from_score(bureau_score)
    delinquency_count = _delinquency_for_tier(rng, tier)
    active_loan_count = _active_loans_for_tier(rng, tier)
    historical_defaults = 1 if rng.random() < _default_probability(tier) else 0
    bureau_vintage_months = _vintage_for_tier(rng, tier)

    return BureauProfile(
        bureau_score=bureau_score,
        delinquency_count=delinquency_count,
        active_loan_count=active_loan_count,
        historical_defaults=historical_defaults,
        bureau_vintage_months=bureau_vintage_months,
        synthetic_profile_tier=tier,
        bureau_payload_json={
            "source": "synthetic",
            "mode": "synthetic",
            "seed_reference": "customer_ref" if customer_ref else "application_id",
            "seed_hash_prefix": hashlib.sha256(seed_material.encode("utf-8")).hexdigest()[:12],
        },
    )


def load_bureau_profile(
    application_id: str,
    customer_ref: str | None = None,
    mode: str = "synthetic",
    provided_data: dict | None = None,
) -> BureauProfile:
    normalized_mode = (mode or "synthetic").strip().lower()

    if normalized_mode == "provided" and provided_data is not None:
        return _build_profile_from_dict(
            provided_data,
            source="provided",
            application_id=application_id,
            customer_ref=customer_ref,
        )

    if normalized_mode == "fixture" and customer_ref:
        fixture_profile = _load_fixture_profile(customer_ref)
        if fixture_profile is not None:
            return _build_profile_from_dict(
                fixture_profile,
                source="fixture",
                application_id=application_id,
                customer_ref=customer_ref,
            )

    synthetic_profile = generate_synthetic_bureau_profile(
        application_id=application_id,
        customer_ref=customer_ref,
    )
    payload = dict(synthetic_profile.bureau_payload_json)
    payload["source"] = "synthetic"
    payload["requested_mode"] = normalized_mode
    if customer_ref:
        payload["customer_ref"] = customer_ref
    synthetic_profile.bureau_payload_json = payload
    return synthetic_profile


def _score_for_band(rng: random.Random, band: str) -> int:
    ranges = {
        "stressed": (580, 619),
        "thin_file": (620, 659),
        "new_to_credit": (660, 699),
        "near_prime": (700, 759),
        "prime": (760, 850),
    }
    low, high = ranges[band]
    return rng.randint(low, high)


def _tier_from_score(score: int) -> SyntheticProfileTier:
    if score >= 760:
        return "prime"
    if score >= 700:
        return "near_prime"
    if score >= 660:
        return "new_to_credit"
    if score >= 620:
        return "thin_file"
    return "stressed"


def _delinquency_for_tier(rng: random.Random, tier: SyntheticProfileTier) -> int:
    options = {
        "prime": [0, 0, 0, 1],
        "near_prime": [0, 1, 1, 2],
        "new_to_credit": [0, 0, 1, 1, 2],
        "thin_file": [1, 1, 2, 2, 3],
        "stressed": [2, 3, 3, 4, 5],
    }
    return rng.choice(options[tier])


def _active_loans_for_tier(rng: random.Random, tier: SyntheticProfileTier) -> int:
    options = {
        "prime": [1, 2, 2, 3, 4],
        "near_prime": [1, 1, 2, 3],
        "new_to_credit": [0, 1, 1, 2],
        "thin_file": [0, 1, 1, 2],
        "stressed": [1, 2, 3, 4],
    }
    return rng.choice(options[tier])


def _default_probability(tier: SyntheticProfileTier) -> float:
    probabilities = {
        "prime": 0.005,
        "near_prime": 0.01,
        "new_to_credit": 0.02,
        "thin_file": 0.04,
        "stressed": 0.12,
    }
    return probabilities[tier]


def _vintage_for_tier(rng: random.Random, tier: SyntheticProfileTier) -> int:
    ranges = {
        "prime": (36, 120),
        "near_prime": (24, 84),
        "new_to_credit": (6, 24),
        "thin_file": (6, 18),
        "stressed": (12, 72),
    }
    low, high = ranges[tier]
    return rng.randint(low, high)


def _load_fixture_profile(customer_ref: str) -> dict[str, object] | None:
    if not FIXTURE_PATH.exists():
        return None
    fixtures = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    candidate = fixtures.get(customer_ref)
    return candidate if isinstance(candidate, dict) else None


def _build_profile_from_dict(
    raw: dict[str, object],
    *,
    source: str,
    application_id: str,
    customer_ref: str | None,
) -> BureauProfile:
    missing_fields = [field for field in REQUIRED_PROFILE_FIELDS if raw.get(field) is None]
    if missing_fields:
        raise ValueError(f"Missing bureau profile fields: {', '.join(missing_fields)}")

    bureau_score = int(raw["bureau_score"])
    delinquency_count = int(raw["delinquency_count"])
    active_loan_count = int(raw["active_loan_count"])
    historical_defaults = int(raw["historical_defaults"])
    bureau_vintage_months = int(raw["bureau_vintage_months"])

    return BureauProfile(
        bureau_score=bureau_score,
        delinquency_count=delinquency_count,
        active_loan_count=active_loan_count,
        historical_defaults=historical_defaults,
        bureau_vintage_months=bureau_vintage_months,
        synthetic_profile_tier=_tier_from_inputs(bureau_score, bureau_vintage_months),
        bureau_payload_json={
            "source": source,
            "mode": source,
            "application_id": application_id,
            "customer_ref": customer_ref,
            "raw_profile": {
                "bureau_score": bureau_score,
                "delinquency_count": delinquency_count,
                "active_loan_count": active_loan_count,
                "historical_defaults": historical_defaults,
                "bureau_vintage_months": bureau_vintage_months,
            },
        },
    )


def _tier_from_inputs(score: int, vintage_months: int) -> SyntheticProfileTier:
    if vintage_months < 6:
        return "thin_file"
    if 725 <= score <= 900:
        return "prime"
    if 650 <= score <= 724:
        return "new_to_credit"
    if 550 <= score <= 649:
        return "near_prime"
    return "stressed"
