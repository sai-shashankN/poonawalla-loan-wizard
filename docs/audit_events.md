# Audit Event Taxonomy

## Actor Types
- `customer`: Human applicant action or explicit spoken response.
- `system`: Backend, frontend instrumentation, or AI interview agent orchestration.
- `model`: STT, CV, bureau mock, or LLM output creation event.
- `rule_engine`: Deterministic policy or offer-generation decision event.
- `reviewer`: Human operator review action.

## Audit Event Enum

| Event type | Actor type | Description | Required payload fields |
|---|---|---|---|
| `link_issued` | `system` | Secure onboarding link is created. | `link_id`, `channel`, `campaign_name`, `expires_at` |
| `link_opened` | `customer` | Customer opens the onboarding link. | `link_id`, `opened_at`, `entry_url` |
| `session_started` | `system` | Backend creates the session and room token. | `session_id`, `link_id`, `video_provider`, `provider_room_id` |
| `session_joined` | `customer` | Customer joins the live session. | `session_id`, `joined_at`, `device_type` |
| `metadata_captured` | `system` | Geo, IP, device, and timing metadata are stored. | `session_id`, `ip_address`, `geo_permission_status`, `device_type`, `network_type` |
| `geo_permission_granted` | `customer` | Browser geo permission is granted. | `session_id`, `lat`, `lng`, `accuracy_meters` |
| `geo_permission_denied` | `customer` | Browser geo permission is denied or unavailable. | `session_id`, `reason` |
| `consent_prompted` | `system` | AI agent or UI prompts for the verbal consent statement. | `session_id`, `prompt_version`, `consent_text_template` |
| `consent_captured` | `customer` | Spoken consent is captured and persisted. | `application_id`, `session_id`, `consent_timestamp`, `transcript_segment_id` |
| `consent_declined` | `customer` | Customer declines or refuses mandatory consent. | `application_id`, `session_id`, `reason` |
| `recording_started` | `system` | Audio/video recording begins or is enabled. | `session_id`, `recording_mode`, `recording_uri` |
| `recording_stopped` | `system` | Recording ends or is sealed. | `session_id`, `recording_uri`, `duration_ms` |
| `transcript_completed` | `model` | STT transcript finalization completes. | `session_id`, `provider`, `segment_count`, `artifact_id` |
| `application_extracted` | `system` | Structured application draft is created. | `application_id`, `autofill_confidence`, `fields_completed` |
| `cv_age_estimated` | `model` | CV wrapper returns age estimate and confidence. | `application_id`, `estimated_age`, `confidence`, `frame_ref` |
| `bureau_profile_loaded` | `model` | Bureau data or synthetic profile is attached. | `application_id`, `bureau_score`, `synthetic_profile_tier` |
| `llm_classified` | `model` | LLM normalization/classification result is stored. | `application_id`, `model_name`, `prompt_version`, `persona`, `response_schema_version` |
| `risk_assessment_completed` | `rule_engine` | Deterministic risk and policy evaluation completes. | `application_id`, `policy_version`, `decision_status`, `risk_band`, `policy_hits` |
| `offer_generated` | `rule_engine` | Offer package is generated. | `application_id`, `offer_ids`, `offer_count`, `decision_status` |
| `manual_review_requested` | `rule_engine` | Human review is required instead of auto-offer. | `application_id`, `review_reasons`, `policy_hits` |
| `manual_review_completed` | `reviewer` | Human reviewer completes the case outcome. | `application_id`, `reviewer_id`, `resolution`, `notes` |
| `artifact_created` | `system` | Artifact entry is created for recording, transcript, screenshot, model IO, or report. | `artifact_id`, `artifact_type`, `storage_uri`, `checksum` |
| `application_summary_viewed` | `reviewer` | Internal review screen is opened. | `application_id`, `reviewer_id`, `viewed_at` |
| `provider_fallback` | `system` | A real provider failed and the runtime degraded to a fallback provider. | `provider_name`, `fallback_provider`, `operation`, `error` |
| `dropoff_before_join` | `system` | Link was opened but session join never happened. | `link_id`, `dropoff_reason`, `expires_at` |
| `dropoff_during_call` | `system` | Session ended before capture/assessment completed. | `session_id`, `last_completed_stage`, `duration_ms` |

## Payload Rules
- `payload_json` must be a JSON object, not free text.
- Sensitive transcript text should be referenced through `transcript_segment_id` or `artifact_id` instead of duplicated.
- Every event payload should include only the stable IDs needed for replay and audit.
- `checksum` should be computed over a canonical serialization of the event body for tamper evidence.

## Funnel Events

| Funnel event | Derived from audit event | Meaning |
|---|---|---|
| `link_opened` | `link_opened` | User entered the onboarding journey. |
| `session_joined` | `session_joined` | User successfully joined the call. |
| `geo_permission_granted` | `geo_permission_granted` | Geo signal became available. |
| `consent_captured` | `consent_captured` | Mandatory spoken consent is on record. |
| `transcript_completed` | `transcript_completed` | STT completed successfully. |
| `application_autofilled` | `application_extracted` | Structured application draft is ready. |
| `risk_assessment_completed` | `risk_assessment_completed` | Eligibility and explanation are computed. |
| `offer_generated` | `offer_generated` | One or more offers are available. |
| `dropoff_before_join` | `dropoff_before_join` | User did not enter the live session. |
| `dropoff_during_call` | `dropoff_during_call` | User abandoned during the guided interview. |

## Quality and Ops Metrics

| Metric | Definition | Source |
|---|---|---|
| `stt_latency_ms` | Time from `recording_stopped` to `transcript_completed`. | audit events |
| `transcript_confidence_avg` | Average transcript confidence per session. | `transcript_segment.confidence` |
| `field_extraction_confidence` | Confidence score for income, purpose, employment, consent, and age fields. | `extracted_signal.confidence` |
| `cv_age_latency_ms` | Time between extraction start and `cv_age_estimated`. | pipeline timings |
| `cv_age_confidence` | Confidence returned by the CV provider. | `cv_age_estimated.payload_json` |
| `risk_assessment_latency_ms` | Time from assessment request to `risk_assessment_completed`. | assessment timings |
| `offer_generation_latency_ms` | Time from assessment completion to `offer_generated`. | rule-engine timings |
| `session_completion_rate` | Sessions reaching transcript completion divided by sessions joined. | funnel counts |
| `policy_rejection_rate_by_reason` | Share of `ineligible` outcomes by rejection reason. | `risk_assessment_completed.payload_json` |
| `fraud_flag_rate` | Share of assessments with one or more fraud flags. | `risk_assessment.fraud_flags_json` |
| `manual_review_rate` | Share of applications routed to manual review. | assessment outputs |
| `average_time_to_decision_ms` | Time from `session_joined` to `risk_assessment_completed`. | audit stream |

## Demo Analytics Views
- Funnel conversion by campaign and channel.
- Average time to decision by provider mode.
- Count of consented sessions.
- Distribution of `eligible`, `conditionally_eligible`, `manual_review`, and `ineligible` outcomes.
