You are executing Phase 2 of a hackathon project. Read BLUEPRINT.md, PROBLEM_STATEMENT.txt, and ALL files under docs/ and src/models/ for full context. These are your specs — follow them precisely.

# Phase 2 — Thin Vertical Slice

The goal is a working skeleton: a user can click a secure link, join a session, have metadata captured, see a mock transcript auto-fill an application, and view a summary screen. No real video/STT/CV yet — those come in Phase 3.

## What to deliver

### 1. Backend — FastAPI application (`src/api/`)

#### `src/api/main.py`
- FastAPI app with CORS middleware (allow all origins for prototype)
- Lifespan handler that initializes the SQLite database from `src/models/schema.sql` and seeds policy from `src/models/seed_policy_config.sql`
- Mount all route modules

#### `src/api/routes/session.py`
Implement these endpoints per `docs/api_contracts.md`:

**`POST /session/start`**
- Validate the secure token against `campaign_link` table (check status, expiry)
- Create an `onboarding_session` row
- Create a `customer_application` stub row (consent_status=pending, review_status=draft)
- Update campaign_link status to `joined`
- Return session_id, application_id, room config (mock provider for now), consent notice, feature flags
- Emit `audit_event` for `link_opened` and `session_joined`

**`POST /session/metadata`**
- Validate session exists and is not closed
- Update `onboarding_session` with geo, IP, device, network metadata
- Emit `audit_event` for `metadata_captured` and `geo_permission_granted`/`geo_permission_denied`

**`POST /session/transcript/finalize`**
- Accept transcript segments array
- Insert rows into `transcript_segment`
- Create an artifact record for the transcript
- Emit `audit_event` for `transcript_completed`

#### `src/api/routes/application.py`
**`POST /application/extract`**
- For Phase 2: use a simple keyword/regex extractor on transcript segments to populate application fields (no LLM yet)
- Extract: consent (look for "I consent"), employment_type, income (parse numbers), loan_purpose
- Update `customer_application` with extracted fields
- Create `extracted_signal` rows for each extraction
- Set `autofill_confidence` based on how many fields were extracted
- Emit `audit_event` for `application_extracted`

**`POST /assessment/run`**
- For Phase 2: implement a STUB that returns a mock eligible result with hardcoded offer
- This will be replaced with real rule engine in Phase 3
- Still persist `risk_assessment` and `loan_offer` rows
- Emit `audit_event` for `risk_assessment_completed` and `offer_generated`

**`GET /application/{id}`**
- Join all related tables and return the full summary per api_contracts.md

#### `src/api/routes/admin.py`
**`POST /admin/generate-link`**
- Utility endpoint to create campaign_link rows for testing
- Accepts: channel, campaign_name, customer_ref (optional), expires_in_minutes (default 60)
- Generates a random token, hashes it, stores the link
- Returns: link_id, token (raw, for the URL), full URL path

### 2. Database layer (`src/models/database.py`)
- Async SQLite connection using aiosqlite
- Helper to initialize schema from .sql files
- Helper to generate UUIDs for IDs
- Helper to compute checksums for audit events (SHA-256 of payload)

### 3. Config (`src/config/settings.py`)
- Pydantic Settings class loading from .env
- Fields: DATABASE_URL, VIDEO_PROVIDER (default "mock"), STT_PROVIDER (default "mock"), CV_PROVIDER (default "mock"), LLM_PROVIDER (default "mock"), DAILY_API_KEY (optional), DEEPGRAM_API_KEY (optional), ANTHROPIC_API_KEY (optional), AWS_REGION (optional)

### 4. Audit service (`src/services/audit.py`)
- `emit_event(event_type, session_id, application_id, actor_type, payload, artifact_ref=None)`
- Generates event_id, event_ts, computes checksum
- Inserts into `audit_event` table
- This is used by every endpoint

### 5. Frontend (`static/`)

#### `static/index.html`
Simple single-page app with these screens (use vanilla JS or minimal framework — keep it light):

**Screen 1: Link Entry**
- Input field for the secure token (simulating clicking a campaign link)
- "Start Session" button
- Calls `POST /session/start`

**Screen 2: Onboarding Session**
- Shows consent notice text
- "Grant Consent" button (captures consent in transcript)
- Geo-location capture (uses browser API, sends to `/session/metadata`)
- Simulated interview section: a "Run Mock Interview" button that sends a pre-written transcript (matching the demo_script.md happy path) to `/session/transcript/finalize`
- "Extract Application" button → calls `/application/extract`
- Shows the extracted application fields as they populate (auto-fill effect)

**Screen 3: Assessment & Offer**
- "Run Assessment" button → calls `/assessment/run`
- Displays: eligibility status, risk band, decision explanations
- Displays: offer details (amount range, tenure options, rate range, EMI)

**Screen 4: Application Summary / Dashboard**
- Calls `GET /application/{id}`
- Shows all sections: application data, session metadata, transcript, signals, bureau profile, risk assessment, offers, audit trail
- This is the "operator review screen" from the blueprint

### 6. `.env.example`
Template with all config keys and sensible defaults for local dev.

### 7. `run.py`
Simple script: `uvicorn src.api.main:app --reload --port 8000`

## Constraints
- Use aiosqlite for async DB access
- Use structlog for logging
- All IDs should be UUID v4 strings
- All timestamps should be ISO 8601 UTC
- Audit events must have SHA-256 checksums
- The frontend must be servable as static files from FastAPI (mount /static)
- Do NOT integrate real video/STT/CV/LLM providers yet — all mock/stub
- Do NOT install packages — just write the code
- Keep the frontend simple — vanilla HTML/CSS/JS, no build step

## Acceptance Criteria
- [ ] `POST /admin/generate-link` creates a valid campaign link and returns a usable token
- [ ] `POST /session/start` validates the token, creates session + application, returns room config
- [ ] `POST /session/metadata` stores geo and device data on the session
- [ ] `POST /session/transcript/finalize` persists transcript segments
- [ ] `POST /application/extract` populates application fields from transcript via keyword extraction
- [ ] `POST /assessment/run` returns a mock assessment with offers
- [ ] `GET /application/{id}` returns the full aggregated summary
- [ ] Frontend walks through all 4 screens end-to-end
- [ ] Every mutation emits audit_event rows with checksums
- [ ] SQLite database initializes cleanly from schema.sql + seed
