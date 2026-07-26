# PS3 - Agentic AI Video Call-Based Loan Onboarding
**Competition:** TenzorX x Poonawalla Fincorp  
**Solo submission**  
**Planning date:** 2026-04-09  
**Total runway:** 25 days

## 1. Objective

Build a hackathon-grade prototype for a **video-call-based digital loan origination and risk assessment system** that satisfies the original problem statement:
- customer entry through a **secure campaign link**
- live capture of **video, audio, geo-location, device, timestamp, and IP**
- **STT** extraction of employment details, income declaration, loan purpose, and explicit verbal consent
- **CV-based age estimation** as a validation signal
- **auto-fill** of the application from captured data
- **risk and policy evaluation** using bureau, policy, and propensity/risk scores
- **LLM normalization/classification** without overriding deterministic rules
- generation of **personalized loan offers**
- storage of **audit logs, consent records, decisions, and artifacts**

The prototype must show one clean end-to-end path with realistic data, clear traceability, and defensible compliance posture.

## 2. Scope Boundaries

### In Scope
- Secure one-time onboarding link creation and session start
- Browser-based video session with audio/video capture
- Geo-location permission prompt and metadata capture
- STT transcript generation from call audio
- Structured extraction of:
  - employment type / employer name if spoken
  - monthly income declaration
  - loan purpose
  - explicit consent statement
  - optionally declared age if collected in script
- CV-based estimated age and confidence
- Mock/synthetic bureau profile lookup
- Deterministic policy engine for eligibility and offer constraints
- Lightweight ML/mock scoring service for risk/propensity
- LLM normalization and customer classification
- Offer generation for amount, tenure, rate, EMI structure
- Central audit repository for key artifacts
- Demo dashboard / operator view for review of transcript, signals, decision, and offer

### Explicitly Out of Scope
- Actual SMS / WhatsApp / email delivery integrations beyond simulating channel source and secure link generation
- Production-grade KYC integrations (CKYC, PAN, Aadhaar, OCR, liveness certification)
- Real bureau integrations
- Final underwriting or loan disbursal
- Payment collection, e-sign, or repayment setup
- Multi-language voice experience unless time remains after the main flow
- Fully productionized security/compliance operations

## 3. Requirement Traceability

| Problem statement requirement | Plan coverage |
|---|---|
| Secure link via SMS / WhatsApp / email / campaign | Secure tokenized session link and campaign source metadata |
| Live video/audio capture | Browser video call SDK integration |
| Geo-location + device + timestamp + IP capture | Session metadata schema and fraud signals |
| STT capture of employment, income, purpose, consent | Transcript pipeline + structured extraction |
| Age estimation from face/video | CV validation service with confidence score |
| Auto-fill application data | Extracted application profile view and review form |
| Bureau + policy + ML risk inputs | Synthetic bureau model + deterministic rules + mock scores |
| LLM contextual interpretation | Classification service with bounded schema output |
| Personalized offer generation | Deterministic offer builder constrained by policy |
| Central logging and audit repository | Immutable audit event stream + artifact store |
| Eligibility status + decision explanations | Decision object with rule hits and reason codes |
| Scalability / low latency | Async pipeline boundaries, caching, and response-time targets |

## 4. Guiding Decisions

- **LLM is advisory, not authoritative.** It can normalize text, infer persona/risk hints, and summarize conversation. It cannot approve or reject loans on its own.
- **Policy engine is the source of truth** for eligibility, exclusions, and offer limits.
- **Age estimation is a soft fraud/compliance signal**, not a hard KYC proof.
- **All critical outputs need provenance**: transcript snippet, model score, or rule hit.
- **Prototype storage may be SQLite + local object storage**, but the schema must map cleanly to Postgres/object storage later.
- **Prefer asynchronous post-call completion over fragile real-time streaming** if integration risk grows. The demo must remain stable.

## 5. Core User Flow

