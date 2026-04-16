from __future__ import annotations

from typing import Any, Literal, Mapping

from pydantic import BaseModel, Field

from src.services.risk_scoring import RiskScoreResult


DecisionStatus = Literal[
    "eligible",
    "conditionally_eligible",
    "ineligible",
    "manual_review",
]


class PolicyHit(BaseModel):
    rule_code: str
    severity: Literal["info", "warning", "hard_stop"]
    message: str


class RejectionReason(BaseModel):
    code: str
    message: str


class InterestRateRange(BaseModel):
    min_apr: float | None = None
    max_apr: float | None = None


class OfferConstraints(BaseModel):
    eligible_min_amount: float | None = None
    eligible_max_amount: float | None = None
    tenure_options: list[int] = Field(default_factory=list)
    interest_rate_range: InterestRateRange = Field(default_factory=InterestRateRange)
    pricing_notes: list[str] = Field(default_factory=list)


class RuleEngineResult(BaseModel):
    decision_status: DecisionStatus
    policy_hits: list[PolicyHit]
    rejection_reasons: list[RejectionReason]
    offer_constraints: OfferConstraints


def evaluate_rules(
    payload: Mapping[str, Any],
    risk_scores: RiskScoreResult,
) -> RuleEngineResult:
    application = payload["application"]
    bureau_profile = payload["bureau_profile"]
    cv_signal = payload.get("cv_signal", {})
    llm_classification = payload.get("llm_classification", {})
    frontend_signals = payload.get("frontend_signals", {})
    fraud_signals = payload.get("fraud_signals", [])
    policy_config = payload["policy_config"]

    policy_hits: list[PolicyHit] = []
    rejection_reasons: list[RejectionReason] = []
    manual_review = False
    conditional = False
    hard_stop = False

    manual_rules = policy_config.get("manual_review_rules", {})
    policy_risk_band = getattr(risk_scores, "policy_risk_band", risk_scores.risk_band)
    age_mismatch_years = int(manual_rules.get("age_mismatch_years", 6))
    min_cv_confidence = float(manual_rules.get("min_cv_confidence", 0.65))
    low_stt_confidence = float(manual_rules.get("low_stt_field_confidence", 0.70))
    max_geo_accuracy = float(manual_rules.get("geo_accuracy_meters_max", 5000))
    llm_red_flag_allowlist = set(manual_rules.get("manual_review_red_flags", []))

    best_age = _best_age_signal(application, cv_signal)
    if application.get("consent_status") != "granted":
        _add_hard_stop(
            policy_hits,
            rejection_reasons,
            "CONSENT_REQUIRED",
            "consent_missing",
            "Explicit verbal consent is required before assessment.",
        )
        hard_stop = True

    if best_age is not None and best_age < int(policy_config["min_age"]):
        _add_hard_stop(
            policy_hits,
            rejection_reasons,
            "AGE_MIN_BOUND",
            "age_below_policy",
            f"Best available age signal is below the minimum age of {policy_config['min_age']}.",
        )
        hard_stop = True

    if best_age is not None and best_age > int(policy_config["max_age"]):
        _add_hard_stop(
            policy_hits,
            rejection_reasons,
            "AGE_MAX_BOUND",
            "age_above_policy",
            f"Best available age signal exceeds the maximum age of {policy_config['max_age']}.",
        )
        hard_stop = True

    income = application.get("monthly_income_declared")
    if income is None or float(income) < float(policy_config["income_floor"]):
        _add_hard_stop(
            policy_hits,
            rejection_reasons,
            "INCOME_FLOOR",
            "income_below_floor",
            f"Declared monthly income is below the floor of INR {policy_config['income_floor']}.",
        )
        hard_stop = True

    loan_purpose = application.get("loan_purpose")
    eligible_purposes = set(policy_config.get("eligible_purposes", []))
    if not loan_purpose or loan_purpose not in eligible_purposes:
        _add_hard_stop(
            policy_hits,
            rejection_reasons,
            "PURPOSE_ALLOWED",
            "purpose_not_supported",
            "Normalized loan purpose is not in the eligible purpose list.",
        )
        hard_stop = True

    if int(bureau_profile.get("historical_defaults") or 0) >= 1:
        _add_hard_stop(
            policy_hits,
            rejection_reasons,
            "DEFAULT_EXCLUSION",
            "historical_default_present",
            "Historical bureau defaults are present.",
        )
        hard_stop = True

    bureau_score = bureau_profile.get("bureau_score")
    if bureau_score is not None and int(bureau_score) < 580:
        _add_hard_stop(
            policy_hits,
            rejection_reasons,
            "BUREAU_SCORE_MIN",
            "bureau_score_below_minimum",
            "Bureau score is below the minimum threshold of 580.",
        )
        hard_stop = True

    if not hard_stop and int(bureau_profile.get("delinquency_count") or 0) > 3:
        manual_review = True
        policy_hits.append(
            PolicyHit(
                rule_code="DELINQUENCY_LIMIT",
                severity="warning",
                message="Delinquency count exceeds the automatic decisioning threshold.",
            )
        )

    declared_age = application.get("declared_age")
    cv_age = cv_signal.get("estimated_age")
    cv_confidence = cv_signal.get("confidence")
    if (
        not hard_stop
        and declared_age is not None
        and cv_age is not None
        and cv_confidence is not None
        and float(cv_confidence) >= min_cv_confidence
        and abs(float(declared_age) - float(cv_age)) > age_mismatch_years
    ):
        manual_review = True
        policy_hits.append(
            PolicyHit(
                rule_code="AGE_MISMATCH_REVIEW",
                severity="warning",
                message="Declared age differs materially from the CV estimate.",
            )
        )

    age_needed_for_validation = application.get("declared_age") is None and cv_age is not None
    if (
        not hard_stop
        and age_needed_for_validation
        and (cv_confidence is None or float(cv_confidence) < min_cv_confidence)
    ):
        manual_review = True
        policy_hits.append(
            PolicyHit(
                rule_code="LOW_CV_CONFIDENCE",
                severity="warning",
                message="CV confidence is too low for age-based validation.",
            )
        )

    confidence_indicators = llm_classification.get("confidence_indicators", {})
    low_confidence_fields = [
        field_name
        for field_name, confidence in confidence_indicators.items()
        if confidence is not None and float(confidence) < low_stt_confidence
    ]
    if not hard_stop and low_confidence_fields:
        manual_review = True
        policy_hits.append(
            PolicyHit(
                rule_code="LOW_STT_CONFIDENCE",
                severity="warning",
                message=(
                    "Field confidence is below threshold for: "
                    + ", ".join(sorted(low_confidence_fields))
                    + "."
                ),
            )
        )

    red_flags = set(llm_classification.get("red_flags", []))
    if not hard_stop and red_flags.intersection(llm_red_flag_allowlist):
        manual_review = True
        policy_hits.append(
            PolicyHit(
                rule_code="LLM_RED_FLAG_ALLOWED",
                severity="warning",
                message=(
                    "Configured LLM red flags were detected: "
                    + ", ".join(sorted(red_flags.intersection(llm_red_flag_allowlist)))
                    + "."
                ),
            )
        )

    multi_signal_correlation = next(
        (
            signal
            for signal in fraud_signals
            if signal.get("signal_type") == "fraud_flag"
            and (signal.get("value") or {}).get("category") == "multi_signal_correlation"
        ),
        None,
    )
    if not hard_stop and multi_signal_correlation is not None:
        manual_review = True
        policy_hits.append(
            PolicyHit(
                rule_code="MULTI_SIGNAL_CORRELATION",
                severity="warning",
                message="Multiple fraud indicators were detected and require manual review.",
            )
        )

    device_risk_signal = next(
        (signal for signal in fraud_signals if signal.get("signal_type") == "device_risk"),
        None,
    )
    if not hard_stop and device_risk_signal is not None:
        manual_review = True
        policy_hits.append(
            PolicyHit(
                rule_code="DEVICE_RISK_REVIEW",
                severity="warning",
                message="Device or network behavior suggests proxying or automation risk.",
            )
        )

    geo_permission_status = frontend_signals.get("geo_permission_status")
    geo_accuracy = frontend_signals.get("geo_accuracy_meters")
    if not hard_stop and (
        geo_permission_status in {"denied", "unavailable"}
        or geo_accuracy is None
        or float(geo_accuracy) > max_geo_accuracy
    ):
        manual_review = True
        policy_hits.append(
            PolicyHit(
                rule_code="GEO_SIGNAL_GAP",
                severity="warning",
                message="Geo permission or accuracy is insufficient for a clean audit signal.",
            )
        )

    offer_constraints = _compute_offer_constraints(application, bureau_profile, policy_config, risk_scores)
    if bureau_profile.get("synthetic_profile_tier") in {"new_to_credit", "thin_file"} and not hard_stop:
        conditional = True
        policy_hits.append(
            PolicyHit(
                rule_code="NEW_TO_CREDIT_LIMIT",
                severity="info",
                message="New-to-credit or thin-file constraints were applied to amount and tenure.",
            )
        )

    if not hard_stop and policy_risk_band == "very_high":
        manual_review = True
        policy_hits.append(
            PolicyHit(
                rule_code="VERY_HIGH_RISK_REVIEW",
                severity="warning",
                message="Composite risk score is too high for an automated offer.",
            )
        )

    if hard_stop:
        decision_status: DecisionStatus = "ineligible"
    elif manual_review:
        decision_status = "manual_review"
    elif conditional:
        decision_status = "conditionally_eligible"
    else:
        decision_status = "eligible"

    return RuleEngineResult(
        decision_status=decision_status,
        policy_hits=policy_hits,
        rejection_reasons=rejection_reasons,
        offer_constraints=offer_constraints,
    )


