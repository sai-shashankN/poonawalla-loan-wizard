# Provider Decisions

## Selection Summary

| Capability | Primary | Fallback | Why this fits the prototype |
|---|---|---|---|
| Video | Daily.co | Twilio Video, then prerecorded mock mode | Fast browser integration, tokenized rooms, generous free tier for a hackathon. |
| STT | Deepgram | Local Whisper via `faster-whisper` | Good API ergonomics, strong transcript workflow for batch finalization. |
| CV age estimation | AWS Rekognition `DetectFaces` age range | Mock CV wrapper with deterministic outputs | Simple Python SDK path, returns an age-range signal suitable for soft validation. |
| LLM classification | Claude Sonnet 4 | Local mock classifier with fixed JSON fixtures | Strong instruction-following for schema-bounded normalization and persona tagging. |
| STT (optional GCP) | Google Cloud Speech-to-Text | Mock STT wrapper | Adds a cloud-native STT path with language hints for Indian English + Hindi. |
| CV (optional GCP) | Google Vision + Vertex AI Gemini | Mock CV wrapper | Vision confirms face presence, Gemini supplies approximate age because Vision has no native age field. |
| LLM (optional GCP) | Vertex AI Gemini | Mock LLM classifier | Keeps the same structured JSON schema while adding a second managed LLM provider. |
| Storage | SQLite + local filesystem | Postgres + S3-compatible object store later | Lowest setup friction while preserving a clean migration path. |

## Video: Daily.co

### Why Daily.co
- Purpose-built programmable video rooms suit `POST /session/start`.
- Room tokens and browser SDK integration keep the Phase 2 frontend thin.
- It is easier to wrap behind a local provider service than a heavier custom RTC stack.

### Free-tier note
- Daily’s pricing page currently states **10,000 free minutes per month** on its entry plan.
- That is enough for repeated demo runs, rehearsals, and judging sessions.

### Fallback
- First fallback: Twilio Video through the same `video_provider_service` abstraction.
- Last resort: prerecorded/mock room mode so transcript ingestion, assessment, and auditability can still be demonstrated.

## STT: Deepgram

### Why Deepgram
- Supports prerecorded and streaming speech-to-text, which matches the blueprint’s batch-first, streaming-later approach.
- Easy to isolate behind a transcript finalization service.
- Avoids forcing heavy local transcription setup on day one.

### Free-tier note
- Deepgram’s pricing page currently advertises **$200 in free credit with no credit card required**.
- That is enough for prototype usage and early iterations.

### Fallback
- Use local Whisper through `faster-whisper` for offline demo resilience and deterministic backup runs.
- Keep Whisper fallback batch-only in the prototype to reduce runtime complexity.

## CV: AWS Rekognition

### Why Rekognition
- `DetectFaces` returns an `AgeRange`, which is enough for the blueprint’s supplementary age-validation requirement.
- Python SDK support through `boto3` keeps Phase 3 integration straightforward.
- It is appropriate as a soft fraud/compliance signal, not as identity proof.

### Fallback
- Implement a local mock CV wrapper returning:
  - `estimated_age`
  - `confidence`
  - `frame_ref`
- This preserves demo stability even when cloud CV is unavailable.

## LLM: Claude Sonnet 4

### Why Claude Sonnet 4
- Strong fit for structured normalization tasks such as persona tagging, intent summary, and field cleanup.
- Anthropic’s current docs support consistent, schema-shaped responses, which fits the blueprint’s JSON-only requirement.
- The model is advisory only; deterministic rules still own final eligibility and offer constraints.

### Fallback
- If the LLM API is unavailable, use a local mock classifier that emits valid schema fixtures and known red-flag scenarios.
- This proves the rule engine does not depend on live model availability for correctness.

## Storage: SQLite + Local Filesystem

### Why this is right for Phase 1
- SQLite is enough for a single-node hackathon prototype.
- Local filesystem storage is sufficient for recordings, transcripts, screenshots, and model IO artifacts.
- This keeps ops overhead low while making the audit trail tangible.

### Migration path
- Move relational data from SQLite to Postgres without changing the table boundaries.
- Move artifact storage from local paths to S3 or another object store while keeping `storage_uri` stable.
- Stream `audit_event` rows into a warehouse or observability backend later.

## Implementation Rule
- Every provider must sit behind a local service wrapper in `src/services/`.
- Provider-specific payloads must not leak directly into API contracts or database tables.

## References
- Daily pricing: https://www.daily.co/pricing/
- Deepgram pricing: https://deepgram.com/pricing
- Deepgram STT API reference: https://developers.deepgram.com/reference/speech-to-text-api/listen-streaming
- AWS Rekognition `DetectFaces`: https://docs.aws.amazon.com/rekognition/latest/APIReference/API_DetectFaces.html
- Anthropic pricing: https://docs.anthropic.com/en/docs/about-claude/pricing
- Anthropic response consistency guidance: https://docs.anthropic.com/en/docs/test-and-evaluate/strengthen-guardrails/increase-consistency

## GCP Additions

### STT: Google Cloud Speech-to-Text

- Provider module: `src/services/providers/stt_google.py`
- Factory selector: `STT_PROVIDER=google`
- Required credentials:
  - `GCP_PROJECT_ID`
  - `GOOGLE_APPLICATION_CREDENTIALS` pointing to an existing service-account JSON file
  - `google-cloud-speech` installed
- Behavior:
  - Infers encoding from the incoming MIME type
  - Uses `GCP_SPEECH_LANGUAGE` plus `GCP_SPEECH_ALTERNATIVE_LANGUAGES`
  - Switches between `latest_short` and `latest_long` based on payload size
  - Falls back to `MockSTTProvider` on any import, credential, or API failure

### CV: Google Vision + Vertex AI Gemini

- Provider module: `src/services/providers/cv_google.py`
- Factory selector: `CV_PROVIDER=google`
- Required credentials:
  - `GCP_PROJECT_ID`
  - `GOOGLE_APPLICATION_CREDENTIALS` pointing to an existing service-account JSON file
  - `google-cloud-vision` and `google-cloud-aiplatform` installed
- Behavior:
  - Vision API runs `face_detection` first
  - If no face is detected, the provider degrades to `MockCVProvider`
  - Vertex AI Gemini then returns a compact JSON age estimate
  - Returned confidence is the minimum of Vision face confidence and Gemini confidence
- Limitation:
  - Vision API does not expose age directly, so the provider uses the Vision-to-Gemini workaround for the demo age path

### LLM: Vertex AI Gemini

- Provider module: `src/services/providers/llm_gemini.py`
- Factory selector: `LLM_PROVIDER=gemini`
- Required credentials:
  - `GCP_PROJECT_ID`
  - `GOOGLE_APPLICATION_CREDENTIALS` pointing to an existing service-account JSON file
  - `google-cloud-aiplatform` installed
- Behavior:
  - Reuses the same system prompt and user-message structure as the Claude provider
  - Requests JSON output via `response_mime_type=application/json` when supported by the installed SDK
  - Validates the response through `LLMClassification.model_validate(...)`
  - Falls back to `MockLLMProvider` on any import, credential, or API failure
