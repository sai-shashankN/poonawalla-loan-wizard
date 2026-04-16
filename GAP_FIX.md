# GAP_FIX.md - Post-Audit Requirement Closure Plan

## Review Outcome
The first version of this plan identified real gaps, but it also had three problems:

1. It mixed true PS3 requirements with optional demo embellishments.
2. It skipped prerequisite schema and audit changes needed to support the proposed fixes.
3. It overstated a few approaches that would be hard to defend to a lending-domain judge.

This version is the corrected plan. It is grounded in the actual codebase as of 2026-04-14.

---

## What Is Already Implemented And Should Not Be Rebuilt

These requirements are already materially satisfied in code and should be reused, not re-solved:

- `Sec. 2.1.1` secure-link session bootstrap exists via `POST /admin/generate-link` and `POST /session/start`
- `Sec. 2.1.2` geo-location, IP, device, timestamp, network, and session metadata capture exists
- `Sec. 2.1.3` STT transcript capture and extraction of employment, income, loan purpose, and consent exist
- `Sec. 2.1.4` CV-based age estimation exists
- `Sec. 2.1.7` LLM normalization and persona classification exists, with deterministic-rule boundaries
- `Sec. 2.1.8` offer generation already outputs all 4 required offer components:
  - eligible amount range(s)
  - tenure option(s)
  - interest rate range(s)
  - EMI structure(s)
- `Sec. 2.1.9` central storage already covers transcripts, geo-data, decisions, offers, and audit events; the remaining repository gap is video recording persistence plus new artifacts introduced by the fixes below
- `Sec. 4.3` output data is already mostly present via existing summary/assessment APIs:
  - personalized offers
  - eligibility status
  - decision explanations
  - audit logs and consent records

Important correction: `Sec. 2.1.8` is not a gap. The current `offer_generator.py` already computes the required offer outputs. New work should reuse those outputs in the UI and audit trail instead of inventing a second offer pipeline.

---

## Requirement-By-Requirement Cross-Reference

| PS3 ref | Requirement | Codebase status | Gap to close |
|---|---|---|---|
| `Sec. 2.1.1` | Secure link shared by campaign channels and controlled video-call start | Partially implemented | Link issuance exists, but live delivery to a recipient does not |
| `Sec. 2.1.2` | Live video/audio, geo, device/IP/timestamp metadata capture | Partially implemented | Audio + metadata exist; video recording is not persisted as an artifact |
| `Sec. 2.1.3` | STT + extracted employment/income/purpose + explicit verbal consent with auditable trail | Partially implemented | Consent evidence exists, but prompt-versioning, decline handling, and form confirmation are weak |
| `Sec. 2.1.4` | CV-based age estimation as validation signal | Implemented | No blocking gap |
| `Sec. 2.1.5` | Auto-fill application form and alternate data generation | Not satisfied | Extracted data is shown in dashboard form, not an editable application form; alternate data is not explicitly modeled or surfaced |
| `Sec. 2.1.6` | Internal bureau + policy rules + propensity and risk scores from ML models | Partially implemented | Policy rules exist, bureau is synthetic-first today, and ML models do not yet exist |
| `Sec. 2.1.7` | LLM interprets conversational context and outputs structured intelligence without overriding rules | Implemented | No blocking gap |
| `Sec. 2.1.8` | Generate offer content: amount, tenure, rates, EMI | Implemented | No blocking gap |
| `Sec. 2.1.9` | Central logging and audit repository for recordings, transcripts, geo, decisions, offers | Partially implemented | Missing persisted video recording and new auditable artifacts for form/delivery |
| `Sec. 3.1` | Seamless end-to-end digitisation | Partially implemented | Missing editable application form and outbound campaign delivery |
| `Sec. 3.2` | Accuracy and compliance | Partially implemented | Consent trail must become stronger and more reviewable |
| `Sec. 3.3` | Fraud mitigation | Implemented but under-presented | Signals exist; alternate-data presentation should make them legible to judges |
| `Sec. 3.4` | Intelligence and personalization | Partially implemented | LLM exists; ML layer still missing |
| `Sec. 3.5` | High concurrency and low-latency real-time decisioning | Weakly supported | Current synchronous batch flow needs progressive processing/status, async boundaries, and honest architecture framing |
| `Sec. 4.1` | Input data: live video, audio, geo, verbal responses, internal bureau, policy config | Partially implemented | Live video recording persistence and real bureau-input consumption remain weak |
| `Sec. 4.2` | Intermediate data: STT, age estimation, risk/propensity, LLM classification | Partially implemented | STT/CV/LLM exist; ML risk/propensity is still deterministic today |
| `Sec. 4.3` | Output data: offers, eligibility, explanations, audit/consent | Implemented with minor hardening | Offer, decision, and audit outputs exist; consent evidence and form artifacts need strengthening |