def _best_age_signal(application: Mapping[str, Any], cv_signal: Mapping[str, Any]) -> float | None:
    if application.get("declared_age") is not None:
        return float(application["declared_age"])
    if application.get("estimated_age") is not None:
        return float(application["estimated_age"])
    if cv_signal.get("estimated_age") is not None:
        return float(cv_signal["estimated_age"])
    return None


def _compute_offer_constraints(
    application: Mapping[str, Any],
    bureau_profile: Mapping[str, Any],
    policy_config: Mapping[str, Any],
    risk_scores: RiskScoreResult,
) -> OfferConstraints:
    amount_cap_rules = policy_config.get("amount_cap_rules", {})
    employment_key = str(application.get("employment_type") or "other")
    income = float(application.get("monthly_income_declared") or 0)
    absolute_cap = float(amount_cap_rules.get("absolute_cap", 0))
    employment_multipliers = amount_cap_rules.get("income_multiplier_by_employment", {})
    employment_multiplier = float(
        employment_multipliers.get(employment_key, employment_multipliers.get("other", 8))
    )
    income_cap = income * employment_multiplier
    bureau_cap = _bureau_cap(
        int(bureau_profile.get("bureau_score") or 580),
        amount_cap_rules.get("bureau_cap_by_score", []),
    )
    eligible_max_amount = min(value for value in (absolute_cap, income_cap, bureau_cap) if value > 0)
    pricing_notes = [
        (
            f"Eligible max amount resolved to INR {int(eligible_max_amount)} "
            f"from absolute, income, and bureau-based caps."
        )
    ]

    requested_amount = application.get("requested_amount")
    if requested_amount is not None and 50000 <= float(requested_amount) <= eligible_max_amount:
        eligible_min_amount = float(requested_amount)
        pricing_notes.append("Requested amount is within the eligible range.")
    else:
        eligible_min_amount = 50000.0 if eligible_max_amount >= 50000 else None
        if requested_amount is not None and float(requested_amount) > eligible_max_amount:
            pricing_notes.append("Requested amount exceeded policy caps and was reduced.")

    tenure_rules = policy_config.get("tenure_rules", {})
    policy_risk_band = getattr(risk_scores, "policy_risk_band", risk_scores.risk_band)
    tenure_options = list(
        tenure_rules.get("restricted_by_risk_band", {}).get(
            policy_risk_band,
            tenure_rules.get("default_options", []),
        )
    )
    rate_rules = policy_config.get("rate_rules", {})
    rate_band = rate_rules.get("band_adjustments", {}).get(policy_risk_band, {})
    interest_rate_range = InterestRateRange(
        min_apr=rate_band.get("min_apr"),
        max_apr=rate_band.get("max_apr"),
    )

    profile_tier = bureau_profile.get("synthetic_profile_tier")
    if profile_tier == "new_to_credit":
        eligible_max_amount = min(eligible_max_amount, 200000.0)
        tenure_options = [tenure for tenure in tenure_options if tenure <= 24]
        pricing_notes.append("New-to-credit tier reduced the maximum amount and tenure.")
    elif profile_tier == "thin_file":
        eligible_max_amount = min(eligible_max_amount, 125000.0)
        tenure_options = [tenure for tenure in tenure_options if tenure <= 18]
        pricing_notes.append("Thin-file tier reduced the maximum amount and tenure.")

    if policy_risk_band == "very_high":
        tenure_options = []
        interest_rate_range = InterestRateRange(min_apr=None, max_apr=None)
        pricing_notes.append("Very high risk requires manual review before pricing.")

    if eligible_min_amount is not None and eligible_min_amount > eligible_max_amount:
        eligible_min_amount = 50000.0 if eligible_max_amount >= 50000 else None

    return OfferConstraints(
        eligible_min_amount=round(eligible_min_amount, 2) if eligible_min_amount is not None else None,
        eligible_max_amount=round(eligible_max_amount, 2) if eligible_max_amount is not None else None,
        tenure_options=sorted(set(tenure_options)),
        interest_rate_range=interest_rate_range,
        pricing_notes=pricing_notes,
    )


def _bureau_cap(score: int, configured_caps: list[Mapping[str, Any]]) -> float:
    for item in sorted(configured_caps, key=lambda entry: entry.get("min_score", 0), reverse=True):
        if score >= int(item.get("min_score", 0)):
            return float(item.get("max_amount", 0))
    return 150000.0


def _add_hard_stop(
    policy_hits: list[PolicyHit],
    rejection_reasons: list[RejectionReason],
    rule_code: str,
    rejection_code: str,
    message: str,
) -> None:
    policy_hits.append(PolicyHit(rule_code=rule_code, severity="hard_stop", message=message))
    rejection_reasons.append(RejectionReason(code=rejection_code, message=message))
