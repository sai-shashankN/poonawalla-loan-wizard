# Rule Engine Specification

## Purpose
The rule engine is the deterministic decision authority for eligibility and offer constraints. It consumes normalized application data plus auxiliary signals, but it never delegates final approval logic to the LLM.

## Decision Statuses
- `eligible`: Applicant satisfies all hard rules and can receive standard offer ranges.
- `conditionally_eligible`: Applicant passes hard eligibility but receives reduced amount, restricted tenure, or pricing adjustments.
- `ineligible`: Applicant fails at least one hard exclusion rule and no offer should be shown.
- `manual_review`: Applicant is not auto-rejected, but confidence gaps or inconsistencies require a human check.

## Input Schema

```json
{
  "application": {
    "application_id": "string",
    "declared_age": "integer | null",
    "estimated_age": "number | null",
    "estimated_age_confidence": "number | null",
    "employment_type": "string | null",
    "monthly_income_declared": "number | null",
    "loan_purpose": "string | null",
    "requested_amount": "number | null",
    "requested_tenure_months": "integer | null",
    "consent_status": "pending | granted | declined | revoked",
    "autofill_confidence": "number | null"
  },
  "bureau_profile": {
    "bureau_score": "integer | null",
    "delinquency_count": "integer",
    "active_loan_count": "integer",
    "historical_defaults": "integer",
    "bureau_vintage_months": "integer | null",
    "synthetic_profile_tier": "thin_file | new_to_credit | near_prime | prime | stressed"
  },
  "cv_signal": {
    "estimated_age": "number | null",
    "confidence": "number | null"
  },
  "llm_classification": {
    "persona": "string",
    "confidence_indicators": {
      "income_confidence": "number | null",
      "purpose_confidence": "number | null"
    },
    "red_flags": [
      "income_uncertain",
      "purpose_inconsistent"
    ]
  },
  "frontend_signals": {
    "geo_permission_status": "prompted | granted | denied | unavailable",
    "geo_accuracy_meters": "number | null"
  },
  "policy_config": {
    "policy_version": "string",
    "min_age": "integer",
    "max_age": "integer",
    "income_floor": "number",
    "eligible_purposes": [],
    "exclusion_rules": {},
    "amount_cap_rules": {},
    "tenure_rules": {},
    "rate_rules": {},
    "manual_review_rules": {}
  }
}
```

## Rule Evaluation Order
1. Validate mandatory prerequisites.
2. Apply hard ineligibility rules.
3. Apply manual-review rules.
4. Calculate constrained amount, tenure, and pricing.
5. Emit the strongest applicable decision in this priority order:
   `ineligible` > `manual_review` > `conditionally_eligible` > `eligible`.

## Deterministic Rules

| Rule code | Logic | Outcome |
|---|---|---|
| `CONSENT_REQUIRED` | If `consent_status != granted` | `ineligible`; rejection reason `consent_missing` |
| `AGE_MIN_BOUND` | If best available age signal is below `policy.min_age` | `ineligible`; rejection reason `age_below_policy` |
| `AGE_MAX_BOUND` | If best available age signal is above `policy.max_age` | `ineligible`; rejection reason `age_above_policy` |
| `INCOME_FLOOR` | If `monthly_income_declared < policy.income_floor` | `ineligible`; rejection reason `income_below_floor` |
| `PURPOSE_ALLOWED` | If normalized purpose is not in `eligible_purposes` | `ineligible`; rejection reason `purpose_not_supported` |
| `DEFAULT_EXCLUSION` | If `historical_defaults >= 1` | `ineligible`; rejection reason `historical_default_present` |
| `BUREAU_SCORE_MIN` | If `bureau_score` is present and `< 580` | `ineligible`; rejection reason `bureau_score_below_minimum` |
| `DELINQUENCY_LIMIT` | If `delinquency_count > 3` | `manual_review`; policy hit `high_delinquency_count` |
| `AGE_MISMATCH_REVIEW` | If declared age and CV estimated age differ by more than 6 years and CV confidence is at least `0.65` | `manual_review`; policy hit `age_mismatch_review` |
| `LOW_CV_CONFIDENCE` | If CV confidence is below `0.65` when age was needed for validation | `manual_review`; policy hit `cv_confidence_low` |
| `LOW_STT_CONFIDENCE` | If any required field confidence is below `0.70` | `manual_review`; policy hit `field_confidence_low` |
| `LLM_RED_FLAG_ALLOWED` | If configured LLM red flags exist, such as `income_uncertain` or `purpose_inconsistent` | `manual_review`; policy hit `llm_red_flag` |
| `GEO_SIGNAL_GAP` | If geo permission is denied/unavailable or accuracy is worse than 5000 meters | `manual_review`; policy hit `geo_signal_gap` |
| `NEW_TO_CREDIT_LIMIT` | If bureau tier is `new_to_credit` or `thin_file`, cap amount and tenure more tightly | `conditionally_eligible` when no blocking rule exists |

