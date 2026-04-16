from __future__ import annotations

from typing import Any, Literal, Mapping

from pydantic import BaseModel, Field

from src.services.extraction_utils import calculate_emi
from src.services.rule_engine import OfferConstraints


DecisionStatus = Literal[
    "eligible",
    "conditionally_eligible",
    "ineligible",
    "manual_review",
]


class LoanOffer(BaseModel):
    offer_rank: int
    eligible_min_amount: float
    eligible_max_amount: float
    tenure_options: list[int]
    interest_rate_range: dict[str, float]
    emi_options: list[dict[str, float | int]]
    offer_rationale: list[str] = Field(default_factory=list)


def generate_offers(
    decision_status: DecisionStatus,
    offer_constraints: OfferConstraints,
    application_preferences: Mapping[str, Any],
) -> list[LoanOffer]:
    if decision_status in {"ineligible", "manual_review"}:
        return []
    if (
        offer_constraints.eligible_min_amount is None
        or offer_constraints.eligible_max_amount is None
        or not offer_constraints.tenure_options
        or offer_constraints.interest_rate_range.min_apr is None
        or offer_constraints.interest_rate_range.max_apr is None
    ):
        return []

    requested_amount = application_preferences.get("requested_amount")
    requested_tenure = application_preferences.get("requested_tenure_months")
    min_amount = float(offer_constraints.eligible_min_amount)
    max_amount = float(offer_constraints.eligible_max_amount)
    tenure_options = sorted(set(offer_constraints.tenure_options))
    min_apr = float(offer_constraints.interest_rate_range.min_apr)
    max_apr = float(offer_constraints.interest_rate_range.max_apr)

    preferred_amount = _clamp_amount(requested_amount, min_amount, max_amount)
    preferred_tenure = _preferred_tenure(requested_tenure, tenure_options)

    offers: list[LoanOffer] = [
        LoanOffer(
            offer_rank=1,
            eligible_min_amount=min_amount,
            eligible_max_amount=preferred_amount,
            tenure_options=[tenure for tenure in tenure_options if tenure <= preferred_tenure],
            interest_rate_range={"min_apr": min_apr, "max_apr": round((min_apr + max_apr) / 2, 2)},
            emi_options=_emi_options(
                amount=preferred_amount,
                tenures=[tenure for tenure in tenure_options if tenure <= preferred_tenure],
                min_apr=min_apr,
                max_apr=round((min_apr + max_apr) / 2, 2),
            ),
            offer_rationale=_offer_rationale(
                requested_amount=requested_amount,
                requested_tenure=requested_tenure,
                selected_amount=preferred_amount,
                selected_tenure=preferred_tenure,
                decision_status=decision_status,
                pricing_notes=offer_constraints.pricing_notes,
                variant="core",
            ),
        )
    ]

    if decision_status == "eligible" and max_amount - preferred_amount >= 50000 and len(tenure_options) > 1:
        longer_tenures = [tenure for tenure in tenure_options if tenure >= preferred_tenure]
        offers.append(
            LoanOffer(
                offer_rank=2,
                eligible_min_amount=max(preferred_amount, min_amount),
                eligible_max_amount=max_amount,
                tenure_options=longer_tenures or tenure_options,
                interest_rate_range={"min_apr": round((min_apr + max_apr) / 2, 2), "max_apr": max_apr},
                emi_options=_emi_options(
                    amount=max_amount,
                    tenures=longer_tenures or tenure_options,
                    min_apr=round((min_apr + max_apr) / 2, 2),
                    max_apr=max_apr,
                ),
                offer_rationale=_offer_rationale(
                    requested_amount=requested_amount,
                    requested_tenure=requested_tenure,
                    selected_amount=max_amount,
                    selected_tenure=max(longer_tenures or tenure_options),
                    decision_status=decision_status,
                    pricing_notes=offer_constraints.pricing_notes,
                    variant="stretch",
                ),
            )
        )

    if decision_status == "conditionally_eligible":
        for offer in offers:
            offer.offer_rationale.append("Conditional eligibility reduced the available amount or tenure.")

    return offers[:2]


def _clamp_amount(requested_amount: Any, minimum: float, maximum: float) -> float:
    if requested_amount is None:
        midpoint = minimum + (maximum - minimum) / 2
        return round(midpoint, 2)
    value = float(requested_amount)
    return round(max(minimum, min(maximum, value)), 2)


def _preferred_tenure(requested_tenure: Any, tenure_options: list[int]) -> int:
    if requested_tenure is None:
        return tenure_options[min(len(tenure_options) - 1, len(tenure_options) // 2)]
    requested = int(requested_tenure)
    return min(tenure_options, key=lambda option: abs(option - requested))


def _emi_options(
    amount: float,
    tenures: list[int],
    min_apr: float,
    max_apr: float,
) -> list[dict[str, float | int]]:
    rates = sorted({round(min_apr, 2), round(max_apr, 2)})
    emi_options: list[dict[str, float | int]] = []
    for tenure in tenures:
        for rate in rates:
            emi_options.append(
                {
                    "amount": round(amount, 2),
                    "tenure_months": int(tenure),
                    "annual_rate": rate,
                    "emi": calculate_emi(amount, int(tenure), rate),
                }
            )
    return emi_options


def _offer_rationale(
    requested_amount: Any,
    requested_tenure: Any,
    selected_amount: float,
    selected_tenure: int,
    decision_status: str,
    pricing_notes: list[str],
    variant: str,
) -> list[str]:
    rationale = list(pricing_notes)
    if requested_amount is not None and float(requested_amount) <= selected_amount:
        rationale.append("Requested amount was retained within policy limits.")
    elif requested_amount is not None:
        rationale.append("Offer amount was adjusted to fit policy and risk constraints.")

    if requested_tenure is not None and int(requested_tenure) == selected_tenure:
        rationale.append("Preferred tenure is available in the generated offer.")
    else:
        rationale.append("Tenure options reflect the current risk-band policy.")

    if variant == "stretch":
        rationale.append("This ranked offer stretches the amount within the approved pricing range.")
    elif decision_status == "conditionally_eligible":
        rationale.append("Offer is conservative because the application is only conditionally eligible.")
    return rationale
