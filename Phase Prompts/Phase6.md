# Phase 6 — GCP Provider Integration

## Objective

Add Google Cloud Platform provider integrations alongside the existing AWS/Deepgram/Anthropic providers. Ship **three** new providers:

1. **Google Cloud Speech-to-Text** — new STT option alongside Deepgram/Whisper/mock
2. **Google Cloud Vision API + Vertex AI Gemini Vision** — new CV option alongside AWS Rekognition/mock (Vision handles face detection, Gemini handles age estimation since Vision does not expose age natively)
3. **Vertex AI Gemini** — new LLM option alongside Anthropic Claude/mock

## Hard constraints

- **The project MUST continue to work end-to-end in mock mode without any GCP credentials set up.** This is non-negotiable. All three GCP providers MUST degrade gracefully to their mock counterparts when creds are missing, missing files, SDK not installed, or API errors.
- Follow the exact existing provider pattern: `base.py` interface → real implementation → delegate to mock on failure via `record_provider_fallback` → emit a `provider_fallback` audit event when inside an active audit scope.
- Do NOT change the existing AWS/Deepgram/Anthropic providers. GCP is additive.
- Do NOT break the Phase 5 smoke tests. The existing `/health`, `/admin/seed-demo`, `/admin/reset`, `/analytics/funnel`, `/analytics/metrics`, and full pipeline paths must all continue to return 200 in mock mode.

## Scope — files to create

1. `src/services/providers/stt_google.py`
2. `src/services/providers/cv_google.py`
3. `src/services/providers/llm_gemini.py`
4. `scripts/smoke_gcp.py` — standalone real-API smoke script
5. `docs/gcp_integration.md`

## Scope — files to modify

1. `src/config/settings.py` — add GCP settings, extend provider enums
2. `src/services/provider_factory.py` — wire new providers with creds probing and degraded fallback
3. `requirements.txt` — add GCP SDK packages
4. `.env.example` — add GCP variables with comments
5. `.gitignore` — exclude `secrets/` and `secrets/*.json`
6. `README.md` — add supported providers comparison table
7. `docs/providers.md` — add GCP provider specs
8. `BLUEPRINT.md` — add Phase 6 status line + update Submission Status section

## Implementation specifications

### Settings additions (`src/config/settings.py`)

Add these fields to the `Settings` class:

```python
GCP_PROJECT_ID: str | None = None
GCP_REGION: str = "asia-south1"
GCP_SPEECH_LANGUAGE: str = "en-IN"
GCP_SPEECH_ALTERNATIVE_LANGUAGES: str = "hi-IN"  # comma-separated
GCP_GEMINI_MODEL: str = "gemini-2.5-flash"
GOOGLE_APPLICATION_CREDENTIALS: str | None = None  # absolute path to service account JSON
```

Extend the provider selection fields to accept new values:
- `STT_PROVIDER` must accept `"google"` in addition to existing values
- `CV_PROVIDER` must accept `"google"` in addition to existing values
- `LLM_PROVIDER` must accept `"gemini"` in addition to existing values

### `src/services/providers/stt_google.py`

