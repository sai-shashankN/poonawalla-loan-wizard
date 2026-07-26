# Phase 12 — FinGuard Evaluation Pack

Implement only after the user explicitly approves `PLAN.md` section 17.

## Objective

Build the governed FinGuard KYC/risk-review extension exactly as specified in `PLAN.md` section 17. Reuse the existing SQLite helpers, audit conventions, FastAPI error envelope, provider-fallback philosophy, reviewer dashboard, and verification script.

## Mandatory constraints

- Preserve the user-owned modified `submission/SUBMISSION_DECK.pptx` and untracked `submission/SUBMISSION_DECK_round1.pptx`.
- Do not make autonomous lending, KYC approval, bureau, or offer decisions.
- Keep the existing deterministic risk engine authoritative.
- The agent output is bounded, evidence-referenced, citation-verified, and schema validated.
- Every completed review stops at a named human approval gate.
- Approval must verify the evidence snapshot checksum.
- Policy data is synthetic and must not be represented as actual Poonawalla policy.
- Provider failure, invalid JSON, prompt injection, low retrieval score, or unsupported claims must fall back to deterministic `manual_review`/`request_information`.
- Generated evaluation evidence must come from actual code paths.

## Deliverables

1. Idempotent FinGuard schema migration and verification.
2. Versioned synthetic policy corpus with section-level citations.
3. Deterministic policy retrieval plus portable fallback.
4. Evidence collector over existing application/session/transcript/bureau/risk/fraud records.
5. Structured reviewer, hallucination/prompt-injection guardrails, and checksum-chained audit.
6. Review, decision, audit, and latest-evaluation API endpoints.
7. Reviewer-facing FinGuard panel in the current UI.
8. Exactly 75 evaluation cases spanning the six categories in `PLAN.md`.
9. JSON and Markdown evaluation artifacts with correctness, latency, cost, and failure metrics.
10. Unit, API, migration, idempotency, stale-approval, guardrail, and audit-tamper tests.
11. README/docs/environment updates and a clean `scripts/verify.ps1` run.

## Phase completion report

Return:

- files changed;
- schema and API contracts delivered;
- evaluation case count and metric summary;
- exact test/build commands and results;
- any deviations from `PLAN.md`;
- remaining credential-dependent or production-only limitations.
