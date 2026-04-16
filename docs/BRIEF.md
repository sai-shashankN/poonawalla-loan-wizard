# Agentic AI Video Call-Based Loan Onboarding

*Submission for TenzorX x Poonawalla Fincorp Hackathon — PS3*

## 1. Problem Understanding

Traditional digital lending journeys fail for three recurring reasons: they lose applicants mid-flow, they trust weak self-declared data, and they struggle to capture enough context for compliance and risk decisions without pushing the user into a slow manual process. Form-only journeys create a gap between what the applicant states and what the lender can validate in real time.

The problem statement calls for a secure, compliant, intelligent onboarding system that starts from a campaign link, captures audio/video plus session metadata, extracts application data from a live interaction, evaluates risk and policy, and produces explainable personalized offers. The flow must be paperless, low-friction, and auditable.

This prototype solves that by making the live video session the primary evidence source. Instead of collecting only typed form fields, the system captures verbal consent, income, employment, loan purpose, age-adjacent validation signals, geo/device/IP metadata, and then runs deterministic decisioning on the normalized result. The outcome is a tighter link between customer intent, compliance evidence, and offer generation.

## 2. Solution Overview

The solution is a FastAPI-backed onboarding system with a browser dashboard, SQLite persistence, local artifact storage, provider abstractions for video/STT/CV/LLM, deterministic fraud and rule-engine logic, and a review console for transcript, signals, decisions, offers, and audit events.

The key architectural choice is explicit: the LLM never makes approval decisions. Claude or the mock classifier can normalize transcript content, infer a persona, and raise advisory red flags, but the final decision always comes from a deterministic rule engine bound to policy configuration. This keeps the AI useful without making the approval path opaque or non-defensible.

For Poonawalla Fincorp, the value proposition is clear:

- One-session digital onboarding from secure link to decision-ready summary
- Better evidence capture than a form-only journey
- Explainable policy outcomes instead of black-box AI approvals
- Demo-safe resilience through provider fallbacks and seeded scenarios

## 3. End-to-End Flow

The implemented journey follows the blueprint’s 11-step flow:

1. A campaign link is generated and tied to channel metadata.
2. The customer opens the secure link and starts a controlled session.
3. Browser metadata capture records geo permission, IP, device, and network details.
4. The applicant joins the call and gives explicit verbal consent.
5. Audio is transcribed into timestamped transcript segments.
6. Transcript extraction builds the application draft.
7. CV age estimation adds a soft validation signal.
8. LLM normalization classifies persona and confidence indicators.
9. Bureau, fraud, risk, and deterministic rules execute.
10. Offers are generated when policy allows.
11. The dashboard renders transcript, signals, decision explanations, offers, artifacts, and audit history.

### Sequence Diagram

```mermaid
sequenceDiagram
    participant Customer
    participant Browser
    participant API as FastAPI Backend
    participant Daily
    participant Deepgram
    participant Claude
    participant Rekognition
    participant Engine as Risk + Rule Engine
    participant DB as SQLite + Audit Store
    participant Dashboard

    Customer->>Browser: Open secure campaign link
    Browser->>API: POST /session/start
    API->>Daily: Create room or degrade to mock
    API->>DB: Persist bootstrap + audit events
    Customer->>Browser: Join session and speak
    Browser->>API: Metadata + audio upload
    API->>Deepgram: STT or mock fallback
    API->>Rekognition: CV age estimation or mock fallback
    API->>Claude: LLM normalization or mock fallback
    API->>Engine: Fraud, risk, policy, offers
    Engine->>DB: Persist assessment, offers, audit
    Dashboard->>API: Fetch summary + analytics
    API->>DB: Load full review payload
    API-->>Dashboard: Render decision dashboard
```

### Dashboard screenshots to highlight

- Application overview card: consent, employment, income, purpose, age, campaign source
- Session metadata card: IP, device, geo permission, recording URI, timestamps
- Transcript viewer and signal panel: evidence-backed extraction and fraud markers
- Risk assessment and offer panel: deterministic decision with explanations and EMI outputs
- Audit trail: chronological trace of the full journey, including provider fallback events

## 4. Technical Architecture

The backend is intentionally modular so real providers and mock providers can swap without breaking the API or schema.

