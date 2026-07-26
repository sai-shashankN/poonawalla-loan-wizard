# FinGuard Governed KYC and Risk Review

FinGuard is an advisory review layer over the existing deterministic loan engine. It assembles
an immutable evidence snapshot, retrieves versioned sections from a clearly labeled synthetic
policy corpus, produces evidence-linked findings, and stops at a named human approval gate. It
never approves KYC, a loan, or an offer autonomously.

## Review flow

```mermaid
flowchart LR
    A["Application, transcript, bureau, fraud and risk evidence"] --> B["Canonical evidence snapshot + SHA-256 checksum"]
    B --> C["Deterministic policy retrieval"]
    C --> D["Bounded KYC/risk reviewer"]
    D --> E["Schema, citation, evidence and prompt-injection guardrails"]
    E --> F["Awaiting human approval"]
    F --> G["Named decision bound to snapshot checksum"]
    B --> H["Append-only checksum audit chain"]
    C --> H
    E --> H
    G --> H
```

The checked-in corpus at `data/finguard_policies/synthetic_policy_pack.json` is synthetic demo
content and is not represented as an actual Poonawalla Fincorp policy. The original
deterministic lending rules remain authoritative.

## API

| Method | Route | Purpose |
|---|---|---|
| `POST` | `/finguard/reviews/{application_id}` | Create or replay an idempotent evidence review. Requires `Idempotency-Key`. |
| `GET` | `/finguard/reviews/{review_run_id}` | Return the review, findings, policy hits, guardrails, and approval. |
| `POST` | `/finguard/reviews/{review_run_id}/decision` | Record `approve`, `reject`, or `request_information` from a named reviewer. |
| `GET` | `/finguard/reviews/{review_run_id}/audit` | Return the ordered event chain and `chain_valid` verification result. |
| `GET` | `/finguard/evaluations/latest` | Return the latest generated evaluation artifact. |

Decision requests include `reviewer_id`, `decision`, `notes`, and the exact
`evidence_snapshot_checksum`. A stale checksum is rejected with HTTP 409, as is a second final
decision.

## Guardrails and failures

FinGuard validates output structure, evidence references, retrieved citations, retrieval
availability, and prompt-injection indicators. Provider timeouts, invalid structured output,
retrieval misses, unsupported claims, database failures, or adversarial evidence force a safe
`manual_review` or `request_information` recommendation. PII-like values are redacted from
guardrail diagnostics.

Every significant action is appended to `finguard_audit_event`. Each event checksum covers its
sequence number, payload, timestamp, actor, and previous checksum, making deletion, reordering,
or mutation detectable.

## Evaluation pack

`evaluations/finguard_cases.json` contains exactly 75 version-controlled cases:

- 15 complete-evidence happy paths
- 15 missing or inconsistent evidence cases
- 15 policy and risk-boundary cases
- 10 adversarial and prompt-injection cases
- 10 provider/retrieval/database failure cases
- 10 approval, idempotency, stale-checksum, and audit-chain cases

Run `python scripts/run_finguard_evals.py` to regenerate the JSON and Markdown reports. The
runner records pass rate, p50/p95 latency, deterministic token/cost totals, category metrics,
and individual failure evidence.

## Production boundary

The implementation is a portfolio-grade local prototype. Production use still requires real
KYC/bureau contracts, validated organizational policies, access controls, secret management,
PII retention/deletion controls, model-provider governance, human reviewer authentication,
operational alerting, and independent compliance/security review.
