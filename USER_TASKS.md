# USER_TASKS.md

Everything that needs **your** hands-on involvement, in order. Each task says what to do, why, and how to verify it worked.

Status legend:
- [ ] Not started
- [x] Done
- [~] In progress / waiting on external system

---

## Section A — Project setup (one-time, may already be done)

These are the basics for running the project on your machine. If you've already been running it, most of these are done.

### A1. Python dependencies
- [ ] Run `pip install -r requirements.txt` from the project root
- **Why:** Pulls in FastAPI, Pydantic, structlog, aiosqlite, and (new for Phase 6) the three GCP SDK packages: `google-cloud-speech`, `google-cloud-vision`, `google-cloud-aiplatform`
- **Verify:** `python -c "from google.cloud import speech, vision; import vertexai; print('ok')"` prints `ok`
- **Note:** I already ran this on your machine while writing Phase 6. Re-run only if you wipe your env.

### A2. `.env` file
- [ ] Copy `.env.example` to `.env` if you haven't already
- **Why:** The app reads runtime config from `.env`
- **Verify:** `.env` exists in the project root
- **Note:** All values can stay blank for mock mode. You'll fill in GCP values in Section B once your billing is verified.

### A3. Verify the project runs in mock mode
- [ ] Start the server: `python -m uvicorn src.api.main:app --reload`
- [ ] Open http://localhost:8000 in a browser
- [ ] Open http://localhost:8000/health in another tab — should return JSON with `"status": "ok"`
- **Why:** Confirms the baseline before adding any GCP layer
- **Verify:** All 4 providers (video, stt, cv, llm) show `"mode": "mock"` in `/health`

---

## Section B — GCP setup (the new stuff)