---

## Corrections To The Previous Gap Plan

### 1. Auto-fill form was specified too loosely

The prior plan incorrectly treated risk outputs and offer outputs as editable form fields. A judge will expect an application form, not a dashboard disguised as a form.

Correct interpretation of `Sec. 2.1.5`:

- The editable form should contain customer/application fields only.
- Model outputs, confidence scores, alternate data, fraud indicators, and offers should appear in a separate evidence/assessment section.
- If a field is not actually extracted, it must stay blank or come from known campaign metadata. Do not hallucinate.

Minimum prefillable application fields:

- customer name if available from campaign metadata
- customer email/mobile if available from campaign metadata
- declared age
- employment type
- employer name
- monthly income declared
- loan purpose
- requested amount
- requested tenure
- consent status, consent statement, consent timestamp

Derived but non-editable evidence fields:

- CV estimated age and confidence
- geo/device/session signals
- STT field confidences
- LLM persona and confidence indicators
- fraud flags
- bureau profile summary
- decision status and generated offers

### 2. "Alternate data" needs a tighter fintech interpretation

The previous plan was directionally right but too broad.

Defensible hackathon interpretation:

- alternate data = non-bureau, non-form signals derived from the live session and customer device context
- these signals support fraud detection, confidence scoring, ML features, and manual-review routing
- they should be shown as derived signals, not as if they are traditional KYC fields

Good alternate-data candidates for this build:

- geo consistency and geo accuracy
- device/network integrity
- speech-confidence stability
- response latency between prompt and answer
- session duration and completion behavior
- age-consistency delta between declared age and CV age
- field completeness / manual-correction count

Bad framing:

- calling any arbitrary dashboard metric "alternate data" without showing how it informs decisioning

### 3. Resend + n8n should not be the critical path

For a hackathon demo, direct backend-to-Resend delivery is more reliable and easier to explain.

Risks with making `n8n` mandatory:

- one more moving part to fail live
- harder status reconciliation back into the app database
- more local setup and secret management
- no real product benefit for a single transactional email flow

Correct plan:

- implement direct Resend integration in backend first
- keep `n8n` optional as a stretch demo for orchestration screenshots or future multichannel fan-out

### 4. Google Drive should not be the primary video repository

For `Sec. 2.1.9`, a central repository means "stored and queryable with audit trace", not necessarily "uploaded to third-party cloud storage."

Risks with making Google Drive primary:

- auth/service-account setup overhead
- external dependency during demo
- failure handling and access control become harder than needed

Correct plan:

- persist video locally as a first-class `artifact`
- optionally mirror to cloud storage later if time remains

### 5. WebSocket status alone is not "real-time decisioning"

A pure progress bar is acceptable only if we present it honestly as progressive processing status, not as true streaming underwriting.

Defensible hackathon claim:

- near-real-time orchestration
- progressive capture and status feedback
- reduced perceived latency before assessment submission

Not defensible unless actually implemented:

- true streaming STT-driven underwriting
- continuous real-time offer recalculation while user speaks

### 6. Logistic regression alone is too weak for "ML models"

For `Sec. 2.1.6`, judges will likely expect more than a single linear model trained on synthetic labels.

Defensible hackathon ML plan:

- separate `risk model` and `propensity model`
- tree-based primary model for each task
- logistic regression baseline kept only for benchmarking/explainability comparison
- deterministic policy engine remains final authority

Recommended model choice with low dependency risk:

- `HistGradientBoostingClassifier` primary
- `LogisticRegression` baseline
- probability calibration if feasible

### 7. The previous plan missed required schema/event changes

Several proposed fixes cannot land cleanly without database and audit taxonomy updates first.

Must-add schema/event support:

- `campaign_link`: recipient contact details and delivery status fields
- `customer_application`: form lifecycle fields beyond raw extraction review
- `artifact.artifact_type`: support `video_recording`, `application_form_pdf`, `campaign_email`
- `audit_event.event_type`: support delivery, form, and correction lifecycle events

### 8. Synthetic bureau fallback should not be mistaken for bureau ingestion

The current code does not consume an external or provided bureau record. It generates a synthetic one in-process.