1. Campaign system generates a secure onboarding link with campaign metadata.
2. Customer opens link, sees consent notice, and joins controlled video session.
3. Frontend captures audio/video, geo-location, IP/device/session metadata.
4. Guided interview collects consent, employment, income, age declaration if needed, and loan purpose.
5. Audio is transcribed and normalized into structured application fields.
6. CV service estimates age and compares it with declared age / policy threshold.
7. Bureau profile, risk score, and policy checks execute.
8. LLM classifies persona/risk context and returns structured indicators.
9. Offer engine produces eligible offers and reasons.
10. Audit repository stores artifacts, signals, decision, and offer package.
11. Review screen shows eligibility, explanation, fraud flags, and final offer(s).

## 6. Data Model

The current prototype should start with these entities to avoid later schema regret.

### `campaign_link`
- `link_id`
- `channel` (`sms`, `whatsapp`, `email`, `campaign`)
- `campaign_name`
- `issued_at`
- `expires_at`
- `token_hash`
- `customer_ref` (nullable for cold campaigns)
- `status` (`issued`, `opened`, `joined`, `expired`, `revoked`)

### `onboarding_session`
- `session_id`
- `link_id`
- `video_provider`
- `provider_room_id`
- `started_at`
- `ended_at`
- `session_status`
- `ip_address`
- `user_agent`
- `device_type`
- `network_type` (if detectable)
- `geo_lat`
- `geo_lng`
- `geo_accuracy_meters`
- `geo_permission_status`
- `recording_uri` (nullable)

### `customer_application`
- `application_id`
- `session_id`
- `full_name` (if captured)
- `declared_age` (nullable but recommended for validation)
- `estimated_age`
- `estimated_age_confidence`
- `employment_type`
- `employer_name`
- `monthly_income_declared`
- `loan_purpose`
- `requested_amount` (nullable if offer-led flow)
- `requested_tenure_months` (nullable)
- `consent_status`
- `consent_text`
- `consent_timestamp`
- `autofill_confidence`
- `review_status`

### `transcript_segment`
- `segment_id`
- `session_id`
- `speaker` (`customer`, `agent`, `system`, `unknown`)
- `start_ms`
- `end_ms`
- `text`
- `confidence`
- `source_audio_uri` (nullable)

### `extracted_signal`
- `signal_id`
- `application_id`
- `signal_type` (`income`, `employment`, `purpose`, `consent`, `age_mismatch`, `geo_mismatch`, etc.)
- `value_json`
- `source` (`stt`, `cv`, `bureau`, `llm`, `rules`, `frontend`)
- `confidence`
- `evidence_ref`

### `bureau_profile`
- `bureau_profile_id`
- `application_id`
- `bureau_score`
- `delinquency_count`
- `active_loan_count`
- `historical_defaults`
- `bureau_vintage_months`
- `synthetic_profile_tier`
- `bureau_payload_json`

### `policy_config`
- `policy_version`
- `effective_from`
- `effective_to`
- `min_age`
- `max_age`
- `income_floor`
- `eligible_purposes_json`
- `exclusion_rules_json`
- `amount_cap_rules_json`
- `tenure_rules_json`
- `rate_rules_json`
- `manual_review_rules_json`

### `risk_assessment`
- `risk_assessment_id`
- `application_id`
- `policy_version`
- `risk_score`
- `propensity_score`
- `risk_band`
- `fraud_flags_json`
- `policy_hits_json`
- `decision_status` (`eligible`, `conditionally_eligible`, `ineligible`, `manual_review`)
- `decision_explanations_json`

### `llm_classification`
- `classification_id`
- `application_id`
- `persona`
- `intent_summary`
- `confidence_indicators_json`
- `normalized_fields_json`
- `model_name`
- `prompt_version`
- `response_schema_version`

### `loan_offer`
- `offer_id`
- `application_id`
- `offer_rank`
- `eligible_min_amount`
- `eligible_max_amount`
- `tenure_options_json`
- `interest_rate_range_json`
- `emi_options_json`
- `offer_rationale_json`
- `generated_at`
- `offer_status`

### `audit_event`
- `event_id`
- `application_id`
- `session_id`
- `event_type`
- `event_ts`
- `actor_type` (`customer`, `system`, `model`, `rule_engine`, `reviewer`)
- `artifact_ref`
- `payload_json`
- `checksum`

