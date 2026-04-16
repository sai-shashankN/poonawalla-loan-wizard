# GCP Integration

## Overview

Phase 6 adds three optional Google Cloud providers:

- Google Cloud Speech-to-Text for speech transcription
- Google Cloud Vision API plus Vertex AI Gemini Vision for age estimation
- Vertex AI Gemini for transcript normalization and classification

These were chosen because they map cleanly to the existing provider seams: Speech-to-Text replaces Deepgram/Whisper for STT, Vision handles face detection while Gemini covers the age-estimation gap, and Gemini slots into the same JSON-bounded LLM classifier role currently served by Claude.

## Architecture

```text
                +----------------------+
                |  src/config/settings |
                +----------+-----------+
                           |
                           v
                +----------------------+
                | provider_factory.py  |
                +----------+-----------+
                           |
         +-----------------+------------------+
         |                 |                  |
         v                 v                  v
  STT provider       CV provider        LLM provider
  - mock             - mock             - mock
  - deepgram         - rekognition      - claude
  - whisper          - google           - gemini
  - google
         |                 |                  |
         +-------- failure / missing creds ---+
                           |
                           v
                record_provider_fallback(...)
                           |
                           v
                    active mock provider
```

## Free Tier Limits

| Service | Prototype usage | Free tier / free quota signal |
|---|---|---|
| Google Cloud Speech-to-Text | Call transcript finalization | Docs state up to 60 minutes of audio per month free for Cloud STT. |
| Cloud Vision API face detection | Single-frame face detection | Pricing page lists the first 1,000 image units per month free for Vision API features in the base tier. |
| Vertex AI Gemini | JSON classification and multimodal age prompt | No dedicated always-free monthly Gemini quota is documented for Vertex AI here; use standard Google Cloud trial credits or project billing quotas. |

## Fallback Behavior

All three GCP providers are optional and preserve mock-mode stability:

- Missing `GCP_PROJECT_ID` forces factory degradation to mock with `reason=project_id_missing`
- Missing or nonexistent `GOOGLE_APPLICATION_CREDENTIALS` forces factory degradation to mock with `reason=credentials_file_missing`
- Missing GCP SDK packages force factory degradation to mock with `reason=sdk_not_installed`
- Runtime provider errors call `record_provider_fallback(...)`, log the failure, emit a `provider_fallback` audit event inside an active audit scope, and continue through the mock provider

This keeps `/health`, admin seed/reset routes, analytics routes, and the end-to-end pipeline working in default mock mode with zero GCP setup.

## Known Limitations

- Google Cloud Vision API does not provide age estimation natively.
- The Google CV provider therefore uses a two-step path: Vision confirms a face exists, then Gemini estimates approximate age from the same image.
- If Vision cannot detect a face or Gemini returns invalid JSON, the provider falls back to the mock CV provider.

## Cost Estimate

Typical PS3 demo usage should stay under `$0.10`:

- STT: one short prerecorded clip or uploaded sample
- CV: one face-detection request plus one Gemini multimodal prompt
- LLM: one short JSON classification prompt

The included `scripts/smoke_gcp.py` is designed to stay below `$0.01` for a single successful run.

## How To Activate

Activation steps are maintained in `USER_TASKS.md` at the project root; this document only describes the provider architecture and fallback model.