That is acceptable as a fallback for a hackathon, but it is still a requirement gap against `Sec. 2.1.6` and `Sec. 4.1` unless we add a real data-ingestion path.

Correct plan:

- add a bureau adapter that can load a bureau record from fixture file, database row, or request payload keyed by `customer_ref`
- keep synthetic generation only as fallback when no bureau input is available
- persist and display the bureau source as `provided` vs `synthetic`

---

## Required Fix Workstreams

## Workstream 0 - Foundation Schema And Audit Migration

This must happen before feature work.

### Current weakness

The database schema cannot cleanly represent several planned actions:

- delivered campaign links
- recipient email/name
- application form confirmation lifecycle
- field correction audit events
- persisted video artifacts separate from audio recordings
- form PDF/email artifacts

### Fix

Add a migration that extends:

- `campaign_link`
  - `customer_name`
  - `customer_email`
  - `delivered_at`
  - `delivery_ref`
  - status values including `delivered`
- `customer_application`
  - form lifecycle states such as `draft`, `confirmed`, `submitted`
  - `confirmed_at`
  - `submitted_at`
- `artifact.artifact_type`
  - `video_recording`
  - `application_form_pdf`
  - `campaign_email`
- `audit_event.event_type`
  - `link_delivery_requested`
  - `link_delivered`
  - `link_delivery_failed`
  - `form_opened`
  - `field_corrected`
  - `form_confirmed`
  - `application_submitted`
  - `video_uploaded`

### Acceptance criteria

- app boots cleanly on migrated schema
- old seeded/demo flows still work
- new events and artifacts can be inserted without enum/check failures

---

## Workstream 1 - Auto-Fill Application Form (`Sec. 2.1.5`)

### Current weakness

The system extracts data into `customer_application` but only exposes it through the review dashboard. That does not satisfy "auto-fills application forms."

### Correct fix

Build a real application-form experience at `/session/{session_id}/application-form` or equivalent:

- pre-populate editable customer/application fields from:
  - `customer_application`
  - known campaign metadata
  - safe LLM-normalized fields already persisted
- visibly mark which fields were auto-filled vs manually corrected
- store manual corrections with before/after values and actor
- require explicit customer/agent confirmation before application submission

Do not place offers, risk band, or STT confidence inside the editable form body. Show them in a separate evidence panel.

### Minimum UX scope

- editable form page
- auto-filled badges or source tags
- confirm button
- submit button
- audit log of corrections

### Optional stretch, not core

- printable PDF export
- emailing the PDF copy to the customer

### Acceptance criteria

- a judge can open a session-specific form and see extracted values already populated
- at least one field can be corrected and the correction is persisted
- the correction creates an auditable event with before/after values
- form confirmation and submission change application lifecycle state

### Files likely impacted

- `src/api/routes/form.py` new
- `static/form.html` new
- `src/api/main.py`
- schema + migration files

---

## Workstream 2 - Alternate Data Layer (`Sec. 2.1.5`)

### Current weakness

Alternate data exists implicitly in fraud/session signals, but it is not explicitly labeled, structured, or shown as part of the underwriting story.

### Correct fix

Create an explicit derived-signal section that groups non-traditional signals used by the system:

- geo accuracy / geo mismatch
- device risk
- response-latency metrics
- confidence variance across transcript segments
- session duration / completion quality
- age-delta between declared and CV estimate
- manual-correction count / completeness score

Each alternate-data item must show:

- source
- value
- confidence if applicable
- whether it feeds fraud rules, manual review, ML features, or display only

### Important constraint

Alternate data should influence:

- fraud/manual-review routing
- ML features
- explanation layer

It should not silently override deterministic eligibility rules.

### Acceptance criteria

- application form or review UI has a dedicated "Alternate Data Signals" section
- at least 4 alternate-data features are computed and persisted or derivable
- risk/ML documentation names which features consume them

### Files likely impacted

- `src/services/extraction_utils.py`
- `src/services/fraud_detection.py`
- form/review UI
- ML feature builder

---

## Workstream 3 - Consent Trail Hardening (`Sec. 2.1.3`, `Sec. 3.2`)

### Current weakness

The current consent trail is auditable in a basic sense:

- consent text is stored
- consent timestamp is stored
- `consent_captured` event exists
- transcript segment reference is stored
- event checksum exists

But it is still weak for a compliance-oriented judge because:

- the prompt itself is not audited
- decline/refusal handling is not explicit
- form confirmation is not tied back to consent evidence
- the system can reasonably claim "auditable", but not "tamper-proof"

### Correct fix

