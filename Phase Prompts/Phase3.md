You are executing Phase 3 of a hackathon project. Read BLUEPRINT.md, PROBLEM_STATEMENT.txt, and ALL files under docs/ and src/ for full context. Phase 2 built the skeleton with mocks — Phase 3 replaces mocks with real intelligence modules.

# Phase 3 — Intelligence Modules

The goal is to replace every stub/mock in Phase 2 with a real or realistic implementation. After Phase 3, the pipeline should produce genuinely computed results, not hardcoded values.

## What to deliver

### 1. Provider wrapper interfaces (`src/services/providers/`)

Create a provider abstraction layer so each integration sits behind a common interface and can be swapped between real and mock mode based on config.

#### `src/services/providers/__init__.py`
#### `src/services/providers/base.py`
Define abstract base classes:
- `STTProvider` with method `async def transcribe(audio_data: bytes, mime_type: str) -> list[TranscriptSegment]`
- `CVProvider` with method `async def estimate_age(image_data: bytes) -> CVResult` returning `estimated_age`, `confidence`, `frame_ref`
- `LLMProvider` with method `async def classify(transcript_text: str, application_context: dict) -> LLMClassification` returning `persona`, `intent_summary`, `confidence_indicators`, `normalized_fields`, `red_flags`

#### `src/services/providers/stt_deepgram.py`
- Implement `DeepgramSTTProvider` using deepgram-sdk
- Accept audio bytes, call Deepgram's prerecorded transcription API
- Parse response into `TranscriptSegment` objects with speaker, timestamps, text, confidence
- Handle errors gracefully and return empty transcript on failure

#### `src/services/providers/stt_whisper.py`
- Implement `WhisperSTTProvider` using faster-whisper
- Accept audio bytes, write to temp file, transcribe locally
- Parse segments into same `TranscriptSegment` format
- This is the offline fallback

#### `src/services/providers/stt_mock.py`
- Returns the demo_script.md happy-path transcript as pre-built segments
- Used when STT_PROVIDER=mock

#### `src/services/providers/cv_rekognition.py`
- Implement `RekognitionCVProvider` using boto3
- Accept image bytes, call `detect_faces` with `Attributes=['ALL']`
- Extract `AgeRange` (Low/High), compute midpoint as `estimated_age`
- Compute confidence from range width (narrower = higher confidence)
- Return `CVResult`

#### `src/services/providers/cv_mock.py`
- Returns a deterministic age estimate based on a configurable value
- Default: estimated_age=30, confidence=0.82

#### `src/services/providers/llm_claude.py`
- Implement `ClaudeLLMProvider` using anthropic SDK
- Send transcript text + application context to Claude Sonnet
- Use a structured system prompt that forces JSON output matching the `llm_classification` schema:
  ```json
  {
    "persona": "one of: stable_salaried, cashflow_sensitive, credit_rebuilder, thin_file_emerging, self_employed_growth, unclear",
    "intent_summary": "string",
    "confidence_indicators": {
      "income_confidence": 0.0-1.0,
      "purpose_confidence": 0.0-1.0,
      "employment_confidence": 0.0-1.0,
      "consent_confidence": 0.0-1.0
    },
    "normalized_fields": {
      "employment_type": "string or null",
      "loan_purpose": "string or null",
      "requested_amount": "number or null",
      "requested_tenure_months": "number or null"
    },
    "red_flags": ["list of strings if any"]
  }
  ```
- Validate the response against a JSON schema before returning
- If validation fails, log the error and fall back to the mock classifier

#### `src/services/providers/llm_mock.py`
- Uses the existing Phase 2 `derive_persona` logic from application.py
- Returns valid schema output without calling any API

### 2. Provider factory (`src/services/provider_factory.py`)
- `get_stt_provider(settings) -> STTProvider`
- `get_cv_provider(settings) -> CVProvider`
- `get_llm_provider(settings) -> LLMProvider`
- Reads from settings to pick real vs mock

### 3. Bureau mock generator (`src/services/bureau.py`)
Replace the hardcoded bureau profile in `/assessment/run` with a synthetic generator:
- Accept `application_id` and optionally `customer_ref` as a seed
- Generate a realistic synthetic bureau profile with some randomness:
  - `bureau_score`: weighted random 580-850
  - `delinquency_count`: 0-5 based on score band
  - `active_loan_count`: 0-4
  - `historical_defaults`: 0 or 1 (rare)
  - `bureau_vintage_months`: 6-120
  - `synthetic_profile_tier`: derived from score (prime/near_prime/new_to_credit/thin_file/stressed)