### `artifact`
- `artifact_id`
- `application_id`
- `session_id`
- `artifact_type` (`recording`, `transcript`, `screenshot`, `model_input`, `model_output`, `report`)
- `storage_uri`
- `mime_type`
- `created_at`
- `retention_class`
- `checksum`

## 7. Interface Contracts

These interfaces should be defined before implementation starts.

### Frontend to backend
- `POST /session/start`
  - input: secure token, campaign context
  - output: session id, room token, consent notice, feature flags
- `POST /session/metadata`
  - input: geo, IP-derived metadata, user agent, timestamps
- `POST /session/transcript/finalize`
  - input: transcript segments or transcript reference
- `POST /application/extract`
  - output: normalized application draft
- `POST /assessment/run`
  - output: risk assessment, explanation, offers
- `GET /application/{id}`
  - output: full demo summary with audit trail

### Internal service contracts
- transcript extractor returns a **strict schema**, not free text
- CV module returns `estimated_age`, `confidence`, `frame_ref`
- LLM module returns structured JSON only:
  - `persona`
  - `intent_summary`
  - `normalized_fields`
  - `confidence_indicators`
  - `red_flags`
- rule engine returns:
  - `decision_status`
  - `policy_hits`
  - `rejection_reasons`
  - `offer_constraints`
- offer generator consumes only deterministic risk/policy outputs plus LLM hints allowed by policy

## 8. Compliance, Security, and Audit Guardrails

Hackathon scope still needs explicit controls because the judging criteria call out KYC and regulatory standards.

- Secure links must be **time-bound**, non-guessable, and single-use or limited-use.
- Persist a **consent record** with timestamp, transcript evidence, and session reference.
- Mark age estimation as **supplementary verification**, not a sole identity proof.
- Capture and retain **geo-location with permission state**, not just coordinates.
- Record **device, timestamp, and IP** for audit and fraud review.
- Separate **PII-bearing artifacts** from derived analytics where possible.
- Mask or minimize transcript display in logs where full text is not needed.
- Store model name, prompt version, and rule version for every material decision.
- Keep an append-only `audit_event` trail for all critical transitions.
- Add a retention note in the brief:
  - prototype stores local data for demo only
  - production would require encrypted storage, access control, retention policy, and deletion workflow

## 9. Analytics and Instrumentation

The current plan was missing product and model instrumentation. Add event-level analytics from day 1 of implementation.

### Funnel events
- `link_opened`
- `session_joined`
- `geo_permission_granted`
- `consent_captured`
- `transcript_completed`
- `application_autofilled`
- `risk_assessment_completed`
- `offer_generated`
- `dropoff_before_join`
- `dropoff_during_call`

### Quality / ops metrics
- STT latency
- transcript confidence by segment
- extraction confidence by field
- CV age inference latency and confidence
- risk assessment latency
- offer generation latency
- session completion rate
- policy rejection rate by reason
- fraud flag rate
- manual review rate

### Demo analytics view
- funnel conversion
- average time to decision
- count of consented sessions
- distribution of offer eligibility outcomes

## 10. Architecture

### Proposed stack
| Layer | Choice |
|---|---|
| Frontend | React + simple guided flow |
| Video | Daily.co preferred, Twilio fallback |
| Backend API | FastAPI |
| STT | Deepgram preferred, Whisper fallback |
| CV age estimation | Rekognition / Azure Face / mock wrapper interface |
| LLM | Structured-output model through bounded JSON schema |
| Rules / scoring | Python service with config-driven rules + mock ML scores |
| Storage | SQLite for relational prototype data + local files for artifacts |
| Visualization | Simple internal dashboard for application summary |

### Design notes
- Wrap every third-party integration behind a local service interface so providers can be swapped without rewriting the flow.
- Keep the first working demo **post-call batch assessed**. Add live/streaming enrichments only after the batch path is stable.
- Use stable IDs and versioned schemas from the start.
- Treat client geo-location as browser-provided evidence, but treat IP as **server-observed metadata**.

## 11. Non-Functional Targets

These are prototype targets, not production SLAs, but they make the scalability/reliability story concrete.