## Offer Constraint Logic

### Amount cap
1. Start with `policy.amount_cap_rules.absolute_cap`.
2. Multiply declared monthly income by the employment multiplier:
   - salaried: `16x`
   - self-employed/business owner: `12x`
   - freelancer: `10x`
   - other: `8x`
3. Apply bureau-score ceiling:
   - `780+`: `600000`
   - `720-779`: `450000`
   - `650-719`: `300000`
   - `580-649`: `150000`
4. Final `eligible_max_amount` is the minimum of those caps.
5. Final `eligible_min_amount` is the requested amount if it is within range and at least `50000`; otherwise `50000` when the max permits it.

### Tenure
- `low` risk: `[12, 18, 24, 36]`
- `medium` risk: `[12, 18, 24]`
- `high` risk: `[12, 18]`
- `very_high`: no auto-offer

### Rate range
- `low` risk: `12.99% - 16.49%`
- `medium` risk: `16.50% - 20.99%`
- `high` risk: `21.00% - 24.99%`
- `very_high`: no standard pricing output

## Output Schema

```json
{
  "decision_status": "eligible | conditionally_eligible | ineligible | manual_review",
  "policy_hits": [
    {
      "rule_code": "string",
      "severity": "info | warning | hard_stop",
      "message": "string"
    }
  ],
  "rejection_reasons": [
    {
      "code": "string",
      "message": "string"
    }
  ],
  "offer_constraints": {
    "eligible_min_amount": "number | null",
    "eligible_max_amount": "number | null",
    "tenure_options": [],
    "interest_rate_range": {
      "min_apr": "number | null",
      "max_apr": "number | null"
    },
    "pricing_notes": []
  }
}
```

## Worked Example

### Input
```json
{
  "application": {
    "declared_age": 29,
    "estimated_age": 31,
    "estimated_age_confidence": 0.82,
    "employment_type": "salaried",
    "monthly_income_declared": 62000,
    "loan_purpose": "home_improvement",
    "requested_amount": 250000,
    "requested_tenure_months": 24,
    "consent_status": "granted",
    "autofill_confidence": 0.91
  },
  "bureau_profile": {
    "bureau_score": 742,
    "delinquency_count": 1,
    "active_loan_count": 2,
    "historical_defaults": 0,
    "bureau_vintage_months": 48,
    "synthetic_profile_tier": "prime"
  },
  "cv_signal": {
    "estimated_age": 31,
    "confidence": 0.82
  },
  "llm_classification": {
    "persona": "stable_salaried",
    "red_flags": []
  },
  "frontend_signals": {
    "geo_permission_status": "granted",
    "geo_accuracy_meters": 35
  }
}
```

### Output
```json
{
  "decision_status": "eligible",
  "policy_hits": [
    {
      "rule_code": "AMOUNT_CAP_COMPUTED",
      "severity": "info",
      "message": "Eligible max amount resolved to INR 450000 based on income and bureau tier."
    }
  ],
  "rejection_reasons": [],
  "offer_constraints": {
    "eligible_min_amount": 250000,
    "eligible_max_amount": 450000,
    "tenure_options": [12, 18, 24, 36],
    "interest_rate_range": {
      "min_apr": 16.5,
      "max_apr": 20.99
    },
    "pricing_notes": [
      "Requested amount is within eligible range.",
      "Prime bureau tier qualifies for standard salaried pricing."
    ]
  }
}
```

## Guardrails
- LLM outputs may add review flags, but they cannot make an applicant eligible if a hard rule fails.
- CV age is supplementary. It can trigger review or support a hard boundary check, but it is not identity proof.
- Missing evidence must degrade to `manual_review` or `ineligible`; it must never silently pass.
