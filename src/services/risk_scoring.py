from __future__ import annotations

from typing import Any, Literal, Mapping

from pydantic import BaseModel, Field

from src.config.settings import get_settings
from src.services.ml_scoring import get_ml_scoring_service

RiskBand = Literal["low", "medium", "high", "very_high"]


class RiskScoreResult(BaseModel):
    risk_score: float = Field(ge=0, le=1)
    propensity_score: float = Field(ge=0, le=1)
    risk_band: RiskBand
    policy_risk_band: RiskBand
    ml_available: bool = False
    ml_risk_probability: float | None = Field(default=None, ge=0, le=1)
    ml_propensity_probability: float | None = Field(default=None, ge=0, le=1)
    deterministic_risk_score: float = Field(ge=0, le=1)
    deterministic_propensity_score: float = Field(ge=0, le=1)


def compute_risk_scores(
    application: Mapping[str, Any],
    bureau_profile: Mapping[str, Any],
    fraud_context: Mapping[str, Any] | None = None,
    signals: list[dict[str, Any]] | None = None,
    llm_classification: Mapping[str, Any] | None = None,
) -> RiskScoreResult:
    fraud_context = fraud_context or {}
    signals = signals or []
    llm_classification = llm_classification or {}
    settings = get_settings()
    bureau_score = float(bureau_profile.get("bureau_score") or 650)
    bureau_component = _clamp((850 - bureau_score) / (850 - 580))
    delinquency_component = _clamp(float(bureau_profile.get("delinquency_count") or 0) / 5)
    default_component = 1.0 if int(bureau_profile.get("historical_defaults") or 0) >= 1 else 0.0
    active_loan_component = _clamp(float(bureau_profile.get("active_loan_count") or 0) / 4)
    fraud_penalty = _clamp(float(fraud_context.get("risk_penalty") or 0))

    deterministic_base_risk = _clamp(
        0.55 * bureau_component
        + 0.2 * delinquency_component
        + 0.2 * default_component
        + 0.05 * active_loan_component
    )
    deterministic_risk_score = _clamp(deterministic_base_risk + fraud_penalty)

    income = float(application.get("monthly_income_declared") or 0)
    income_component = _normalize_range(income, 25000, 150000)
    vintage_component = _normalize_range(
        float(bureau_profile.get("bureau_vintage_months") or 6),
        6,
        120,
    )
    employment_stability = {
        "salaried": 0.9,
        "self_employed": 0.72,
        "business_owner": 0.75,
        "freelancer": 0.58,
    }.get(str(application.get("employment_type") or ""), 0.45)

    deterministic_propensity_score = _clamp(
        0.45 * income_component + 0.25 * vintage_component + 0.30 * employment_stability
    )
    deterministic_propensity_score = _clamp(
        deterministic_propensity_score - min(0.2, fraud_penalty / 2)
    )

    policy_risk_band = _band_for_score(deterministic_risk_score)
    risk_score = deterministic_risk_score
    propensity_score = deterministic_propensity_score
    ml_available = False
    ml_risk_probability: float | None = None
    ml_propensity_probability: float | None = None

    if settings.ML_ENABLED:
        service = get_ml_scoring_service(settings.ML_MODELS_DIR)
        ml_features = service.extract_features(
            dict(application),
            dict(bureau_profile),
            list(signals),
            dict(llm_classification),
        )
        risk_prediction = service.score_risk(ml_features)
        propensity_prediction = service.score_propensity(ml_features)
        ml_available = bool(risk_prediction["available"] and propensity_prediction["available"])

        if ml_available:
            ml_risk_probability = float(risk_prediction["p_default"])
            ml_propensity_probability = float(propensity_prediction["p_accept"])
            blended_risk = (
                float(settings.ML_RISK_WEIGHT) * ml_risk_probability
                + (1 - float(settings.ML_RISK_WEIGHT)) * deterministic_base_risk
            )
            risk_score = _clamp(blended_risk + fraud_penalty)
            propensity_score = _clamp(ml_propensity_probability)

    risk_band = _band_for_score(risk_score)

    return RiskScoreResult(
        risk_score=round(risk_score, 3),
        propensity_score=round(propensity_score, 3),
        risk_band=risk_band,
        policy_risk_band=policy_risk_band,
        ml_available=ml_available,
        ml_risk_probability=round(ml_risk_probability, 4) if ml_risk_probability is not None else None,
        ml_propensity_probability=(
            round(ml_propensity_probability, 4) if ml_propensity_probability is not None else None
        ),
        deterministic_risk_score=round(deterministic_risk_score, 3),
        deterministic_propensity_score=round(deterministic_propensity_score, 3),
    )


def _normalize_range(value: float, minimum: float, maximum: float) -> float:
    if maximum <= minimum:
        return 0.0
    return _clamp((value - minimum) / (maximum - minimum))


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, value))


def _band_for_score(score: float) -> RiskBand:
    if score < 0.3:
        return "low"
    if score < 0.5:
        return "medium"
    if score < 0.7:
        return "high"
    return "very_high"