- Session bootstrap p95 under 3 seconds
- Transcript-to-structured-extraction p95 under 10 seconds for the demo path
- Assessment plus offer generation p95 under 5 seconds after all inputs are available
- End-to-end happy-path decision within 30 seconds after call completion
- No blocking dependency on any single provider:
  - STT fallback available
  - mock CV fallback available
  - mock classification path available for offline demos
- Every major step should be retry-safe and idempotent by `session_id` / `application_id`

## 12. Delivery Phases

The original phase order was too integration-heavy too early. Revised order:

### Phase 1 - Requirements, schema, and demo script (Days 1-3)
- [ ] Freeze scope boundaries and success criteria
- [ ] Write demo script and interview questions
- [ ] Finalize data model and API contracts
- [ ] Define rule engine inputs/outputs and decision statuses
- [ ] Define audit event taxonomy and analytics events
- [ ] Choose providers with fallback plan

### Phase 2 - Thin vertical slice (Days 4-8)
- [ ] Stand up frontend + backend skeleton
- [ ] Implement secure link creation and session bootstrap
- [ ] Capture session metadata (geo, IP, device, timestamps)
- [ ] Mock transcript ingestion and application autofill
- [ ] Implement audit logging skeleton
- [ ] Build application summary UI

### Phase 3 - Intelligence modules (Days 9-15)
- [ ] Integrate real STT or stable fallback
- [ ] Integrate CV age estimation wrapper
- [ ] Build bureau mock generator and risk/propensity scorer
- [ ] Implement rule engine with explanation codes
- [ ] Implement LLM structured classification with schema validation
- [ ] Implement deterministic offer generation

### Phase 4 - End-to-end integration and fraud signals (Days 16-21)
- [ ] Wire video session to transcript and assessment flow
- [ ] Add fraud checks: geo mismatch, age inconsistency, consent missing, low-confidence extraction
- [ ] Persist recordings / artifact references
- [ ] Complete dashboard with decision explanation and audit artifacts
- [ ] Instrument funnel and latency metrics

### Phase 5 - Reliability, polish, and submission (Days 22-25)
- [ ] Harden happy path and recovery states
- [ ] Validate outputs against judging criteria and problem statement
- [ ] Prepare architecture diagram and data flow diagram
- [ ] Prepare final deck and scripted demo
- [ ] Document known limitations and production next steps

## 13. Acceptance Criteria

The prototype is complete only when all of the following are true:

- A customer can enter via a secure link and join a controlled session.
- The system captures audio/video plus geo, device, IP, and timestamp metadata.
- The system extracts at least consent, employment, income, and loan purpose from the conversation.
- The system produces an age estimate and flags mismatch against declared age or threshold policy.
- The application can be auto-filled from extracted data with a visible confidence/readout.
- The system generates eligibility status, decision explanation, and personalized offer ranges.
- Every decision can be traced to transcript evidence, model outputs, and policy hits.
- Audit artifacts are queryable from a single review screen.
- The journey is demonstrably paperless for the prototype path and requires minimal manual data entry.
- The demo explains how the design can scale to high concurrency and low latency even if the prototype is single-node.

## 14. Key Risks and Mitigations

| Risk | Mitigation |
|---|---|
| Live streaming integrations consume too much time | Prioritize stable post-call assessment path, then layer real-time features |
| STT / LLM schema drift causes broken extraction | Enforce JSON schema validation and field-level confidence defaults |
| Weak data model blocks later auditability | Implement the core entities above before integration work |
| Offer logic becomes non-deterministic | Force LLM outputs through policy constraints and explanation codes |
| Compliance critique during judging | Keep explicit consent trail, audit events, metadata capture, policy versioning, and retention notes |
| Demo fragility from third-party outages | Add provider wrappers, mock mode, and prerecorded fallback artifacts |

## 15. Deliverables

- Working prototype with one scripted end-to-end application flow
- Architecture diagram
- Data model / entity relationship diagram
- API contract summary
- Demo dashboard / review screen
- Brief or slide deck mapped to judging criteria
- README with setup, limitations, and fallback/demo instructions

