You are executing Phase 4 of a hackathon project. Read BLUEPRINT.md, PROBLEM_STATEMENT.txt, and ALL files under docs/ and src/ for full context. Phases 1-3 built specs, skeleton, and intelligence modules. Phase 4 wires everything end-to-end and adds the remaining features.

# Phase 4 — End-to-End Integration and Fraud Signals

## What to deliver

### 1. Video session integration (`src/services/providers/video_daily.py`)

Implement a Daily.co video provider wrapper:
- `create_room(session_id, expires_at) -> dict` with room_name, room_url, room_token
- `get_room_token(room_name, participant_name) -> str`
- Uses Daily.co REST API via httpx
- Reads DAILY_API_KEY from settings
- If no API key, fall back to mock mode (return fake room URLs that the frontend handles gracefully)

Also create `src/services/providers/video_mock.py`:
- Returns mock room config with a flag that tells the frontend to skip actual video and use the simulated interview flow

Update `src/services/provider_factory.py` to include `get_video_provider(settings)`.

### 2. Update frontend for real video flow (`static/index.html`)

Upgrade the frontend to support both mock and real video modes:

**Mock mode (current behavior):**
- Show the simulated interview with "Run Mock Interview" button
- This stays as the default and demo fallback

**Real video mode (when Daily.co room URL is provided):**
- Embed Daily.co video call using their prebuilt JS SDK (`daily-js`)
- Show a video frame where the customer sees themselves
- Add a "Start Recording" button that captures audio via MediaRecorder API
- When the call ends, send the recorded audio to a new endpoint `POST /session/audio/upload`
- The backend processes it through the STT provider

Add a toggle or auto-detect: if room_config.provider is "daily" and room URL is real, use video mode; otherwise use mock mode.

### 3. Audio upload and STT endpoint (`src/api/routes/session.py`)

Add a new endpoint:

**`POST /session/audio/upload`**
- Accepts: session_id, audio file (multipart form upload)
- Saves audio to local artifacts directory
- Calls STT provider to transcribe
- Calls `/session/transcript/finalize` internally with the STT result
- Creates artifact record for the audio file
- Emits audit events: `recording_started`, `recording_stopped`, `artifact_created`
- Returns: transcript segments, artifact_id

### 4. Fraud signal detection (`src/services/fraud_detection.py`)

Implement a fraud detection service that runs during assessment and produces `extracted_signal` rows:

**Geo mismatch detection:**
- Compare session geo-location with known service areas or expected regions
- Flag if geo permission was denied or accuracy > 5km
- Signal type: `geo_mismatch`

**Age inconsistency:**
- Already partially implemented — formalize it:
  - Compare declared_age vs CV estimated_age
  - Flag if difference > 6 years AND CV confidence >= 0.65
- Signal type: `age_mismatch`

**Consent validation:**
- Flag if consent_status is not "granted" at assessment time
- Flag if consent_text doesn't contain expected keywords
- Signal type: `consent`

**Low confidence extraction:**
- Flag any field where extraction confidence < 0.70
- Signal type: `fraud_flag` with details on which fields

**Device/session anomalies:**
- Flag if IP address is from a known VPN/proxy range (mock check — use a simple heuristic like checking for common datacenter IP prefixes)
- Flag if user_agent suggests an automated tool
- Signal type: `device_risk`

**Multi-signal correlation:**
- If 2+ fraud flags are present simultaneously, add a composite `fraud_flag` signal with severity escalation
- This triggers `manual_review` in the rule engine

### 5. Update `/assessment/run` to include fraud detection

Wire the fraud detection service into the assessment pipeline:
1. Generate bureau profile
2. Run fraud detection → persist signals
3. Compute risk scores (incorporate fraud flags into risk_score)
4. Run rule engine (fraud flags feed into manual_review rules)
5. Generate offers
6. Persist everything

### 6. Dashboard upgrade (`static/index.html`)

Upgrade the summary/dashboard screen (Screen 4) to be a proper operator review screen:

**Application Overview Panel:**
- Customer details (name, age, employment, income, purpose)
- Consent status with timestamp
- Autofill confidence meter (visual bar)

**Session Metadata Panel:**
- Device type, IP, user agent
- Geo-location with permission status
- Session duration, video provider

**Transcript Viewer:**
- Scrollable transcript with speaker labels and timestamps
- Highlight segments that triggered extractions (color-coded)
- Show confidence per segment

**Signals Panel:**
- Table of all extracted signals with type, source, confidence, evidence ref
- Color-code by source (STT=blue, CV=green, LLM=purple, rules=orange, system=gray)
- Highlight fraud flags in red

**Risk Assessment Panel:**
- Decision status (large, color-coded badge: green=eligible, yellow=conditional, red=ineligible, orange=manual_review)
- Risk score gauge/meter
- Propensity score gauge/meter
- Risk band indicator
- Policy hits list with severity icons
- Rejection reasons if any

**Offer Panel:**
- For each offer: amount range, tenure options, rate range, EMI table
- Offer rationale

**Audit Trail Panel:**
- Chronological event timeline
- Each event: type, timestamp, actor, payload summary
- Expandable payload details

**Make the dashboard look professional:**
- Use a clean layout with cards/panels
- Add a Poonawalla Fincorp color scheme (blues/whites)
- Responsive for demo on projector
- Add a header with product name and session ID

### 7. Funnel and latency instrumentation (`src/services/analytics.py`)

Create an analytics service that tracks:

**Funnel events** (stored in audit_event table with specific event types):
- Already tracked via audit events — add a query endpoint

**`GET /analytics/funnel`**
- Returns funnel conversion counts:
  - links_issued, links_opened, sessions_joined, consents_captured, transcripts_completed, applications_extracted, assessments_completed, offers_generated
  - Include dropout counts at each stage

**`GET /analytics/metrics`**
- Returns operational metrics:
  - Average time from session_start to offer_generated
  - Session completion rate
  - Consent grant rate
  - Policy rejection rate by reason
  - Fraud flag rate
  - Manual review rate
  - Average autofill confidence

Add these routes in `src/api/routes/analytics.py`.

### 8. Add analytics view to dashboard

Add a small analytics section to the dashboard (or a separate tab) showing:
- Funnel visualization (simple bar chart or step diagram)
- Key metrics as stat cards
- This shows judges you're thinking about operability, not just the happy path

## Constraints
- Do NOT break mock mode — everything must still work without API keys
- The frontend must be a single `index.html` file (can be large, but no build step)
- Daily.co JS SDK can be loaded from CDN
- Audio upload should support at least WAV and WebM formats
- Fraud detection must be deterministic given the same inputs
- Dashboard must look polished — this is what judges see
- Do NOT install packages — just write the code

## Acceptance Criteria
- [ ] Daily.co video provider wrapper with mock fallback
- [ ] Frontend supports both mock interview and real video modes
- [ ] Audio upload endpoint processes audio through STT provider
- [ ] Fraud detection service produces signals for geo, age, consent, confidence, device anomalies
- [ ] Multi-signal correlation escalates to manual review
- [ ] Assessment pipeline includes fraud detection
- [ ] Dashboard shows all panels: application, session, transcript, signals, risk, offers, audit
- [ ] Dashboard has professional styling with Poonawalla color scheme
- [ ] Transcript viewer highlights extraction triggers
- [ ] Signals panel color-codes by source and highlights fraud flags
- [ ] Risk assessment panel shows decision badge, score gauges, policy hits
- [ ] Analytics endpoints return funnel and metrics data
- [ ] Analytics view on dashboard with funnel and stat cards
- [ ] Everything works end-to-end in mock mode
