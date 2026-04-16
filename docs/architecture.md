# System Architecture

```mermaid
flowchart LR
    Browser[Frontend Browser Dashboard]
    API[FastAPI Backend]
    Routes[API Routes\nsession / application / analytics / admin]
    Services[Service Layer\nextraction, fraud, rules, offers, analytics]
    Providers[Provider Abstraction Layer]
    Daily[Daily Video]
    Deepgram[Deepgram STT]
    Rekognition[AWS Rekognition]
    Claude[Claude LLM]
    Mock[Mock Providers]
    SQLite[(SQLite Database)]
    Audit[(Audit Store\naudit_event)]
    Artifact[(Artifact Store\nlocal filesystem)]

    Browser --> API
    API --> Routes
    Routes --> Services
    Services --> Providers
    Providers --> Daily
    Providers --> Deepgram
    Providers --> Rekognition
    Providers --> Claude
    Providers --> Mock
    Services --> SQLite
    SQLite --> Audit
    Services --> Artifact
    Browser <-->|summary / analytics| API
```

## Components

### Frontend browser
- Serves the hackathon demo UI from `static/index.html`.
- Starts secure sessions, captures metadata, uploads audio, triggers extraction and assessment, and renders the operator dashboard.
- Supports deep-link summary review through `?application_id=...`.

### FastAPI backend
- Hosts the public demo API and central orchestration entrypoint.
- Performs startup schema verification and exposes `/health` for service and provider mode checks.
- Normalizes all errors into a consistent JSON envelope.

### API routes
- `session` handles secure link start, metadata capture, audio upload, and transcript finalization.
- `application` handles extraction, assessment, and full summary retrieval.
- `analytics` exposes funnel and operational metrics for the dashboard.
- `admin` provides demo-safe reset and seeding endpoints for judges.

### Service layer
- Converts transcripts into structured application fields.
- Computes fraud signals, bureau-derived risk scores, deterministic rule outcomes, and offers.
- Persists audit evidence and analytics-friendly state transitions.

### Provider abstraction layer
- Keeps provider-specific payloads behind local wrappers.
- Real providers are `Daily`, `Deepgram`, `Rekognition`, and `Claude`.
- Any provider exception degrades to a mock path with warning logs and a `provider_fallback` audit event.

### SQLite database
- Stores the 12 prototype entities defined in the blueprint.
- Uses retry logic for transient lock errors and transaction rollback on route failures.
- Remains intentionally close to a future Postgres migration shape.

### Audit store
- Backed by `audit_event`.
- Captures link issuance, consent evidence, transcript completion, provider fallback, decisioning, offer generation, and dashboard review actions.

### Artifact store
- Uses local filesystem URIs for recordings and transcript artifacts in the prototype.
- Keeps the storage boundary explicit so S3-compatible storage can replace it later without changing higher-level contracts.