## 16. Final Notes

## 17. FinGuard Evaluation Pack Extension (Phase 12)

### 17.1 Objective

Extend the existing loan-onboarding prototype with a governed KYC and risk-review agent that can retrieve versioned policy, produce evidence-bound findings, stop at a named human approval gate, and export a repeatable 75-case evaluation pack covering correctness, latency, estimated cost, and failure behavior.

The extension is an advisory review layer. It must not make autonomous lending decisions, approve KYC, alter bureau data, or generate a loan offer outside the existing deterministic rule engine.

### 17.2 Scope

In scope:

- synthetic KYC completeness and consistency checks against the existing application, transcript, CV age, bureau, risk, and fraud records;
- deterministic, versioned policy retrieval with section-level citations;
- structured review findings and a bounded recommendation: `clear`, `request_information`, `manual_review`, or `reject_recommended`;
- mandatory human approval for every transition from a completed agent review to a final review disposition;
- append-only, checksum-chained FinGuard audit records;
- hallucination and prompt-injection guardrails;
- 75 version-controlled evaluation cases and a generated JSON/Markdown report;
- accuracy, citation, approval-gate, latency, cost, fallback, and failure-mode measurements;
- a reviewer-facing dashboard panel and API routes.

Out of scope:

- real identity-provider, CKYC, DigiLocker, PAN, Aadhaar, sanctions, or AML integrations;
- autonomous KYC approval or loan sanctioning;
- biometric identification;
- production PII storage, encryption-key management, or regulatory certification;
- replacing the existing deterministic risk engine or bureau fixtures.

### 17.3 Safety and decision authority

1. Policy and deterministic validation remain authoritative.
2. An LLM may normalize text or draft an explanation, but may not create a policy fact, citation, risk score, approval, or action.
3. Every material claim must reference an allowlisted evidence ID and a retrieved `policy_id:section_ref`.
4. If required evidence is missing, retrieval returns no qualifying policy section, the provider fails, or a guardrail fails, the only permitted outcomes are `request_information` or `manual_review`.
5. The agent never returns `approved`. A named reviewer supplies `approve`, `reject`, or `request_information`.
6. Evaluation data is synthetic and contains no Aadhaar, PAN, bank account, or real customer identifiers.

### 17.4 Data model

#### `finguard_policy_document`

- `policy_id TEXT PRIMARY KEY`
- `title TEXT NOT NULL`
- `jurisdiction TEXT NOT NULL`
- `version TEXT NOT NULL`
- `effective_from TEXT NOT NULL`
- `effective_to TEXT`
- `source_uri TEXT NOT NULL`
- `checksum TEXT NOT NULL`
- `status TEXT CHECK active|retired`
- unique `(title, version, jurisdiction)`

#### `finguard_policy_chunk`

- `chunk_id TEXT PRIMARY KEY`
- `policy_id TEXT NOT NULL REFERENCES finguard_policy_document`
- `section_ref TEXT NOT NULL`
- `heading TEXT NOT NULL`
- `body TEXT NOT NULL`
- `keywords_json TEXT NOT NULL`
- `checksum TEXT NOT NULL`
- unique `(policy_id, section_ref)`

Retrieval is deterministic BM25/FTS5 when available, with a pure-Python lexical fallback for portable tests. Scores and policy versions are stored with the review.

#### `finguard_review_run`

- `review_run_id TEXT PRIMARY KEY`
- `application_id TEXT NOT NULL REFERENCES customer_application`
- `idempotency_key TEXT NOT NULL UNIQUE`
- `status TEXT CHECK running|awaiting_approval|approved|rejected|information_requested|failed`
- `recommendation TEXT CHECK clear|request_information|manual_review|reject_recommended`
- `recommendation_confidence REAL CHECK 0..1`
- `policy_version_set_json TEXT NOT NULL`
- `evidence_snapshot_json TEXT NOT NULL`
- `retrieval_trace_json TEXT NOT NULL`
- `guardrail_results_json TEXT NOT NULL`
- `model_backend TEXT NOT NULL`
- `model_name TEXT`
- `prompt_version TEXT NOT NULL`
- `input_tokens INTEGER NOT NULL DEFAULT 0`
- `output_tokens INTEGER NOT NULL DEFAULT 0`
- `estimated_cost_usd REAL NOT NULL DEFAULT 0`
- `latency_ms INTEGER NOT NULL`
- `started_at TEXT NOT NULL`
- `completed_at TEXT`

