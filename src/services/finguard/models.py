from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


FindingType = Literal[
    "missing_evidence",
    "identity_mismatch",
    "age_mismatch",
    "income_mismatch",
    "bureau_risk",
    "fraud_signal",
    "policy_exclusion",
    "consent_gap",
    "prompt_injection",
]
Recommendation = Literal["clear", "request_information", "manual_review", "reject_recommended"]


class PolicyCitation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_id: str
    section_ref: str
    version: str


class PolicyHit(PolicyCitation):
    title: str
    heading: str
    body: str
    score: float = Field(ge=0)


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    finding_type: FindingType
    severity: Literal["info", "low", "medium", "high", "critical"]
    summary: str = Field(min_length=5, max_length=1000)
    evidence_refs: list[str] = Field(min_length=1)
    policy_citations: list[PolicyCitation] = Field(min_length=1)
    deterministic_check: str
    supported: bool = True


class GuardrailReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    passed: bool
    checks: dict[str, bool]
    violations: list[str]
    forced_recommendation: Recommendation | None = None


class ReviewResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_run_id: str
    application_id: str
    status: Literal["awaiting_approval", "failed"]
    recommendation: Recommendation
    recommendation_confidence: float = Field(ge=0, le=1)
    findings: list[Finding]
    policy_hits: list[PolicyHit]
    evidence_snapshot: dict
    evidence_snapshot_checksum: str
    guardrails: GuardrailReport
    model_backend: str
    model_name: str | None = None
    prompt_version: str = "finguard-v1"
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    estimated_cost_usd: float = Field(default=0, ge=0)
    latency_ms: int = Field(ge=0)
