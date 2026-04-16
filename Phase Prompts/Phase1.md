You are executing Phase 1 of a hackathon project. Read BLUEPRINT.md and PROBLEM_STATEMENT.txt for full context.

# Phase 1 — Requirements, Schema, and Demo Script

## What to deliver

### 1. Demo Script (`docs/demo_script.md`)
Write a realistic guided interview script for the video call onboarding flow. This is what the "AI agent" would say to the customer during the call. Include:
- Welcome and consent capture (explicit verbal consent statement the customer must say)
- Employment questions (type, employer name)
- Income declaration question
- Loan purpose question
- Age confirmation if needed
- Closing and next steps
- Expected customer responses (realistic examples)
- Mark which parts trigger which system actions (e.g., "this response triggers STT extraction of income field")

### 2. Data Model (`src/models/schema.sql`)
Implement the full data model from BLUEPRINT.md Section 6 as a SQLite-compatible SQL schema. Include:
- All 10 entities: `campaign_link`, `onboarding_session`, `customer_application`, `transcript_segment`, `extracted_signal`, `bureau_profile`, `policy_config`, `risk_assessment`, `llm_classification`, `loan_offer`, `audit_event`, `artifact`
- Proper types, NOT NULL constraints, foreign keys, defaults
- CHECK constraints for enums (status fields, signal_type, etc.)
- Indexes on foreign keys and commonly queried fields
- A `seed_policy_config.sql` file with one realistic policy configuration row

### 3. API Contracts (`docs/api_contracts.md`)
Document all API endpoints from BLUEPRINT.md Section 7 with:
- Method, path, description
- Request body schema (JSON with types)
- Response body schema (JSON with types)
- Error responses
- Which internal services each endpoint calls

### 4. Rule Engine Spec (`docs/rule_engine_spec.md`)
Define the deterministic policy/rule engine:
- Input schema (what it receives from bureau, application, CV, LLM)
- Decision statuses: `eligible`, `conditionally_eligible`, `ineligible`, `manual_review`
- List of specific rules with their logic (age bounds, income floor, exclusion rules, amount caps)
- Output schema: `decision_status`, `policy_hits[]`, `rejection_reasons[]`, `offer_constraints`
- Example: given input X, the engine produces output Y

### 5. Audit Event Taxonomy (`docs/audit_events.md`)
Define all audit event types and analytics events from BLUEPRINT.md Section 9:
- Event type enum with descriptions
- Which actor type produces each event
- What payload each event carries
- Funnel events list
- Quality/ops metrics list

### 6. Provider Decision (`docs/providers.md`)
Document the chosen providers and fallback plan:
- Video: Daily.co (primary) — why, free tier limits, fallback
- STT: Deepgram (primary), Whisper (fallback) — why
- CV: Which service for age estimation, mock fallback
- LLM: Claude Sonnet for structured output — why
- Storage: SQLite + local filesystem — why, migration path

### 7. Project Structure
Create the initial project directory structure:
```
src/
  models/
  api/
  services/
  config/
docs/
tests/
static/
```
Create placeholder `__init__.py` files where needed. Create a `requirements.txt` with the expected Python dependencies (FastAPI, uvicorn, deepgram-sdk, anthropic, etc.). Create a basic `package.json` if frontend tooling is needed.

## Constraints
- Do NOT implement any business logic yet — this phase is specs and schemas only
- Do NOT start the backend server or install packages
- All docs should be in Markdown
- SQL must be valid SQLite syntax
- Keep everything inside the project directory

## Acceptance Criteria
- [ ] Demo script covers the full interview flow with realistic dialogue
- [ ] SQL schema creates all entities with proper constraints and indexes
- [ ] Seed policy config is realistic for an Indian personal loan product
- [ ] API contracts cover all 6 endpoints with full request/response schemas
- [ ] Rule engine spec has concrete rules with example inputs/outputs
- [ ] Audit taxonomy covers all events from the blueprint
- [ ] Provider doc explains choices and fallbacks
- [ ] Project structure is scaffolded with placeholder files