### Architecture Diagram

```mermaid
flowchart LR
    Browser[Frontend Browser Dashboard]
    API[FastAPI Backend]
    Routes[API Routes]
    Services[Service Layer]
    Providers[Provider Abstraction Layer]
    Daily[Daily]
    Deepgram[Deepgram]
    Rekognition[Rekognition]
    Claude[Claude]
    Mock[Mock Providers]
    SQLite[(SQLite)]
    Audit[(Audit Store)]
    Artifact[(Artifact Store)]

    Browser --> API
    API --> Routes
    Routes --> Services
    Services --> Providers
    Providers --> Daily
    Providers --> Deepgram
    Providers --> Rekognition
    Providers --> Claude
    Providers --> Mock
    Services --> SQLite
    SQLite --> Audit
    Services --> Artifact
```

### Provider abstraction layer

Every provider sits behind a local wrapper. This protects the rest of the codebase from provider-specific request and response shapes. In Phase 5, the real providers were hardened so any exception degrades to a mock provider, logs a warning with `structlog`, and emits a `provider_fallback` audit event.

### Why mock mode exists

Mock mode is not a shortcut; it is a reliability strategy. It guarantees the hackathon demo remains deterministic even if external APIs fail, credentials are missing, or network conditions degrade. The same route contracts, schema, and dashboard remain valid in both real and mock operation.

### Database schema overview

The prototype persists 12 entities:

1. `campaign_link`
2. `onboarding_session`
3. `customer_application`
4. `transcript_segment`
5. `extracted_signal`
6. `bureau_profile`
7. `policy_config`
8. `risk_assessment`
9. `llm_classification`
10. `loan_offer`
11. `artifact`
12. `audit_event`

These table boundaries were chosen to preserve a clean migration path from SQLite to Postgres and object storage later.

## 5. Judging Criteria Mapping

### End-to-End Digitisation

- The system covers the full journey from secure campaign link to decision dashboard in one digital flow.
- Verbal consent, metadata capture, transcript extraction, assessment, and offer generation all occur without paper handling.
- The admin demo seed endpoint proves the full journey in one call for judges.

### Accuracy & Compliance

- Explicit verbal consent is mandatory and persisted with timestamp and transcript evidence.
- Geo, IP, device, and session metadata are recorded for compliance-adjacent traceability.
- Audit events and artifacts create a replayable decision trail rather than an opaque output.

### Risk Mitigation

- The rule engine enforces deterministic hard stops and manual-review triggers.
- Fraud detection covers geo mismatch, age mismatch, consent integrity, low-confidence extraction, device risk, and multi-signal correlation.
- Risk scoring, bureau profile, and policy hits are persisted and visible to reviewers.

### Intelligence & Personalization

- The LLM layer normalizes unstructured conversation into structured fields and persona hints.
- Personalized offer generation adapts amount, tenure, APR range, and EMI illustrations within policy constraints.
- LLM red flags can raise review requirements, but never override hard policy rules.

### Scalability & Reliability

- FastAPI routes are async and cleanly separated from provider implementations.
- SQLite lock retries, route-level rollback handling, `/health`, and startup schema checks improve runtime stability.
- External provider exceptions degrade to mock mode, preserving demo continuity.

## 6. Decision Engine Deep Dive

The decision engine is the core trust boundary of the prototype. It consumes the normalized application, bureau profile, CV signal, LLM confidence indicators, frontend metadata, and fraud signals, then evaluates them in a fixed order:

1. Mandatory prerequisites
2. Hard ineligibility rules
3. Manual-review rules
4. Offer constraints
5. Final decision priority: `ineligible` > `manual_review` > `conditionally_eligible` > `eligible`

### Decision Flow Diagram

```mermaid
flowchart TD
    A[Application + Signals Ready] --> B{Consent granted?}
    B -- No --> X[Ineligible]
    B -- Yes --> C{Age within policy bounds?}
    C -- No --> X
    C -- Yes --> D{Income above floor?}
    D -- No --> X
    D -- Yes --> E{Purpose supported?}
    E -- No --> X
    E -- Yes --> F{Defaults or bureau below minimum?}
    F -- Yes --> X
    F -- No --> G{Manual review triggers?}
    G -- Yes --> M[Manual Review]
    G -- No --> H{Thin-file / new-to-credit?}
    H -- Yes --> Y[Conditionally Eligible]
    H -- No --> Z[Eligible]
```