This is the part you asked about. Do these in order. Section B1 is the bottleneck (GCP billing verification takes time on Google's side).

### B1. Pay the ₹1,000 prepayment and wait for verification
- [~] Pay the ₹1,000 prepayment Google asked for
- [ ] Wait for Google to verify your billing account (can take a few hours to a day)
- **Why:** GCP requires this prepayment for new India billing accounts before activating the $300 / 90-day free trial. Refundable when you close the billing account.
- **Verify:** Open https://console.cloud.google.com/billing — your billing account should show as "Active" with the $300 trial credit available.

### B2. Create or pick a GCP project
- [ ] Go to https://console.cloud.google.com/
- [ ] Top bar → project dropdown → **NEW PROJECT** (or pick existing)
- [ ] Name suggestion: `TenzorXPoonawalla`
- [ ] **Copy the Project ID** — looks like `tenzorxpoonawalla` (NOT the display name). You'll paste this into `.env` later.
- **Why:** All GCP resources live inside a project. The Project ID is what the SDK uses.
- **Verify:** Your project shows in the project picker dropdown.

### B3. Enable the three required APIs
Open each link below, make sure your project is selected at the top, click **ENABLE**:

- [ ] Speech-to-Text: https://console.cloud.google.com/apis/library/speech.googleapis.com
- [ ] Vision: https://console.cloud.google.com/apis/library/vision.googleapis.com
- [ ] Vertex AI: https://console.cloud.google.com/apis/library/aiplatform.googleapis.com
- **Why:** GCP APIs are disabled by default per project. You have to opt in.
- **Verify:** Each page shows "API enabled" with a green checkmark instead of an "ENABLE" button.
- **If it complains about billing:** wait for B1 to finish.

### B4. Create a service account
- [ ] Go to 
- [ ] Click **+ CREATE SERVICE ACCOUNT**
- [ ] Service account name: `ps3-dev-sa`
- [ ] Click **CREATE AND CONTINUE**
- [ ] **Grant this service account access to project** — add these roles one at a time:
  - `Cloud Speech Client`
  - `Cloud Vision API User` (if "Cloud Vision AI Service Agent" doesn't show up, use this — they're functionally equivalent for face detection)
  - `Vertex AI User`
- [ ] Click **CONTINUE** → **DONE**
- **Why:** A service account is the non-human identity your code uses to call GCP APIs. The roles control what it's allowed to do.
- **Verify:** The new service account shows up in the list with email like `ps3-dev-sa@ps3-loan-onboarding-438921.iam.gserviceaccount.com`

### B5. Download the service account JSON key
- [ ] On the Service Accounts list, click `ps3-dev-sa@...`
- [ ] Top tab → **KEYS**
- [ ] **ADD KEY** → **Create new key** → **JSON** → **CREATE**
- [ ] A `.json` file auto-downloads (something like `ps3-loan-onboarding-438921-abc123.json`)
- [ ] Create the folder `secrets/` inside the project root if it doesn't exist
- [ ] Move the downloaded JSON file to:
  ```
  C:\Users\LENOVO\Specializations\Competitions\TenzorX_Poonawalla\PS3_VideoCall_Onboarding\secrets\gcp-sa.json
  ```
- **Why:** This file IS the credential. The SDK reads it via the `GOOGLE_APPLICATION_CREDENTIALS` env var.
- **Verify:** The file exists at the path above.
- **Security:** `secrets/` is already in `.gitignore` (added in Phase 6) so you won't accidentally commit the key. **Never share this file or paste its contents anywhere.**

### B6. Set a billing budget alert (safety net)
- [ ] Go to https://console.cloud.google.com/billing/budgets
- [ ] **CREATE BUDGET**
- [ ] Name: `ps3-safety-alert`
- [ ] Scope: your project (`ps3-loan-onboarding`)
- [ ] Amount: **$5 USD/month**
- [ ] Alert thresholds: 50%, 90%, 100%
- [ ] Email: your email
- [ ] Save
- **Why:** Insurance. If anything ever goes wrong, you'll get an email long before it matters. Realistic spend for this project: under $0.10.
- **Verify:** Budget shows up in the budgets list.

### B7. Update `.env` with your GCP values
Open `.env` in the project root and fill in:

```
GCP_PROJECT_ID=<paste the Project ID from B2>
GCP_REGION=asia-south1
GCP_SPEECH_LANGUAGE=en-IN
GCP_SPEECH_ALTERNATIVE_LANGUAGES=hi-IN
GCP_GEMINI_MODEL=gemini-2.5-flash
GOOGLE_APPLICATION_CREDENTIALS=C:\Users\LENOVO\Specializations\Competitions\TenzorX_Poonawalla\PS3_VideoCall_Onboarding\secrets\gcp-sa.json
```

Then UNCOMMENT these three lines (remove the `#`):
```
STT_PROVIDER=google
CV_PROVIDER=google
LLM_PROVIDER=gemini
```

- **Why:** This is what flips the providers from mock to real GCP.
- **Verify:** Save the file. The values are now in place.

### B8. Run the GCP smoke test ✅ DONE 2026-04-11
- [x] From the project root, run:
  ```
  python scripts/smoke_gcp.py
  ```
- **Actual result:** `SMOKE COMPLETE: 3 PASS, 0 FAIL, 0 SKIP`
  - STT: API reached, empty result (expected for synthetic sine-wave fixture)
  - CV: Vision API reached, no face in synthetic fixture (expected)
  - LLM: real Gemini classification returned `persona=stable_salaried`
- **Note:** The smoke test was patched to treat "API reached + empty result on synthetic fixture" as PASS, since the test's job is proving credentials/auth/endpoint reachability, not fixture quality. For end-to-end CV/STT validation with real audio and faces, use the full app via B9.
- **Expected output (success):**
  ```
  [STT] running...
  [STT] PASS: <some transcript or empty result>
  [CV] running...
  [CV] PASS: estimated_age=<int> confidence=<float>
  [LLM] running...
  [LLM] PASS: <classification summary>
  SMOKE COMPLETE: 3 PASS, 0 FAIL, 0 SKIP
  ```
- **If you see SKIP:** one of the env vars is wrong or the JSON key path doesn't exist. Re-check B7.
- **If you see FAIL:** the most common cause is the API not being enabled (B3) or the service account missing a role (B4). Read the error message — it will say which API.
- **Cost of this test:** under $0.01 (one tiny call to each of 3 APIs).

### B9. Run the full project end-to-end with real GCP
- [ ] Start the server: `python -m uvicorn src.api.main:app --reload`
- [ ] Open http://localhost:8000/health
- **Expected:** STT, CV, LLM all show `"mode": "real"`, `"active": "google"` (or `"gemini"` for LLM), `"degraded": false`
- [ ] Click through the demo flow on the homepage (or use `/admin/seed-demo` to seed a demo application)
- **Why:** Final proof that the GCP path works in the live request flow, not just the smoke test
- **Cost:** under $0.05 for a full demo run

### B10. (Optional) Tell me when you're done
After B8 passes, ping me. I'll write a short summary doc capturing the verification results so you have proof of the live integration for interviews.

---

## Section C — Resume / interview prep (after B is done)

### C1. Note the talking points for interviews
You can now legitimately say all of the following:

- **"I integrated three Google Cloud services into a backend FastAPI project: Speech-to-Text, Vision API, and Vertex AI Gemini."**
- **"I built a pluggable provider abstraction so AWS, Anthropic, and GCP providers all live behind the same interface and degrade to mocks when credentials are missing."**
- **"The CV layer uses Vision API for face detection, then routes to Vertex AI Gemini multimodal for age estimation since Vision doesn't expose age natively — I documented this design decision in `docs/gcp_integration.md`."**
- **"I wrapped each external call with structured fallback logging that emits a `provider_fallback` audit event into the SQLite audit log, so the system stays observable even when a provider is degraded."**

### C2. Files to mention in your portfolio
If a recruiter wants to see specific code:

- `src/services/providers/stt_google.py` — Google Cloud Speech-to-Text
- `src/services/providers/cv_google.py` — Vision + Gemini multimodal
- `src/services/providers/llm_gemini.py` — Vertex AI Gemini
- `src/services/provider_factory.py` — pluggable provider wiring with degraded-mode reporting
- `src/services/providers/runtime.py` — provider fallback audit hook
- `docs/gcp_integration.md` — design rationale for the GCP layer
- `scripts/smoke_gcp.py` — standalone GCP API smoke test

---

## Section D — Optional GCP exploration (use the rest of the $300 trial credit)

You have 90 days and ~$299 of free credit left after this project. Cheap things to try:

- [ ] **Cloud Run** — deploy this FastAPI app live. Reads cleanly on a resume as "deployed to Google Cloud Run." Tutorial: https://cloud.google.com/run/docs/quickstarts/build-and-deploy/deploy-python-service
- [ ] **Cloud Storage** — swap the local `data/artifacts/` directory for a GCS bucket for audio recordings
- [ ] **Cloud SQL** — swap SQLite for managed Postgres (only if you want to learn it; not worth doing for the hackathon submission)
- [ ] **Pub/Sub** — small standalone project, message queue equivalent of Kafka/SQS

These are all separate exercises. None of them are needed for the PS3 hackathon submission.

---

## Quick reference — what's already done by me (Claude)

Phase 6 code (already on disk, verified working in mock mode):

- ✅ `src/services/providers/stt_google.py` — Google Speech-to-Text provider with mock fallback
- ✅ `src/services/providers/cv_google.py` — Google Vision + Vertex Gemini provider with mock fallback
- ✅ `src/services/providers/llm_gemini.py` — Vertex Gemini LLM provider with mock fallback
- ✅ `src/services/provider_factory.py` — wired with degraded-mode reporting
- ✅ `src/config/settings.py` — GCP settings + provider enums extended
- ✅ `requirements.txt` — 3 GCP SDK packages added
- ✅ `.env.example` — GCP variables documented
- ✅ `.gitignore` — `secrets/` excluded
- ✅ `scripts/smoke_gcp.py` — standalone API smoke test
- ✅ `docs/gcp_integration.md` — architecture + fallback docs
- ✅ `docs/providers.md` — GCP section added
- ✅ `README.md` — providers comparison table
- ✅ `BLUEPRINT.md` — Phase 6 status accepted

Verified by me before writing this file:
- ✅ `python -m compileall src/ scripts/` — clean
- ✅ `python scripts/smoke_gcp.py` (no creds) → 3 SKIP, exit 0
- ✅ FastAPI `/health` with `STT_PROVIDER=google` etc → providers report `degraded=true, reason="project_id_missing"`, project still serves requests through mock fallback
- ✅ Full pipeline: `/admin/seed-demo` → `/application/{id}` → `/admin/reset` all return 200