Strengthen the trail with:

- `consent_prompted` event at session start or before capture
- prompt/version identifier stored in payload
- explicit `consent_declined` path if customer refuses
- consent evidence card in summary:
  - prompt version
  - consent transcript snippet or transcript segment id
  - consent timestamp
  - event checksum
- optional confirmation event when the prefilled form is confirmed

### Acceptance criteria

- summary page clearly shows where consent came from
- a reviewer can trace consent from prompt -> transcript segment -> persisted event
- refusal path is demonstrable and auditable

### Files likely impacted

- `src/api/routes/session.py`
- `src/api/routes/application.py`
- `docs/audit_events.md`
- schema + migration files

---

## Workstream 4 - Campaign Delivery (`Sec. 2.1.1`, `Sec. 3.1`)

### Current weakness

Links are generated but not actually delivered to a recipient.

### Correct fix

Implement direct email delivery with Resend in backend:

- extend admin link-generation payload to include:
  - `customer_name`
  - `customer_email`
- generate secure link
- send transactional email directly through Resend
- persist delivery status and provider message id
- emit audit events for requested/success/failure

### What not to do first

- do not make `n8n` mandatory
- do not attempt SMS and WhatsApp live integrations unless time remains

For hackathon coverage, one live outbound channel is sufficient if the architecture clearly supports others.

### Acceptance criteria

- admin can generate and deliver an email in one action
- `campaign_link` row records recipient and delivery status
- audit trail shows delivery attempt and result
- email contains the secure onboarding URL and can launch the existing session flow

### Files likely impacted

- `src/api/routes/admin.py`
- `src/services/campaign_delivery.py` new
- `src/config/settings.py`
- optionally `n8n/` only as stretch

---

## Workstream 5 - Video Recording Repository (`Sec. 2.1.2`, `Sec. 2.1.9`)

### Current weakness

The app captures audio and single-frame CV evidence, but does not persist a video recording artifact.

### Correct fix

Persist browser-recorded video as a first-class artifact:

- capture video with `MediaRecorder`
- upload to backend
- store under local artifact storage first
- register an `artifact` row with `artifact_type='video_recording'`
- emit `video_uploaded` and `artifact_created`

Optional only after local persistence works:

- mirror to cloud storage

### Acceptance criteria

- a complete demo session produces a video artifact row
- application summary can show the video artifact URI and metadata
- the central repository now contains transcript, geo, decisions, offers, and video

### Files likely impacted

- `src/api/routes/video.py` new
- `static/index.html`
- `src/api/main.py`
- schema + migration files

---

## Workstream 6 - Bureau Ingestion Adapter (`Sec. 2.1.6`, `Sec. 4.1`)

### Current weakness

`assessment/run` still calls `generate_synthetic_bureau_profile(...)` directly. That means the system is not actually consuming a provided bureau record today.

### Correct fix

Add a bureau-input adapter with the following precedence:

1. provided bureau record by `customer_ref` or explicit input payload
2. local fixture/file-backed bureau dataset for demo repeatability
3. synthetic fallback only when nothing else is available

The adapter should also stamp the bureau source into persisted output so the judge can see whether the assessment ran on a supplied profile or synthetic fallback.

### Acceptance criteria

- assessment can run against at least one non-synthetic bureau record
- persisted bureau profile clearly marks source type
- synthetic generation remains available as fallback, not the only path

### Files likely impacted

- `src/services/bureau.py`
- `src/api/routes/application.py`
- demo fixture data or local sample dataset

---

## Workstream 7 - ML Risk And Propensity Models (`Sec. 2.1.6`, `Sec. 3.4`)

### Current weakness

Current risk and propensity scores are deterministic formulas, not ML.

### Correct fix

Add two explicit ML models:

- `risk_model`: predicts probability of delinquency/default risk
- `propensity_model`: predicts probability of offer acceptance

Recommended hackathon approach:

- synthetic training set generated from bureau tiers, application fields, alternate-data signals, and offer terms
- primary model: `HistGradientBoostingClassifier`
- baseline model: `LogisticRegression`
- store offline metrics and feature list in `models/` or `docs/`
- inference returns calibrated probabilities where feasible

### Hard rule

ML informs scoring and personalization only.
Deterministic policy rules still decide:

- ineligible hard stops
- manual review routing
- policy bounds for amount, tenure, and APR

### Acceptance criteria

- codebase contains separate trained artifacts or repeatable training scripts for both models
- assessment response exposes ML-backed `risk_score` and `propensity_score`
- documentation explains that ML does not override deterministic rules
- there is at least one offline evaluation artifact or printed metric summary