### Worked example: eligible

- Salaried applicant
- Monthly income INR 62,000
- Home-improvement purpose
- Bureau score 742
- Geo granted and clean transcript evidence

Outcome: `eligible` with standard offer generation.

### Worked example: conditionally eligible

- Clean applicant, but bureau tier is `new_to_credit`
- Hard rules pass
- Amount and tenure are constrained by thin-file policy

Outcome: `conditionally_eligible`.

### Worked example: ineligible

- Monthly income INR 18,000
- Policy income floor is INR 25,000

Outcome: `ineligible` due deterministic hard stop.

### Why the LLM is advisory only

The LLM can infer persona and flag ambiguity, but it cannot convert a failed policy case into an approved one. That keeps the decision system explainable, testable, and safer for regulated lending use cases.

## 7. Fraud & Compliance

### Five fraud signal types

1. Geo mismatch: missing geo, poor accuracy, out-of-area coordinates, or campaign-region mismatch
2. Age mismatch: material gap between declared age and CV-estimated age
3. Consent integrity: incomplete or weak verbal consent evidence
4. Low-confidence extraction: uncertain income, purpose, employment, or consent capture
5. Device risk: suspicious IP ranges or automation-like user agents

### Multi-signal correlation

Single weak indicators can occur naturally. The system therefore raises an additional high-severity fraud flag when multiple independent indicators appear together. This is important because real fraud patterns often emerge from combinations, not isolated signals.

### Audit event taxonomy

The audit stream captures:

- Link creation and opening
- Session start and join
- Metadata capture
- Consent capture
- Transcript completion
- CV and LLM outputs
- Provider fallback degradation
- Risk decision and offer generation
- Dashboard review access

### Consent posture

The prototype requires explicit spoken consent and preserves the transcript reference plus timestamp. This creates stronger traceability than a checkbox-only journey.

### What production would add

- CKYC, PAN, Aadhaar, OCR, and liveness integrations
- Stronger retention and masking policies for PII
- Formal reviewer identity, RBAC, and operational audit controls

## 8. Demo Instructions

### Run locally

```bash
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python run.py
```

Open `http://127.0.0.1:8000/static/index.html`.

### Happy-path walkthrough

1. Call `POST /admin/seed-demo`
2. Open the returned `summary_path`
3. Review the seeded happy-path application
4. Show transcript, signals, decision, offers, and audit trail

### Edge-case demonstrations

The same `POST /admin/seed-demo` response includes seeded application IDs for:

- `eligible`
- `conditionally_eligible`
- `manual_review`
- `ineligible`

### Mock mode vs real provider mode

- Mock mode guarantees deterministic demo behavior.
- Real providers can be enabled via environment variables.
- If a real provider fails, the backend falls back to mock mode and records a `provider_fallback` audit event.

## 9. Limitations and Next Steps

### Prototype limitations

- SQLite and local artifact storage are prototype choices, not production-scale infrastructure.
- Live KYC and live bureau integrations are not wired in this submission.
- Operator auth, rate limiting, and full observability remain future work.

### Migration path

- Replace SQLite with Postgres while preserving the current table model.
- Move artifact URIs from local filesystem to S3-compatible storage.
- Introduce queue-backed async workers for heavier media and model workloads.

### Production readiness checklist

- Managed secrets and key rotation
- Reviewer authentication and authorization
- Encrypted object storage and retention workflows
- Central monitoring, alerting, and tracing
- Concurrency and soak testing
- External KYC and bureau integrations

### Post-hackathon roadmap

- Real-time streaming STT and live interviewer guidance
- Richer fraud features and cross-session linkage
- Human review workflow states and reviewer console actions
- Production data governance and compliance controls

## 10. Team

Solo submission.

Development approach:

- Claude for architecture exploration and document drafting
- GPT-5.3 Codex for implementation and repository edits
- GPT-5.4 plan review for execution quality and final-phase hardening

The project was built as an AI-orchestrated engineering workflow, but the final system design keeps deterministic decision boundaries explicit and reviewable for the judging panel.
