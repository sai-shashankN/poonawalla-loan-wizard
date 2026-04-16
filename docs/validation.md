# Problem Statement Validation Matrix

Source: `PROBLEM_STATEMENT.txt`

| Requirement ID | Original requirement | Status | Evidence in prototype | Notes |
|---|---|---|---|---|
| `2.1.1` | Customer entry via secure link shared via SMS, WhatsApp, email, or campaigns | IMPLEMENTED | `POST /admin/generate-link`, `POST /session/start`, `campaign_link` table | Delivery channels are simulated rather than integrated with live messaging providers. |
| `2.1.1.a` | Link initiates a controlled video call session | IMPLEMENTED | `video_provider` room bootstrap in `POST /session/start` | Real Daily mode and mock mode are both supported. |
| `2.1.2.a` | Capture live video and audio streams | PARTIAL | Browser capture flow in `static/index.html`, recording artifact persistence, session room bootstrap | Prototype persists uploaded audio and room metadata; it does not store full live video streams as production media pipelines would. |
| `2.1.2.b` | Capture geo-location for compliance and fraud checks | IMPLEMENTED | `POST /session/metadata`, geo fields on `onboarding_session`, fraud rules | Manual-review path triggers when geo is missing or weak. |
| `2.1.2.c` | Capture session metadata: device, timestamp, IP | IMPLEMENTED | `onboarding_session`, `metadata_captured` audit event, dashboard session panel | Included in review summary and analytics. |
| `2.1.3.a` | Convert customer responses into text using STT | IMPLEMENTED | `POST /session/audio/upload`, transcript finalization, `transcript_segment` table | Deepgram and mock paths supported; Whisper is a local backup option. |
| `2.1.3.b` | Extract employment details | IMPLEMENTED | `extract_application_fields`, `customer_application.employment_type`, `extracted_signal` | Transcript evidence is retained. |
| `2.1.3.c` | Extract income declaration | IMPLEMENTED | Same extraction pipeline, income signals, rule engine income floor checks | Low-confidence extraction routes to review. |
| `2.1.3.d` | Extract loan purpose | IMPLEMENTED | Purpose normalization, signals, policy evaluation | Deterministic allowlist is enforced. |
| `2.1.3.e` | Capture explicit verbal consent | IMPLEMENTED | Consent transcript segment, `consent_status`, `consent_text`, `consent_timestamp`, audit event | Consent missing blocks assessment. |
| `2.1.3.f` | Create an auditable consent trail | IMPLEMENTED | `audit_event`, transcript evidence, summary dashboard | Consent remains traceable to transcript segment IDs. |
| `2.1.4` | Computer-vision-based age estimation as a validation signal | IMPLEMENTED | CV provider abstraction, `estimated_age`, confidence, `cv_age_estimated` audit event | Treated as a soft validation signal, not identity proof. |
| `2.1.5` | Auto-fill application forms from extracted data | IMPLEMENTED | `POST /application/extract`, application draft, autofill confidence | Dashboard displays the normalized draft. |
| `2.1.6.a` | Consume internal bureau data | IMPLEMENTED | Synthetic bureau generation, `bureau_profile` table | Uses seeded or synthetic bureau profiles instead of a live bureau API. |
| `2.1.6.b` | Consume policy rules | IMPLEMENTED | `policy_config`, deterministic rule engine | Policy version is persisted on each assessment. |
| `2.1.6.c` | Consume propensity and risk scores | IMPLEMENTED | `risk_scoring.py`, `risk_assessment` table | Score logic is deterministic and lightweight for the prototype. |
| `2.1.7.a` | LLM interprets conversational context and normalizes unstructured inputs | IMPLEMENTED | Claude/mock classification providers, `llm_classification` | Output is schema-bounded. |
| `2.1.7.b` | Customer classification with risk band, persona, confidence indicators | IMPLEMENTED | Persona classification, confidence indicators, advisory red flags | Final risk band still comes from deterministic scoring. |
| `2.1.7.c` | Structured intelligence without overriding deterministic rules | IMPLEMENTED | Rule engine remains authoritative | Explicit architectural guardrail in code and docs. |
| `2.1.8.a` | Generate eligible loan amount options | IMPLEMENTED | Offer generation engine, amount caps, dashboard offers | Explainable constraints included. |
| `2.1.8.b` | Generate tenure options | IMPLEMENTED | Rule-driven tenure sets and offer panel | Risk-band and thin-file constraints apply. |
| `2.1.8.c` | Generate interest rates | IMPLEMENTED | APR ranges in offers | Policy-configured rate bands. |
| `2.1.8.d` | Generate EMI structures | IMPLEMENTED | EMI calculations in `offer_generator.py` | Displayed in the operator dashboard. |
| `2.1.9.a` | Central logging and audit repository | IMPLEMENTED | `audit_event`, artifact store, analytics views | Provider fallback events are now included. |
| `2.1.9.b` | Store video recordings, transcripts, geo-data, decisions, and offers | PARTIAL | Transcripts, geo-data, decisions, offers, and recording artifact metadata are stored | Full video archival and external object storage are not productionized. |
| `2.1.9.c` | Ensure regulatory compliance, traceability, and audit readiness | PARTIAL | Consent trail, session metadata, audit checksums, explicit rule hits | Production KYC, retention policy enforcement, and compliance integrations are still future work. |
| `3.1` | End-to-end digitisation | IMPLEMENTED | Secure link to decision dashboard in one paperless flow | Demo seed endpoint proves the complete journey instantly. |
| `3.2` | Accuracy and compliance | PARTIAL | Explicit consent, auditable transcript evidence, deterministic rules | Full CKYC/PAN/Aadhaar validation remains out of scope for the hackathon prototype. |
| `3.3` | Risk mitigation | IMPLEMENTED | Fraud detection, geo mismatch, age mismatch, device risk, deterministic exclusions | Multi-signal fraud correlation is included. |
| `3.4` | Intelligence and personalization | IMPLEMENTED | LLM normalization, persona tagging, offer tailoring within policy limits | LLM is advisory only by design. |
| `3.5` | Scalability and reliability | PARTIAL | Async FastAPI flow, provider fallbacks, `/health`, demo-safe seed/reset, SQLite retry logic | SQLite and local artifacts are prototype choices; horizontal scale needs a Postgres/object-store migration. |

## Summary

- `IMPLEMENTED`: 24
- `PARTIAL`: 5
- `OUT_OF_SCOPE`: 0

The main partial areas are production media persistence, live bureau/KYC integrations, and production-grade compliance operations rather than core functional coverage.