### Files likely impacted

- `scripts/generate_training_data.py` new
- `scripts/train_ml_models.py` new
- `src/services/ml_scoring.py` new
- `src/services/risk_scoring.py`
- `requirements.txt`

---

## Workstream 8 - Progressive Processing And Latency Story (`Sec. 3.5`)

### Current weakness

The pipeline is still basically upload-then-process. That is functional, but weak against a requirement that explicitly mentions real-time and low latency.

### Correct fix

Implement progressive processing status, not fake streaming claims:

- move heavy steps into an async job boundary or background task sequence
- push stage updates to UI via WebSocket or SSE:
  - recording received
  - transcript complete
  - extraction complete
  - CV complete
  - LLM complete
  - assessment complete
  - offers ready
- make review screen refresh-free once processing begins

Also strengthen the concurrency story in a hackathon-safe way:

- keep APIs stateless at request level
- isolate heavy provider calls behind async stages
- preserve provider fallback and timeout handling
- add a small concurrent-session smoke script or documented manual demo showing at least two sessions can progress independently

If time permits, add chunked audio upload or partial STT later. That is stretch.

### Honest demo framing

Allowed claim:

- near-real-time progress updates and low-latency orchestration

Avoid claiming:

- true streaming underwriting

### Acceptance criteria

- UI receives progress updates without manual refresh
- backend stages are observable in order
- demo can show that the user sees processing progress instead of a dead wait
- there is at least one lightweight concurrency proof point in docs or scripts

### Files likely impacted

- `src/api/routes/websocket.py` or SSE equivalent new
- `static/index.html`
- async processing helpers
- optional `scripts/` smoke test helper

---

## Policy Coverage Review

The current policy configuration is not the main gap.

Already covered in policy/rule logic:

- age min/max
- income floor
- eligible purpose allowlist
- bureau minimum
- historical default exclusion
- delinquency/manual review threshold
- amount caps
- tenure restrictions by risk band
- APR bands by risk band
- manual review rules for age mismatch, low confidence, geo gaps, and red flags

Conclusion:

- do not expand the rule engine unless a new PS3-visible requirement needs it
- the missing value is better evidence presentation and ML augmentation, not more policy complexity

---

## Scope Creep To Flag, Not Prioritize

These are useful, but they are not core PS3 closure items:

- `n8n` as mandatory email orchestration
- Google Drive as primary video store
- SMS and WhatsApp live delivery integrations
- customer reply-loop handling on emailed form copy
- full PDF generation if editable form and confirmation already exist
- true streaming STT and live offer recalculation
- production-grade scalability stack, queueing system, or benchmark suite

These can remain stretch items after the core gaps are closed.

---

## Recommended Phase Order

### Phase 7 - Foundation + Visible PS3 Compliance

- schema/audit migration
- editable auto-fill application form
- alternate-data section
- consent-trail hardening
- direct Resend email delivery

### Phase 8 - Repository Completeness

- bureau ingestion adapter
- video recording persistence
- form lifecycle events
- optional PDF artifact if needed for demo polish

### Phase 9 - Intelligence + Latency Story

- ML risk model
- ML propensity model
- progressive processing status channel
- optional stretch integrations (`n8n`, cloud mirroring, partial streaming)

Reason for this order:

- Phase 7 closes the most visible missing PS3 requirements first
- Phase 8 completes repository evidence and the bureau-input story
- Phase 9 improves intelligence and responsiveness without blocking the core demo

---

## Definition Of Done

This gap plan is complete only when all of the following are true:

- a recipient can receive a secure onboarding email and open the journey
- the session produces transcript, geo/device metadata, consent evidence, and video artifact
- the system can assess from a provided bureau record or a clearly marked fallback
- extracted fields appear inside a real editable application form
- corrections and confirmation are auditable
- alternate data is explicitly shown and tied to evaluation
- risk and propensity scores come from actual ML models
- offers continue to come from deterministic policy-constrained generation
- the UI shows progressive processing updates without refresh
- the final summary screen gives a judge a coherent, reviewable underwriting story end to end

---

## References

- `PROBLEM_STATEMENT.txt`
- `src/api/routes/session.py`
- `src/api/routes/application.py`
- `src/services/offer_generator.py`
- `src/services/risk_scoring.py`
- `src/services/rule_engine.py`
- `src/services/audit.py`
- `src/models/schema.sql`
- `src/models/seed_policy_config.sql`
