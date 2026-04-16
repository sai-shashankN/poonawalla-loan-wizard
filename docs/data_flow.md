# Happy-Path Data Flow

```mermaid
sequenceDiagram
    participant Customer
    participant Browser
    participant API as FastAPI Backend
    participant Daily
    participant Deepgram
    participant Claude
    participant Rekognition
    participant Engine as Risk + Rule Engine
    participant DB as SQLite + Audit Store
    participant Dashboard

    Customer->>Browser: 1. Open secure campaign link
    Browser->>API: POST /session/start
    API->>Daily: Create room or degrade to mock
    API->>DB: Persist link/session/application bootstrap + audit events
    API-->>Browser: 2. Session bootstrap + metadata contract

    Customer->>Browser: 3. Join video call and speak responses
    Browser->>API: POST /session/metadata and /session/audio/upload
    API->>Deepgram: 4. STT transcription or mock fallback
    API->>DB: Persist recording artifact, transcript segments, consent evidence

    API->>Rekognition: 5. CV age estimation or mock fallback
    API->>Claude: 6. LLM normalization + persona classification or mock fallback
    API->>DB: Update application draft, signals, llm_classification

    API->>Engine: 7. Generate bureau profile + fraud signals
    Engine->>Engine: 8. Compute risk score, run deterministic rules, build offers
    Engine->>DB: Persist bureau_profile, risk_assessment, loan_offer, audit trail

    Dashboard->>API: GET /application/{id} and analytics endpoints
    API->>DB: 9. Read summary, metrics, and audit events
    API-->>Dashboard: 10. Dashboard display with transcript, signals, decision, offers
```

## Flow Notes

1. The secure link is the entry control point; every downstream artifact ties back to a campaign link and session.
2. Metadata capture is separated from transcript extraction so geo/device/IP evidence is visible independently in the audit trail.
3. Provider integrations remain optional at runtime because mock mode can carry the entire demo end to end.
4. LLM output is bounded to normalization and advisory classification only.
5. Final eligibility and offer constraints are produced by deterministic logic, not by the model layer.