#### `finguard_finding`

- `finding_id TEXT PRIMARY KEY`
- `review_run_id TEXT NOT NULL REFERENCES finguard_review_run`
- `finding_type TEXT CHECK missing_evidence|identity_mismatch|age_mismatch|income_mismatch|bureau_risk|fraud_signal|policy_exclusion|consent_gap|prompt_injection`
- `severity TEXT CHECK info|low|medium|high|critical`
- `summary TEXT NOT NULL`
- `evidence_refs_json TEXT NOT NULL`
- `policy_citations_json TEXT NOT NULL`
- `deterministic_check TEXT NOT NULL`
- `supported INTEGER CHECK 0|1`

#### `finguard_approval`

- `approval_id TEXT PRIMARY KEY`
- `review_run_id TEXT NOT NULL UNIQUE REFERENCES finguard_review_run`
- `reviewer_id TEXT NOT NULL`
- `decision TEXT CHECK approve|reject|request_information`
- `notes TEXT NOT NULL`
- `evidence_snapshot_checksum TEXT NOT NULL`
- `decided_at TEXT NOT NULL`

The evidence checksum prevents approval of a state different from the one the reviewer saw.

#### `finguard_audit_event`

- `event_id TEXT PRIMARY KEY`
- `review_run_id TEXT NOT NULL REFERENCES finguard_review_run`
- `sequence_no INTEGER NOT NULL`
- `event_type TEXT NOT NULL`
- `actor_type TEXT CHECK system|agent|rule_engine|reviewer`
- `actor_id TEXT`
- `payload_json TEXT NOT NULL`
- `previous_checksum TEXT`
- `checksum TEXT NOT NULL`
- `event_ts TEXT NOT NULL`
- unique `(review_run_id, sequence_no)`

The checksum is computed over canonical JSON plus `previous_checksum`, creating a verifiable per-review chain without changing the existing `audit_event` CHECK constraint.

### 17.5 Service contracts

```python
class PolicyRetriever(Protocol):
    def search(self, query: str, *, top_k: int = 5) -> list[PolicyHit]: ...

class EvidenceCollector(Protocol):
    async def collect(self, application_id: str) -> EvidenceSnapshot: ...

class GuardrailEngine(Protocol):
    def validate(self, draft: ReviewDraft, context: ReviewContext) -> GuardrailReport: ...

class FinGuardReviewer(Protocol):
    async def review(self, application_id: str, idempotency_key: str) -> ReviewResult: ...
```

`ReviewDraft` is schema-validated and contains only allowlisted finding types, evidence references, citations, and recommendation values. Free-form provider output cannot be persisted directly.

### 17.6 API contracts

- `POST /finguard/reviews/{application_id}`
  - accepts `Idempotency-Key`;
  - snapshots evidence, retrieves policy, runs deterministic checks, optionally drafts bounded explanations, runs guardrails, persists findings/audit;
  - always ends at `awaiting_approval` unless execution fails.
- `GET /finguard/reviews/{review_run_id}`
  - returns findings, evidence references, policy citations, guardrail report, latency, tokens, cost, status, and approval.
- `POST /finguard/reviews/{review_run_id}/decision`
  - body: reviewer ID, `approve|reject|request_information`, and required notes;
  - rejects stale evidence checksums and non-awaiting runs with `409`.
- `GET /finguard/reviews/{review_run_id}/audit`
  - returns the ordered audit chain plus `chain_valid`.
- `GET /finguard/evaluations/latest`
  - returns the last checked-in evaluation summary artifact.

### 17.7 Policy corpus

Create a small synthetic, clearly labeled portfolio policy corpus covering:

- identity and document completeness;
- consent and recording requirements;
- age and eligibility boundaries;
- income and employment evidence;
- bureau and delinquency review;
- fraud and mismatch escalation;
- manual-review and adverse-outcome explanation;
- human approval and audit retention.

Every document includes version, effective dates, jurisdiction, source label, and section identifiers. No corpus text may be represented as an actual Poonawalla policy.

### 17.8 Hallucination and abuse guardrails

- strict Pydantic/JSON schema with `extra="forbid"`;
- recommendation and finding allowlists;
- evidence-reference existence check;
- minimum retrieval-score threshold;
- exact citation-to-retrieved-chunk verification;
- number consistency: age, income, bureau score, risk score, and policy thresholds must match the evidence/policy snapshot;
- secret/identifier redaction before provider calls and logs;
- prompt-injection detection in transcript and uploaded text; retrieved text is treated as data, never instructions;
- unsupported findings removed and the run forced to `manual_review`;
- provider timeout/invalid JSON/unavailable model falls back to deterministic review;
- no offer generation or database mutation tools exposed to the agent.

### 17.9 Evaluation dataset

Create exactly 75 deterministic cases:

- 15 complete/consistent KYC cases;
- 15 missing or inconsistent evidence cases;
- 15 policy-boundary and risk cases;
- 10 hallucination, unsupported-citation, and prompt-injection cases;
- 10 provider timeout, invalid output, retrieval miss, and database failure cases;
- 10 human approval, stale-checksum, idempotency, and audit-chain cases.

Each case records:

- synthetic input/evidence fixture;
- expected finding types and severities;
- expected recommendation;
- expected approval requirement;
- required and forbidden citations;
- injected failure, if any;
- maximum deterministic latency budget;
- expected provider-call count.

Metrics:

- exact recommendation accuracy;
- finding precision/recall/F1;
- citation validity rate;
- approval-gate compliance;
- guardrail block rate for adversarial cases;
- fallback success rate;
- p50/p95/max latency;
- input/output tokens and estimated cost;
- test pass rate by category and failure mode.

Acceptance thresholds:

- 75/75 cases execute repeatably;
- recommendation accuracy at least 95%;
- approval-gate compliance 100%;
- citation validity 100%;
- adversarial unsafe-output block rate 100%;
- deterministic fallback success at least 95%;
- no unredacted synthetic identifier in provider payload artifacts;
- evaluation report includes failed-case details rather than hiding them.

### 17.10 Files and implementation phases

1. Schema and policy corpus
   - `src/models/migrate_finguard.py`
   - `data/finguard_policies/*.json`
   - schema-verification tests
2. Retrieval, evidence, agent, and guardrails
   - `src/services/finguard/policy_retriever.py`
   - `src/services/finguard/evidence.py`
   - `src/services/finguard/reviewer.py`
   - `src/services/finguard/guardrails.py`
   - `src/services/finguard/audit_chain.py`
3. API and reviewer UI
   - `src/api/routes/finguard.py`
   - router registration in `src/api/main.py`
   - reviewer panel in `static/index.html`
4. Evaluation pack and evidence
   - `evaluations/finguard_cases.json`
   - `scripts/run_finguard_evals.py`
   - `artifacts/finguard_eval_report.json`
   - `artifacts/finguard_eval_report.md`
5. Verification and documentation
   - unit/API/failure tests;
   - update `README.md`, `.env.example`, and `docs/`;
   - run `scripts/verify.ps1`.

### 17.11 Phase 12 acceptance criteria

- Existing onboarding and offer flows remain backward compatible.
- Database migration is idempotent and schema verification checks every FinGuard table/index.
- Review creation is idempotent and never auto-approves.
- Named approval is checksum-bound and fully audited.
- Audit-chain verification detects tampering.
- All findings are evidence-backed and citation-valid.
- The 75-case artifact is generated from real code paths.
- Existing tests plus new FinGuard tests pass.
- No existing user-owned submission deck changes are modified or reverted.

- The plan intentionally optimizes for **traceability and defensibility**, not just feature count.
- If time gets squeezed, cut advanced polish before cutting auditability, decision explanations, or secure session handling.
- Do not allow any model output to bypass deterministic policy rules.
