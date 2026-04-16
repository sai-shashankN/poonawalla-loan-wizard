You are executing Phase 5 (the final phase) of a hackathon project. Read BLUEPRINT.md, PROBLEM_STATEMENT.txt, and ALL files under docs/ and src/ for full context. Phases 1-4 are complete — this phase is about reliability hardening, documentation, and submission prep.

# Phase 5 — Reliability, Polish, and Submission

## What to deliver

### 1. Happy path hardening

Review the existing code and add reliability improvements:

#### `src/api/routes/` — error handling
- Ensure every endpoint handles DB transaction rollback on errors
- Add input validation guards for edge cases (empty strings, negative numbers, invalid IDs)
- Add proper HTTP status codes for all error cases
- Catch and log (don't crash) when provider APIs fail — fall back to mock mode gracefully

#### `src/services/providers/` — fallback safety
- Every real provider (Deepgram, Rekognition, Claude, Daily) should gracefully degrade to mock on any exception
- Log the failure with structlog at WARNING level
- Emit an audit event for provider fallback so the dashboard can show it

#### `src/models/database.py` — connection resilience
- Add retry logic for transient SQLite lock errors (up to 3 retries with exponential backoff)
- Ensure connections are always closed even on exception

#### `src/api/main.py` — startup checks
- On startup, verify the database schema is initialized correctly
- Log which providers are active (real vs mock) at startup
- Add a `/health` endpoint that returns service status and provider modes

### 2. Demo reliability

Add a demo-safe mode that guarantees a successful run for judging:

#### `src/services/demo_fixtures.py`
- Pre-built demo fixture data: campaign link, session, transcript, application
- Function `seed_demo_data(db)` that populates a complete happy-path scenario
- Function `seed_demo_edge_cases(db)` that creates scenarios for each decision status (eligible, conditionally_eligible, manual_review, ineligible)

#### `POST /admin/seed-demo`
- New admin endpoint that triggers `seed_demo_data`
- Returns the demo application_id and a deep link to the summary dashboard
- Useful for judges — one click and they see a complete flow

#### `POST /admin/reset`
- Clears the database (keeps policy_config) and re-initializes
- For fresh demo runs

### 3. Architecture and data flow diagrams

Create these as Mermaid diagrams embedded in Markdown files:

#### `docs/architecture.md`
- System architecture diagram showing:
  - Frontend (browser)
  - FastAPI backend
  - SQLite database
  - External providers (Daily, Deepgram, Rekognition, Claude)
  - Audit store, artifact store
- Use Mermaid flowchart syntax
- Add a written description of each component

#### `docs/data_flow.md`
- Sequence diagram showing the full happy-path flow:
  1. Customer opens secure link
  2. Session bootstrap + metadata
  3. Video call + audio capture
  4. STT transcription
  5. Application extraction + LLM classification
  6. CV age estimation
  7. Bureau generation + fraud detection
  8. Risk scoring + rule engine + offer generation
  9. Audit persistence
  10. Dashboard display
- Use Mermaid sequence diagram syntax

#### `docs/decision_flow.md`
- Decision tree diagram showing the rule engine logic
- Show all decision paths: eligible, conditionally_eligible, manual_review, ineligible
- Use Mermaid flowchart syntax

### 4. Final submission deck (`docs/BRIEF.md`)

Write a comprehensive solution brief that maps directly to the judging criteria. This is the submission document. Structure:

**Title: Agentic AI Video Call-Based Loan Onboarding**
*Submission for TenzorX x Poonawalla Fincorp Hackathon — PS3*

**1. Problem Understanding** (1 page)
- Restate the problem in crisp language
- Why traditional digital loan journeys fail
- What the solution needs to solve

**2. Solution Overview** (1 page)
- High-level architecture
- Key innovation: deterministic rule engine + LLM normalization without delegating decisions
- Core value proposition for Poonawalla Fincorp

**3. End-to-End Flow** (1 page)
- Walk through the 11-step user flow from the blueprint
- Include the sequence diagram from docs/data_flow.md
- Screenshots of the dashboard (describe them)

**4. Technical Architecture** (1 page)
- Include architecture diagram
- Explain provider abstraction layer
- Explain why mock mode exists and how real providers plug in
- Database schema overview (12 entities)

**5. Judging Criteria Mapping** (critical — 1 page)
For each of the 5 judging criteria, show how the solution addresses it:
- **End-to-End Digitisation**: paperless flow, secure link to offer in one session
- **Accuracy & Compliance**: explicit consent, audit trail, KYC-adjacent metadata capture
- **Risk Mitigation**: 13-rule deterministic engine, fraud detection with 5 signal types, multi-signal correlation
- **Intelligence & Personalization**: LLM normalization bounded by policy, persona classification, tailored offer generation
- **Scalability & Reliability**: async pipeline, provider fallbacks, mock-mode demo safety, idempotent operations

**6. Decision Engine Deep Dive** (1 page)
- Explain the rule engine
- Show 2-3 worked examples (eligible, conditional, ineligible)
- Include the decision flow diagram
- Explain why LLM is advisory only

**7. Fraud & Compliance** (1 page)
- 5 fraud signal types explained
- Multi-signal correlation
- Audit event taxonomy
- Consent trail with verbal evidence
- Compliance posture: what production would add (CKYC, PAN, Aadhaar, etc.)

**8. Demo Instructions** (1 page)
- How to run the prototype locally
- Happy path walkthrough
- Edge case demonstrations
- Mock mode vs real provider mode

**9. Limitations and Next Steps** (1 page)
- What's in the prototype vs what production needs
- Migration path from SQLite to Postgres
- Production readiness checklist
- Roadmap for post-hackathon iteration

**10. Team** (1 page — brief)
- Solo submission note
- Approach: AI-orchestrated development with Claude + GPT-5.3 Codex + GPT-5.4 plan reviewer

### 5. README (`README.md`)

Write a proper README at the project root:

- Project name and tagline
- Quick start: clone, install, run
- Architecture summary
- Feature list
- Demo script (how to run happy path)
- Provider configuration (env vars, mock mode)
- Directory structure
- License note

### 6. Scripted demo walkthrough (`docs/demo_walkthrough.md`)

Step-by-step demo script for the live presentation:
- What to click in what order
- What to say at each step (talking points)
- Expected outcomes on screen
- Fallback talking points if something fails
- Total demo time: ~5 minutes

### 7. Validation against problem statement (`docs/validation.md`)

Create a compliance matrix that verifies every requirement from PROBLEM_STATEMENT.txt is addressed:
- Extract every numbered requirement and sub-requirement from the original problem statement
- For each, note: IMPLEMENTED / PARTIAL / OUT_OF_SCOPE
- For PARTIAL/OUT_OF_SCOPE, explain what's missing and why

### 8. Known limitations document (`docs/limitations.md`)

Transparent list of what's not production-ready:
- Security hardening needs
- KYC integration gaps
- Data retention / PII handling
- Scalability testing
- Observability / monitoring
- Rate limiting
- Authentication / authorization beyond token validation

### 9. Post-Phase 5 status update in BLUEPRINT.md

Update the status tracker and add a "Submission Status" section at the bottom listing all deliverables and their file paths.

## Constraints
- Do NOT break any existing functionality
- Do NOT install new packages
- All diagrams must use Mermaid syntax (renderable in GitHub/VS Code)
- BRIEF.md should be in good markdown, ready to convert to PDF
- README.md should be concise, not the whole BRIEF
- Demo walkthrough should be actionable, not theoretical
- Mock mode must still work flawlessly — judges will run this

## Acceptance Criteria
- [ ] Every endpoint handles errors gracefully with transaction rollback
- [ ] All providers have fallback logic with audit events
- [ ] Database connection has retry logic
- [ ] /health endpoint returns service status
- [ ] Demo seed endpoint creates a complete scenario in one call
- [ ] Demo reset endpoint clears the DB
- [ ] Architecture diagram created in Mermaid
- [ ] Data flow sequence diagram created in Mermaid
- [ ] Decision flow diagram created in Mermaid
- [ ] BRIEF.md covers all 10 sections with judging criteria mapping
- [ ] README.md is concise and actionable
- [ ] Demo walkthrough script ready for live presentation
- [ ] Validation matrix confirms PS requirements are addressed
- [ ] Limitations document is honest and specific
- [ ] BLUEPRINT.md status tracker shows Phase 5 complete
- [ ] Submission status section lists all final deliverables