- Import: `from google.cloud import speech` (guarded — do the import at module level inside a try/except so missing SDK doesn't crash the app import chain; if import fails, the provider class should still exist but its `transcribe` method should raise immediately and fall back)
- Class: `GoogleSTTProvider(STTProvider)` with `provider_name = "google"`
- Constructor takes: `project_id`, `language_code`, `alternative_language_codes` (list[str]), `credentials_path` (optional)
- Set `GOOGLE_APPLICATION_CREDENTIALS` env var in constructor if `credentials_path` is provided, so the google SDK picks it up automatically
- `_fallback = MockSTTProvider()`
- `async def transcribe(self, audio_data: bytes, mime_type: str) -> list[TranscriptSegment]`:
  - Build `speech.RecognitionConfig` with:
    - Encoding inferred from mime_type (map `audio/wav` → `LINEAR16`, `audio/webm` → `WEBM_OPUS`, `audio/ogg` → `OGG_OPUS`, `audio/flac` → `FLAC`; default to unspecified and let the API detect)
    - `language_code=self.language_code`
    - `alternative_language_codes=self.alternative_language_codes`
    - `enable_automatic_punctuation=True`
    - `enable_word_confidence=True`
    - `model="latest_long"` if audio likely > 60s else `"latest_short"` (judge by len(audio_data); >1MB → long)
  - Build `speech.RecognitionAudio(content=audio_data)`
  - Call `client.recognize(config=config, audio=audio)` via `asyncio.to_thread`
  - Map each `result.alternatives[0]` into a `TranscriptSegment` with text, confidence, start_time, end_time (use word-level timing from the first + last word if available, else 0.0/0.0)
  - On any exception → `record_provider_fallback` + delegate to `self._fallback.transcribe(...)`

### `src/services/providers/cv_google.py`

- Vision API does NOT provide age estimation. Document this clearly in the module docstring.
- Use Vision API `face_detection` to confirm a face is present and get detection confidence
- Use Vertex AI Gemini multimodal for the actual age estimate
- Import guards: `from google.cloud import vision`, `import vertexai`, `from vertexai.generative_models import GenerativeModel, Part` — all wrapped in try/except at module level
- Class: `GoogleCVProvider(CVProvider)` with `provider_name = "google"`
- Constructor takes: `project_id`, `region`, `gemini_model` (default from settings), `credentials_path` (optional)
- Initialize `vertexai.init(project=project_id, location=region)` in constructor (guard for failures)
- `_fallback = MockCVProvider()`
- `async def estimate_age(self, image_data: bytes) -> CVResult`:
  - Step 1: Vision face detection via `ImageAnnotatorClient().face_detection(image=vision.Image(content=image_data))` — get `detection_confidence` from the first face
  - If no face detected → fall back to mock
  - Step 2: Gemini multimodal call with prompt exactly:
    ```
    Estimate the approximate age of the primary person in this image. Respond with ONLY a compact JSON object: {"estimated_age": <integer>, "confidence": <float between 0 and 1>}. No explanation, no markdown, no code fences.
    ```
  - Parse JSON response (strip any accidental code fences defensively)
  - Return `CVResult(estimated_age=<int>, confidence=min(vision_confidence, gemini_confidence), frame_ref=None)`
  - On any exception at any step → `record_provider_fallback` + delegate to `self._fallback.estimate_age(image_data)`

### `src/services/providers/llm_gemini.py`

- Import guards: `import vertexai`, `from vertexai.generative_models import GenerativeModel, GenerationConfig` — try/except
- Class: `GeminiLLMProvider(LLMProvider)` with `provider_name = "gemini"`
- Constructor takes: `project_id`, `region`, `model_name` (default `"gemini-2.5-flash"`), `credentials_path` (optional)
- Initialize `vertexai.init(project=project_id, location=region)` in constructor
- `_fallback = MockLLMProvider()`
- System prompt: **copy the exact SYSTEM_PROMPT from `llm_claude.py`** so the output schema is identical
- `async def classify(self, transcript_text: str, application_context: dict) -> LLMClassification`:
  - Build the user message the same way `llm_claude.py` does (check that file for the existing format and mirror it exactly)
  - Call `model.generate_content_async(...)` with `generation_config=GenerationConfig(response_mime_type="application/json", temperature=0.2)`
  - If the SDK version doesn't support `response_mime_type`, fall back to plain generation and strip code fences from the output
  - Parse JSON and validate with `LLMClassification.model_validate`
  - On any exception → `record_provider_fallback` + delegate to `self._fallback.classify(...)`

### Provider factory wiring (`src/services/provider_factory.py`)

- For each of the three capabilities (STT, CV, LLM), when the requested provider is `google`/`google`/`gemini`:
  1. Check that `settings.GCP_PROJECT_ID` is set
  2. Check that `settings.GOOGLE_APPLICATION_CREDENTIALS` is set AND the file exists on disk
  3. Check that the relevant `google-cloud-*` SDK package is importable
  4. If all three checks pass → instantiate the real GCP provider
  5. Otherwise → instantiate the mock provider AND mark the provider mode as `degraded=True` with `requested="google"` (or `"gemini"` for LLM) and `active="mock"` and include a `reason` field in the mode dict explaining which check failed ("project_id_missing" / "credentials_file_missing" / "sdk_not_installed")
- Update `describe_provider_modes` to surface the `reason` field when present.

### `requirements.txt` additions

```
google-cloud-speech>=2.26.0
google-cloud-vision>=3.7.0
google-cloud-aiplatform>=1.60.0
```

(Do not pin upper bounds. Keep existing entries untouched.)

### `.env.example` additions

Append a GCP section with comments. Example:

```
# --- GCP (optional; all three providers fall back to mock if unset) ---
GCP_PROJECT_ID=
GCP_REGION=asia-south1
GCP_SPEECH_LANGUAGE=en-IN
GCP_SPEECH_ALTERNATIVE_LANGUAGES=hi-IN
GCP_GEMINI_MODEL=gemini-2.5-flash
# Absolute path to your service account JSON key. The project ships a .gitignore
# rule for secrets/ — you can drop the key at secrets/gcp-sa.json and set this to
# that absolute path. Leave blank to stay in mock mode.
GOOGLE_APPLICATION_CREDENTIALS=

# Flip these to "google" / "google" / "gemini" to activate the GCP providers
# (only effective once credentials above are set; otherwise auto-degrades to mock)
# STT_PROVIDER=google
# CV_PROVIDER=google
# LLM_PROVIDER=gemini
```

### `.gitignore` additions

```
# Secrets
secrets/
secrets/*.json
```

### `scripts/smoke_gcp.py`

Standalone script. NOT a pytest file. Runnable via `python scripts/smoke_gcp.py`.

Requirements:
- `from __future__ import annotations`
- Load `.env` via `python-dotenv` if available, else read env vars directly
- For each of the 3 providers (STT, CV, LLM):
  - Print `[STT] running...` / `[CV] running...` / `[LLM] running...`
  - If required creds are missing → print `[STT] SKIP: <reason>` and continue
  - Otherwise wrap the call in try/except and print `[STT] PASS: <short summary>` or `[STT] FAIL: <error>`
- For STT: generate a tiny synthetic WAV in-memory (1 second of a sine wave or silence — any `wave` module trick works) OR use an existing audio fixture if one exists under `tests/` or `data/`. Do NOT require an external sample file to be downloaded.
- For CV: generate a tiny JPEG in-memory (use `PIL` if available; if not, use a minimal hand-crafted 1x1 JPEG byte string — the point is to exercise the code path, the image content does not matter because it'll fall back to mock when the real API rejects it)
- For LLM: hardcode a short transcript like `"Hello, my name is Priya. I am 28 years old and work as a software engineer earning 60000 rupees per month. I need a personal loan for home renovation."`
- Print a final summary line: `SMOKE COMPLETE: <n> PASS, <n> FAIL, <n> SKIP`
- Exit code 0 if all PASS or SKIP, non-zero if any FAIL
- Include a header comment with the expected cost (<$0.01)

### Documentation

**`docs/gcp_integration.md`** should cover:

1. **Overview** — which 3 GCP services, why each was chosen
2. **Architecture** — diagram (text/ascii is fine) showing how GCP providers slot into the provider factory alongside AWS/Anthropic
3. **Free tier limits** — table of the 3 services with their free quotas
4. **Fallback behavior** — what happens when creds are missing / wrong / API fails
5. **Known limitations** — specifically call out that Vision API does not provide age estimation natively, hence the Gemini-assisted age path
6. **Cost estimate** — for typical PS3 demo usage (<$0.10)
7. **How to activate** — one-liner pointing to `USER_TASKS.md` in the project root (which the orchestrator maintains; do NOT duplicate the step-by-step setup here)

**`README.md` — add a "Supported providers" section** with this table:

| Capability | Mock (default) | Alt (existing) | GCP |
|---|---|---|---|
| STT | MockSTTProvider | Deepgram / Whisper | Google Speech-to-Text |
| CV (age) | MockCVProvider | AWS Rekognition | Google Vision + Vertex AI Gemini |
| LLM | MockLLMProvider | Anthropic Claude | Vertex AI Gemini |
| Video | MockVideoProvider | Daily.co | — |

Add a sentence explaining that providers are swappable via `.env` and fall back to mock when creds are missing.

**`docs/providers.md`** — extend with a GCP section describing the 3 new providers, their credential requirements, and the Vision→Gemini age workaround.

**`BLUEPRINT.md` updates:**
- Add a row to the Status Tracker: `| Phase 6 — GCP provider integration | ACCEPTED | Completed 2026-04-10 |` (leave status as PENDING; Claude will accept after review)
- Append to the "Submission Status" section: list of the 5 new files + the 8 modified files

## Verification

Run these before reporting complete:

1. `python -m compileall src/ scripts/` — must be clean
2. `python scripts/smoke_gcp.py` with no GCP creds set — must print SKIP for all 3 providers and exit 0
3. FastAPI TestClient smoke:
   ```python
   import os
   os.environ['DATABASE_URL'] = 'sqlite+aiosqlite:///./data/smoke_phase6.db'
   from fastapi.testclient import TestClient
   from src.api.main import app
   with TestClient(app) as c:
       assert c.get('/health').status_code == 200
       r = c.post('/admin/seed-demo', json={})
       assert r.status_code == 200
       app_id = r.json()['demo_application_id']
       assert c.get(f'/application/{app_id}').status_code == 200
       assert c.post('/admin/reset').status_code == 200
   ```
   All assertions must pass.
4. Clean up `data/smoke_phase6.db` afterwards.

## Out of scope for Phase 6

- Cloud Storage artifact backend
- Cloud Run deploy config / Dockerfile
- Firestore / Cloud SQL
- Pub/Sub
- Real API calls in the smoke test (those happen later once the user has GCP creds)
- Pytest unit tests (separate future work)

## Return format

At the end of the run, output a Phase Summary in the exact format from CLAUDE.md:

```
## Phase Summary: GCP Provider Integration

### Built
- <list with file paths>

### Decisions
- <any technical decisions made during execution>

### Deviations
- <any deviations from this spec, with reasoning>

### Open Questions
- <anything needing orchestrator input>

### Status: COMPLETE | BLOCKED | PARTIAL
```
