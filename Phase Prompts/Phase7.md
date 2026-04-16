# Phase 7 — Foundation + Visible PS3 Compliance

You are the executor in a two-model orchestration system. Your job is to implement the 5 workstreams below. Read `GAP_FIX.md` for full context on why each fix exists.

**Reference files you MUST read before writing any code:**
- `GAP_FIX.md` (the full gap closure plan — your bible for this phase)
- `PROBLEM_STATEMENT.txt` (the PS3 requirements we're closing gaps against)
- `src/models/schema.sql` (current schema — you'll extend it)
- `src/api/routes/application.py` (extraction + assessment — you'll reference its patterns)
- `src/api/routes/admin.py` (link generation — you'll extend it)
- `src/api/routes/session.py` (session routes — reference for audit patterns)
- `src/api/main.py` (router mounting — you'll add new routers)
- `src/config/settings.py` (settings — you'll add new fields)
- `src/services/audit.py` (audit event emission — you'll use this)
- `src/services/extraction_utils.py` (field extraction — you'll add alternate data computation)
- `src/services/fraud_detection.py` (fraud signals — reference for alternate data)
- `static/index.html` (frontend — you'll add form link + alternate data display)

---

## Workstream 0: Schema & Audit Migration

Extend `src/models/schema.sql` with these changes. SQLite doesn't support ALTER ADD COLUMN in the schema file pattern we use, so modify the CREATE TABLE statements directly (the DB gets recreated on each `POST /admin/reset`).

### campaign_link table — add columns:
```sql
customer_name TEXT,
customer_email TEXT,
delivered_at TEXT,
delivery_ref TEXT,
```
- Add `'delivered'` to the status CHECK constraint: `('issued', 'opened', 'joined', 'expired', 'revoked', 'delivered')`

### customer_application table — add columns:
```sql
form_status TEXT NOT NULL DEFAULT 'draft' CHECK (form_status IN ('draft', 'confirmed', 'submitted')),
confirmed_at TEXT,
submitted_at TEXT,
```

### artifact table — extend artifact_type CHECK:
```sql
CHECK (artifact_type IN ('recording', 'transcript', 'screenshot', 'model_input', 'model_output', 'report', 'video_recording', 'application_form_pdf', 'campaign_email'))
```

### audit_event table — extend event_type CHECK:
Add these new event types to the existing CHECK constraint:
```
'link_delivery_requested',
'link_delivered',
'link_delivery_failed',
'form_opened',
'field_corrected',
'form_confirmed',
'application_submitted',
'video_uploaded',
'consent_prompt_versioned'
```

### extracted_signal table — extend signal_type CHECK:
Add these new signal types:
```
'alternate_geo_accuracy',
'alternate_device_risk',
'alternate_confidence_stability',
'alternate_session_behavior',
'alternate_age_delta',
'alternate_completeness'
```

**Also create a migration helper** at `src/models/migrate_phase7.py`:
- A standalone script that runs `ALTER TABLE` statements to add new columns to an existing database without recreating
- Should be idempotent (check if column exists before adding)
- Used when the user doesn't want to reset their demo data

---

## Workstream 1: Auto-Fill Application Form

### Backend: `src/api/routes/form.py` (NEW)

Create a new FastAPI router with these endpoints:

**GET `/session/{session_id}/form/data`**
- Fetch `customer_application` + `campaign_link` + `llm_classification` + `extracted_signal` + `risk_assessment` + `loan_offer` for this session
- Return structured JSON with two sections:
  ```json
  {
    "editable_fields": {
      "full_name": "...",
      "declared_age": 28,
      "employment_type": "salaried",
      "employer_name": "...",
      "monthly_income_declared": 50000,
      "loan_purpose": "home_renovation",
      "requested_amount": 500000,
      "requested_tenure_months": 36,
      "customer_email": "...",
      "customer_mobile": null,
      "consent_status": "granted",
      "consent_text": "...",
      "consent_timestamp": "..."
    },
    "evidence_panel": {
      "cv_age": { "estimated_age": 29.5, "confidence": 0.85 },
      "stt_confidences": { "income": 0.92, "employment": 0.88, "purpose": 0.75, "consent": 0.95 },
      "llm_classification": { "persona": "stable_salaried", "intent_summary": "...", "red_flags": [] },
      "fraud_flags": [...],
      "bureau_summary": { "score": 745, "tier": "prime", "source": "synthetic" },
      "risk_assessment": { "risk_score": 0.23, "risk_band": "low", "decision_status": "eligible" },
      "offers": [...],
      "alternate_data": [...],
      "geo_device": { "geo_lat": ..., "ip_address": "...", "device_type": "desktop" },
      "consent_evidence": { "prompt_version": "v1", "transcript_segment_id": "...", "timestamp": "...", "checksum": "..." }
    },
    "form_status": "draft",
    "autofill_sources": {
      "full_name": "campaign_metadata",
      "declared_age": "stt_extraction",
      "employment_type": "llm_normalization",
      ...
    }
  }
  ```
- `autofill_sources` tracks WHERE each field value came from (campaign_metadata, stt_extraction, llm_normalization, manual_input, null if blank)
- Emit `form_opened` audit event

**POST `/session/{session_id}/form/correct`**
- Body: `{ "field_name": "employer_name", "old_value": "Infosys Ltd", "new_value": "Infosys Limited" }`
- Validate field_name is in the editable set
- Update `customer_application` with new value
- Emit `field_corrected` audit event with before/after values + actor
- Return updated field + confirmation

**POST `/session/{session_id}/form/confirm`**
- Set `form_status = 'confirmed'`, `confirmed_at = utc_now_iso()`
- Emit `form_confirmed` audit event
- Return confirmation status

**POST `/session/{session_id}/form/submit`**
- Requires `form_status = 'confirmed'`
- Set `form_status = 'submitted'`, `submitted_at = utc_now_iso()`
- Emit `application_submitted` audit event
- Return final status

### Frontend: `static/form.html` (NEW)

Create a standalone HTML page (same vanilla JS pattern as index.html). Accessible via `/static/form.html?session_id={session_id}`.

**Layout — two-column:**
- **Left column (60%)**: Editable application form
  - All editable fields as input/select elements
  - Each field shows a small badge indicating source (STT, LLM, Campaign, Manual)
  - Fields auto-populated from GET `/session/{id}/form/data`
  - "Save Correction" button on each field (calls POST `/form/correct`)
  - "Confirm Application" button at bottom
  - "Submit Application" button (appears after confirm)

- **Right column (40%)**: Evidence panel (read-only)
  - CV age estimation card
  - STT confidence bars
  - LLM persona + red flags
  - Fraud signals
  - Bureau summary
  - Risk assessment + decision
  - Offers with EMI details
  - Alternate data signals section
  - Consent evidence card (prompt version, segment ID, timestamp, checksum)

**Styling:** Match the existing index.html dark theme. Use CSS grid. Clean, professional, bank-form aesthetic.

### Wire into main.py:
- `from src.api.routes import form`
- `app.include_router(form.router)`

### Wire into index.html:
- On the review screen, add a button: "View Application Form"
- Opens `/static/form.html?session_id={session_id}` in a new tab

---

## Workstream 2: Alternate Data Layer

### Backend: `src/services/alternate_data.py` (NEW)

Create a service that computes alternate data signals from existing session/application data:

```python
def compute_alternate_data(
    application: dict,       # from customer_application + onboarding_session join
    transcript_segments: list[dict],
    signals: list[dict],
    bureau_profile: dict | None,
) -> list[dict]:
```

Compute these signals (each returns a dict with `signal_type`, `value_json`, `source`, `confidence`, `description`, `feeds_into`):

1. **alternate_geo_accuracy**: geo_accuracy_meters value + whether it's within acceptable range (< 5000m). `feeds_into: ["fraud_detection", "manual_review"]`

2. **alternate_device_risk**: Composite of VPN detection + automation markers from user_agent + device_type. `feeds_into: ["fraud_detection", "ml_features"]`

3. **alternate_confidence_stability**: Variance/std-dev of STT confidence across transcript segments. High variance = inconsistent quality. `feeds_into: ["manual_review", "ml_features"]`

4. **alternate_session_behavior**: Session duration (started_at to last segment end_ms), segment count, average segment length. `feeds_into: ["ml_features", "display"]`

5. **alternate_age_delta**: |declared_age - estimated_age| and direction. `feeds_into: ["fraud_detection", "manual_review"]`

6. **alternate_completeness**: How many of the 4 required fields (income, employment, purpose, consent) were auto-filled vs manual. Field completeness ratio. `feeds_into: ["ml_features", "display"]`

### Integration points:
- Call `compute_alternate_data()` from the `/session/{id}/form/data` endpoint and include results in `evidence_panel.alternate_data`
- Persist alternate data signals in `extracted_signal` table during extraction (modify `application.py` extract endpoint to call this after extraction)

---

## Workstream 3: Consent Trail Hardening

### Changes to `src/api/routes/session.py`:
- When session starts (or when consent notice is shown), emit `consent_prompt_versioned` audit event with payload:
  ```json
  {
    "prompt_version": "v1-2026-04",
    "prompt_text_hash": "<sha256 of the consent prompt text>",
    "displayed_at": "..."
  }
  ```

### Changes to consent evidence in form:
- The form's evidence panel must show:
  - Consent prompt version
  - Consent transcript segment ID (from evidence_ref)
  - Consent timestamp
  - Audit event checksum
- This is already handled by Workstream 1's evidence panel design — just ensure the data flows through

### Changes to extraction:
- In `application.py` extract endpoint, when consent is captured, include `prompt_version` in the `consent_captured` audit event payload

---

## Workstream 4: Campaign Email Delivery via Resend

### Settings: `src/config/settings.py`
Add:
```python
RESEND_API_KEY: str | None = None
RESEND_FROM_EMAIL: str = "onboarding@example.com"
```

### Service: `src/services/campaign_delivery.py` (NEW)

```python
async def send_campaign_email(
    customer_name: str,
    customer_email: str,
    onboarding_url: str,
    campaign_name: str,
) -> dict:
```

- If `RESEND_API_KEY` is None, return `{"status": "skipped", "reason": "RESEND_API_KEY not configured"}`
- Otherwise, use `httpx` (already in requirements) to POST to `https://api.resend.com/emails`:
  ```json
  {
    "from": settings.RESEND_FROM_EMAIL,
    "to": [customer_email],
    "subject": "Your Poonawalla Fincorp Loan Application Link",
    "html": "<html>... professional email template with onboarding_url ...</html>"
  }
  ```
  Headers: `Authorization: Bearer {RESEND_API_KEY}`, `Content-Type: application/json`
- Return `{"status": "delivered", "message_id": "...", "delivered_at": "..."}`
- On failure: return `{"status": "failed", "error": "..."}`

### Changes to `src/api/routes/admin.py`:

Extend `GenerateLinkRequest`:
```python
customer_name: str | None = None
customer_email: str | None = None
deliver: bool = False
```

Extend `generate_link` endpoint:
- Store `customer_name` and `customer_email` in `campaign_link` row
- If `deliver=True` and `customer_email` is provided:
  - Emit `link_delivery_requested` audit event
  - Call `send_campaign_email()`
  - If success: update `campaign_link.status = 'delivered'`, `delivered_at`, `delivery_ref`; emit `link_delivered`
  - If failure: emit `link_delivery_failed`
- Return delivery status in response

### Requirements:
- Do NOT add resend SDK to requirements.txt — use httpx directly (already a transitive dependency of FastAPI)

---

## Acceptance Criteria (ALL must pass)

1. App boots cleanly with `python -m uvicorn src.api.main:app` — no import errors
2. `POST /admin/reset` recreates DB with new schema — no CHECK constraint failures
3. `POST /admin/seed-demo` still works — existing demo flow unbroken
4. `GET /session/{id}/form/data` returns structured form data with editable fields + evidence panel
5. `POST /session/{id}/form/correct` persists a field correction with audit trail
6. `POST /session/{id}/form/confirm` and `/form/submit` update lifecycle state
7. `form.html` loads and displays auto-filled form with evidence panel
8. Alternate data signals are computed and visible in the form's evidence panel
9. `POST /admin/generate-link` with `deliver=true` + `customer_email` attempts Resend delivery (graceful skip if no API key)
10. Consent evidence card in form shows prompt_version, segment_id, timestamp, checksum
11. All new audit events can be inserted without CHECK constraint failures
12. `python -m compileall src/` passes with zero errors

## Self-Review Checklist

After implementing, verify:
- [ ] No circular imports
- [ ] All new routes registered in main.py
- [ ] Schema CHECK constraints are consistent (no missing enum values)
- [ ] All audit events use existing `emit_event()` pattern from `src/services/audit.py`
- [ ] Form endpoints validate session_id exists before proceeding
- [ ] Resend integration gracefully degrades when API key missing
- [ ] form.html is self-contained (no external JS frameworks, same pattern as index.html)
- [ ] No hardcoded localhost URLs in email templates
