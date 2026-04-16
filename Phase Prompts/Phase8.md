# Phase 8 — Repository Completeness

You are the executor in a two-model orchestration system. Your job is to implement the 3 workstreams below. Read `GAP_FIX.md` for full context on why each fix exists.

**Reference files you MUST read before writing any code:**
- `GAP_FIX.md` (the full gap closure plan)
- `PROBLEM_STATEMENT.txt` (PS3 requirements)
- `src/models/schema.sql` (current schema — already extended in Phase 7)
- `src/api/routes/application.py` (assessment flow — you'll modify bureau loading)
- `src/api/routes/session.py` (session routes — you'll add video upload)
- `src/api/main.py` (router mounting)
- `src/services/bureau.py` (current synthetic-only bureau — you'll add adapter)
- `src/services/audit.py` (audit event emission)
- `src/config/settings.py` (settings)
- `static/index.html` (frontend — you'll add video recording)
- `src/api/routes/form.py` (form routes from Phase 7 — reference for patterns)

---

## Workstream 5: Video Recording Persistence (PS3 §2.1.2, §2.1.9)

### Problem
PS3 says "Stores video recordings" but we only store audio. The face capture feature opens a webcam but only grabs a single JPEG frame — no continuous video recording.

### Backend: `src/api/routes/video.py` (NEW)

Create a new FastAPI router:

**POST `/session/video/upload`**
- Accept multipart form upload: `session_id` (form field) + `video` (file)
- Validate session_id exists in `onboarding_session`
- Save video to `data/artifacts/video/{session_id}-{uuid}.{ext}`
  - Create `data/artifacts/video/` directory if needed
  - Determine extension from content type (video/webm → .webm, video/mp4 → .mp4, default .webm)
- Compute SHA-256 checksum of the file
- Find the application_id for this session (may be None if not yet created)
- Insert into `artifact` table:
  - `artifact_type = 'video_recording'`
  - `storage_uri = 'local://artifacts/video/{filename}'`
  - `mime_type` from upload
  - `retention_class = 'audit_90d'`
  - `checksum` = SHA-256 hex
- Emit `video_uploaded` audit event with payload: `{session_id, artifact_id, file_size, mime_type, duration_hint}`
- Return: `{artifact_id, storage_uri, checksum, status: "stored"}`

**Follow the exact same patterns as the audio upload in `session.py`** — look at how `/session/audio/upload` works and mirror it.

### Frontend: Changes to `static/index.html`

Add video recording capability alongside the existing face capture:

1. **New state fields:**
   - `videoRecorder: null` — MediaRecorder instance
   - `videoChunks: []` — recorded chunks
   - `videoBlob: null` — final blob
   - `videoRecording: false` — recording state flag

2. **New buttons** (add near the existing "Capture Face Frame" button):
   - "Start Video Recording" — starts MediaRecorder on the webcam stream (reuse `state.camStream` if already open from face capture, otherwise open new)
   - "Stop & Upload Video" — stops recording, assembles blob, POSTs to `/session/video/upload`

3. **Recording flow:**
   ```javascript
   async function startVideoRecording() {
     if (!state.camStream) {
       state.camStream = await navigator.mediaDevices.getUserMedia({ video: true, audio: true });
       // show preview in localCamPreview
     }
     const mimeType = MediaRecorder.isTypeSupported('video/webm;codecs=vp9,opus') 
       ? 'video/webm;codecs=vp9,opus' 
       : 'video/webm';
     state.videoChunks = [];
     state.videoRecorder = new MediaRecorder(state.camStream, { mimeType });
     state.videoRecorder.ondataavailable = e => { if (e.data.size > 0) state.videoChunks.push(e.data); };
     state.videoRecorder.start(1000); // 1s timeslice
     state.videoRecording = true;
     // Update button states
   }

   async function stopVideoAndUpload() {
     state.videoRecorder.stop();
     state.videoRecording = false;
     // Wait for final data
     await new Promise(resolve => { state.videoRecorder.onstop = resolve; });
     state.videoBlob = new Blob(state.videoChunks, { type: state.videoRecorder.mimeType });
     
     const formData = new FormData();
     formData.append('session_id', state.sessionId);
     formData.append('video', state.videoBlob, `session-video.webm`);
     const resp = await fetch('/session/video/upload', { method: 'POST', body: formData });
     const result = await resp.json();
     // Show success/error status
   }
   ```

4. **UI placement:** Put the video buttons in the same section as the face capture and mic recording buttons. Show webcam preview while recording.

### Wire into main.py:
- `from src.api.routes import video`
- `app.include_router(video.router)`

---

## Workstream 6: Bureau Ingestion Adapter (PS3 §2.1.6, §4.1)

### Problem
`assessment/run` only calls `generate_synthetic_bureau_profile()`. It never consumes a provided bureau record. PS3 §2.1.6 says "Internal bureau data (historical loan performance)" and §4.1 lists "Internal bureau records" as input data.

### Bureau Adapter: Modify `src/services/bureau.py`

Add a new function:

```python
def load_bureau_profile(
    application_id: str,
    customer_ref: str | None = None,
    mode: str = "synthetic",
    provided_data: dict | None = None,
) -> BureauProfile:
```

**Three-tier precedence:**

1. **`mode="provided"`** + `provided_data` is not None:
   - Validate and construct BureauProfile from the provided dict
   - Set `bureau_payload_json.source = "provided"`
   - Required fields: `bureau_score`, `delinquency_count`, `active_loan_count`, `historical_defaults`, `bureau_vintage_months`
   - Derive `synthetic_profile_tier` from bureau_score:
     - < 550 → stressed
     - < 650 → near_prime  
     - < 700 → new_to_credit
     - < 750 → prime (incorrect label but keeps existing tier names)
     - Actually use this mapping: 300-549 stressed, 550-649 near_prime, 650-724 new_to_credit, 725-900 prime
     - Also handle thin_file if bureau_vintage_months < 6

2. **`mode="fixture"`** + `customer_ref` is not None:
   - Load from `data/bureau_fixtures.json` — a JSON file containing pre-built bureau profiles keyed by `customer_ref`
   - Set `bureau_payload_json.source = "fixture"`
   - If customer_ref not found in fixtures, fall through to synthetic

3. **`mode="synthetic"` (default):**
   - Call existing `generate_synthetic_bureau_profile()`
   - Set `bureau_payload_json.source = "synthetic"`

### Bureau Fixtures: `data/bureau_fixtures.json` (NEW)

Create a fixture file with 5-6 sample bureau profiles covering different tiers:

```json
{
  "CUST-PRIME-001": {
    "bureau_score": 782,
    "delinquency_count": 0,
    "active_loan_count": 2,
    "historical_defaults": 0,
    "bureau_vintage_months": 84
  },
  "CUST-STRESSED-001": {
    "bureau_score": 485,
    "delinquency_count": 3,
    "active_loan_count": 4,
    "historical_defaults": 2,
    "bureau_vintage_months": 36
  },
  "CUST-THIN-001": {
    "bureau_score": 650,
    "delinquency_count": 0,
    "active_loan_count": 0,
    "historical_defaults": 0,
    "bureau_vintage_months": 3
  },
  "CUST-NEARPRIME-001": {
    "bureau_score": 620,
    "delinquency_count": 1,
    "active_loan_count": 3,
    "historical_defaults": 0,
    "bureau_vintage_months": 48
  },
  "CUST-NEWCREDIT-001": {
    "bureau_score": 680,
    "delinquency_count": 0,
    "active_loan_count": 1,
    "historical_defaults": 0,
    "bureau_vintage_months": 12
  }
}
```

### Changes to `src/api/routes/application.py`

1. Extend `BureauRequest` model:
```python
class BureauRequest(BaseModel):
    mode: str = "synthetic"  # "synthetic" | "fixture" | "provided"
    customer_ref: str | None = None
    provided_data: dict | None = None
```

2. Remove the validation that rejects non-synthetic modes:
```python
# REMOVE THIS:
if payload.bureau_request.mode.strip().lower() != "synthetic":
    raise api_error(400, "invalid_request", "Only synthetic bureau mode is supported.")
```

3. Replace `generate_synthetic_bureau_profile()` call with `load_bureau_profile()`:
```python
from src.services.bureau import load_bureau_profile

bureau_profile = load_bureau_profile(
    application_id=payload.application_id,
    customer_ref=payload.bureau_request.customer_ref,
    mode=payload.bureau_request.mode,
    provided_data=payload.bureau_request.provided_data,
)
```

4. Include bureau source in the `bureau_profile_loaded` audit event payload:
```python
"bureau_source": bureau_payload.get("bureau_payload_json", {}).get("source", "synthetic") if isinstance(bureau_payload.get("bureau_payload_json"), dict) else "synthetic",
```

### Changes to `src/api/routes/form.py`

In the form data endpoint, include bureau source in `evidence_panel.bureau_summary`:
```python
"source": bureau_payload.get("source", "synthetic")  # should show "provided", "fixture", or "synthetic"
```
(Check if this is already handled — if the bureau_payload_json already contains source, just make sure it flows through to the form.)

---

## Workstream 7: Form Lifecycle Polish

### PDF Generation: `src/services/form_pdf.py` (NEW)

Create a simple PDF generator for the application form. Use `reportlab` (add to requirements.txt).

```python
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas

def generate_application_pdf(form_data: dict, output_path: str) -> str:
    """Generate a printable PDF of the loan application form."""
```

Generate a clean, professional PDF with:
- Header: "Poonawalla Fincorp — Loan Application Form"
- Application ID, Session ID, Date
- Section 1: Personal Details (name, age, contact)
- Section 2: Employment & Income
- Section 3: Loan Request (purpose, amount, tenure)
- Section 4: Consent Record (status, text, timestamp)
- Section 5: Assessment Summary (decision, risk band, bureau score)
- Section 6: Offer Summary (if offers exist — amount range, tenure, APR, EMI)
- Footer: "Auto-generated from video call onboarding session. Alternate data and evidence available in digital dashboard."

### Backend endpoint: Add to `src/api/routes/form.py`

**GET `/session/{session_id}/form/pdf`**
- Fetch form data (reuse the same data-fetching logic from `/form/data`)
- Generate PDF to a temp file
- Store as artifact: `artifact_type='application_form_pdf'`
- Return the PDF as a `FileResponse` with `Content-Disposition: attachment`

### Frontend: Add to `static/form.html`

- Add "Download PDF" button in the form header
- Clicking it opens `/session/{id}/form/pdf` (browser will download the file)

### Email form copy: Add to `src/api/routes/form.py`

**POST `/session/{session_id}/form/email`**
- Body: `{ "recipient_email": "customer@example.com" }` (optional — falls back to customer_email from campaign_link)
- Generate the PDF
- Use the same Resend delivery from `campaign_delivery.py` but with the PDF attached
- If RESEND_API_KEY not configured, return graceful skip
- Emit audit event

Note: Resend supports attachments via base64-encoded content in the API payload. Include the PDF as an attachment.

### Frontend: Add to `static/form.html`

- Add "Email Copy to Customer" button
- Prompts for email (pre-filled from form data if available)
- Calls POST `/form/email`

### Requirements
- Add `reportlab>=4.0` to `requirements.txt`

---

## Acceptance Criteria

1. `python -m compileall src/` passes with zero errors
2. App boots cleanly — no import errors
3. `POST /session/video/upload` stores video file and creates artifact row
4. Video recording works from frontend (start, stop, upload)
5. `POST /assessment/run` with `bureau_request.mode="fixture"` + `customer_ref="CUST-PRIME-001"` uses fixture data
6. `POST /assessment/run` with `bureau_request.mode="provided"` + `provided_data={...}` uses provided data
7. Bureau source ("provided"/"fixture"/"synthetic") appears in form evidence panel
8. `GET /session/{id}/form/pdf` returns a downloadable PDF
9. `POST /session/{id}/form/email` attempts email with PDF attachment (graceful skip without API key)
10. `POST /admin/seed-demo` still works
11. `data/bureau_fixtures.json` exists with 5+ sample profiles

## Self-Review Checklist

- [ ] No circular imports
- [ ] All new routes registered in main.py
- [ ] Video upload follows same artifact pattern as audio upload in session.py
- [ ] Bureau adapter is backward-compatible (mode="synthetic" is still default)
- [ ] PDF generation doesn't crash on missing optional fields (handle None gracefully)
- [ ] form.html PDF/email buttons work without JavaScript errors
- [ ] Requirements.txt updated with reportlab