- Use `customer_ref` or `application_id` as a hash seed so the same applicant always gets the same profile (deterministic for demos)

### 4. Rule engine (`src/services/rule_engine.py`)
Implement the FULL deterministic rule engine from `docs/rule_engine_spec.md`:
- Accept the input schema defined in the spec
- Evaluate rules in the exact priority order from the spec
- Return the output schema with `decision_status`, `policy_hits`, `rejection_reasons`, `offer_constraints`
- Implement ALL rules:
  - CONSENT_REQUIRED
  - AGE_MIN_BOUND, AGE_MAX_BOUND
  - INCOME_FLOOR
  - PURPOSE_ALLOWED
  - DEFAULT_EXCLUSION
  - BUREAU_SCORE_MIN
  - DELINQUENCY_LIMIT
  - AGE_MISMATCH_REVIEW
  - LOW_CV_CONFIDENCE
  - LOW_STT_CONFIDENCE
  - LLM_RED_FLAG_ALLOWED
  - GEO_SIGNAL_GAP
  - NEW_TO_CREDIT_LIMIT
- Implement offer constraint logic:
  - Amount cap: absolute cap, income multiplier by employment type, bureau-score ceiling, take minimum
  - Tenure by risk band
  - Rate range by risk band
- Calculate risk_band from bureau_score + other signals
- Calculate risk_score and propensity_score as normalized composites

### 5. Offer generator (`src/services/offer_generator.py`)
- Accept `offer_constraints` from rule engine + application preferences
- Generate 1-2 ranked offers with:
  - Amount range (min/max within constraints)
  - Tenure options from constraints
  - Rate range from constraints
  - EMI calculations for each combination (reuse the `calculate_emi` function)
  - Offer rationale array explaining why this offer was generated
- If `decision_status` is `ineligible`, return empty offers list
- If `conditionally_eligible`, adjust offers to reflect reduced limits

### 6. Update `/application/extract` endpoint
- Replace the regex-only extraction with provider-aware flow:
  - If LLM_PROVIDER != "mock", call the LLM provider for classification
  - Keep regex extraction as the primary field extractor (it's fast and deterministic)
  - Use LLM classification to validate/normalize fields and add persona/red_flags
  - If CV result is provided, pass through CV provider wrapper
- Update signals to include LLM red flags if any

### 7. Update `/assessment/run` endpoint
- Replace hardcoded bureau with `src/services/bureau.py`
- Replace stub risk assessment with `src/services/rule_engine.py`
- Replace hardcoded offer with `src/services/offer_generator.py`
- Wire the full pipeline: bureau → rule engine → offer generator
- Persist all results to their respective tables
- Emit proper audit events with real data

### 8. Risk scoring service (`src/services/risk_scoring.py`)
- Compute `risk_score` (0-1): composite of bureau score (inverted/normalized), delinquency weight, default penalty
- Compute `propensity_score` (0-1): proxy from income level, bureau vintage, employment stability
- Compute `risk_band`: low (<0.3), medium (0.3-0.5), high (0.5-0.7), very_high (>0.7)

## Constraints
- Do NOT break existing Phase 2 functionality — mock mode must still work
- Do NOT install packages — just write the code
- All providers must work in mock mode by default (no API keys required to run)
- Real provider mode should activate only when the corresponding API key is set in .env
- Keep provider-specific code isolated in `src/services/providers/`
- The rule engine must be purely deterministic — no randomness, no LLM influence on final decisions
- Bureau generator randomness must be seeded deterministically by application_id

## Acceptance Criteria
- [ ] Provider abstraction layer with base classes and factory
- [ ] Deepgram STT provider implemented (activates when DEEPGRAM_API_KEY is set)
- [ ] Whisper STT fallback implemented
- [ ] Mock STT returns demo script transcript
- [ ] Rekognition CV provider implemented (activates when AWS credentials are set)
- [ ] Mock CV returns configurable age estimate
- [ ] Claude LLM provider with structured JSON output and schema validation
- [ ] Mock LLM uses Phase 2 persona derivation logic
- [ ] Synthetic bureau generator with deterministic seeding
- [ ] Full rule engine implementing all 13 rules from the spec
- [ ] Offer constraint logic with amount caps, tenure by risk, rate by risk
- [ ] Offer generator producing ranked offers with EMI calculations
- [ ] Risk scoring service computing risk_score, propensity_score, risk_band
- [ ] `/application/extract` updated to use provider layer
- [ ] `/assessment/run` updated to use bureau + rule engine + offer generator
- [ ] Everything still works in full mock mode with no API keys
