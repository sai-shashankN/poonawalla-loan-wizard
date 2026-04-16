# API Contracts

## Conventions
- All timestamps are ISO 8601 UTC strings.
- Currency fields are expressed in INR rupees as numbers.
- IDs are opaque backend-generated strings.
- Errors use a common envelope:

```json
{
  "error": {
    "code": "string",
    "message": "string",
    "details": {}
  }
}
```

## `POST /session/start`

### Description
Validates the secure token, creates the onboarding session and application stub, and returns the video-room bootstrap payload.

### Request body
```json
{
  "secure_token": "string",
  "campaign_context": {
    "channel": "sms | whatsapp | email | campaign",
    "campaign_name": "string",
    "customer_ref": "string | null"
  },
  "client_context": {
    "entry_url": "string",
    "user_agent": "string",
    "device_type": "mobile | desktop | tablet | unknown"
  }
}
```

### Response body
```json
{
  "session_id": "string",
  "link_id": "string",
  "application_id": "string",
  "room_token": "string",
  "room_config": {
    "provider": "daily | twilio | mock",
    "room_name": "string",
    "expires_at": "string"
  },
  "consent_notice": {
    "display_text": "string",
    "verbal_statement_required": true
  },
  "feature_flags": {
    "capture_geo": true,
    "capture_recording": true,
    "age_confirmation_enabled": true
  }
}
```

### Error responses
- `400 invalid_request`: Missing token or malformed payload.
- `401 invalid_token`: Token does not match an issued link.
- `410 link_expired`: Link is expired, revoked, or already consumed.

### Internal services called
- `campaign_link_service`
- `session_service`
- `video_provider_service`
- `audit_service`

## `POST /session/metadata`

### Description
Stores geo, IP, device, and timing metadata for the live session.

### Request body
```json
{
  "session_id": "string",
  "captured_at": "string",
  "geo": {
    "permission_status": "prompted | granted | denied | unavailable",
    "lat": "number | null",
    "lng": "number | null",
    "accuracy_meters": "number | null"
  },
  "device": {
    "user_agent": "string",
    "device_type": "mobile | desktop | tablet | unknown",
    "network_type": "wifi | cellular | ethernet | unknown"
  },
  "server_observed": {
    "ip_address": "string",
    "received_at": "string"
  }
}
```

### Response body
```json
{
  "session_id": "string",
  "session_status": "initialized | started | in_progress | completed | abandoned | failed",
  "metadata_status": "stored",
  "fraud_signal_hints": [
    "geo_captured"
  ]
}
```

### Error responses
- `400 invalid_request`: Invalid coordinates or enum values.
- `404 session_not_found`: Unknown session.
- `409 session_closed`: Metadata submitted after completion or failure.

### Internal services called
- `session_metadata_service`
- `fraud_signal_service`
- `audit_service`

## `POST /session/transcript/finalize`

### Description
Persists transcript output after the call and links each segment to the session.

### Request body
```json
{
  "session_id": "string",
  "transcript_provider": "deepgram | whisper | mock",
  "transcript_reference": "string | null",
  "segments": [
    {
      "segment_id": "string",
      "speaker": "customer | agent | system | unknown",
      "start_ms": "integer",
      "end_ms": "integer",
      "text": "string",
      "confidence": "number | null",
      "source_audio_uri": "string | null"
    }
  ]
}
```

### Response body
```json
{
  "session_id": "string",
  "segment_count": "integer",
  "transcript_status": "finalized",
  "artifact_id": "string | null"
}
```

### Error responses
- `400 invalid_request`: No segments or invalid timing.
- `404 session_not_found`: Unknown session.
- `409 transcript_already_finalized`: Duplicate finalize without replay handling.

### Internal services called
- `transcript_service`
- `artifact_service`
- `audit_service`

## `POST /application/extract`

### Description
Builds a normalized application draft from transcript evidence, metadata, and CV output.

### Request body
```json
{
  "session_id": "string",
  "application_id": "string",
  "cv_result": {
    "estimated_age": "number | null",
    "confidence": "number | null",
    "frame_ref": "string | null"
  },
  "extraction_options": {
    "run_llm_normalization": true,
    "run_age_mismatch_check": true
  }
}
```

### Response body
```json
{
  "application_id": "string",
  "application_draft": {
    "full_name": "string | null",
    "declared_age": "integer | null",
    "estimated_age": "number | null",
    "estimated_age_confidence": "number | null",
    "employment_type": "string | null",
    "employer_name": "string | null",
    "monthly_income_declared": "number | null",
    "loan_purpose": "string | null",
    "requested_amount": "number | null",
    "requested_tenure_months": "integer | null",
    "consent_status": "pending | granted | declined | revoked",
    "consent_text": "string | null",
    "consent_timestamp": "string | null",
    "autofill_confidence": "number | null",
    "review_status": "draft | needs_review | reviewed | locked"
  },
  "extracted_signals": [
    {
      "signal_type": "income | employment | purpose | consent | declared_age | estimated_age | age_mismatch | geo_mismatch | device_risk | fraud_flag | llm_red_flag | bureau_summary | offer_hint",
      "source": "stt | cv | bureau | llm | rules | frontend | system",
      "confidence": "number | null",
      "evidence_ref": "string | null"
    }
  ],
  "llm_classification": {
    "persona": "stable_salaried | cashflow_sensitive | credit_rebuilder | thin_file_emerging | self_employed_growth | unclear",
    "intent_summary": "string",
    "normalized_fields": {},
    "confidence_indicators": {}
  }
}
```

### Error responses
- `400 invalid_request`: Invalid linkage or malformed CV payload.
- `404 session_not_found`: Unknown session.
- `409 transcript_missing`: Transcript not finalized yet.
- `422 extraction_failed`: Required fields could not be extracted reliably.

### Internal services called
- `transcript_extractor_service`
- `cv_wrapper_service`
- `llm_classification_service`
- `application_service`
- `signal_service`
- `audit_service`

## `POST /assessment/run`

### Description
Runs bureau lookup, risk scoring, deterministic policy checks, and offer generation.

### Request body
```json
{
  "application_id": "string",
  "policy_version": "string | null",
  "bureau_request": {
    "mode": "synthetic",
    "customer_ref": "string | null"
  },
  "assessment_options": {
    "generate_offers": true,
    "allow_manual_review_outcome": true
  }
}
```

### Response body
```json
{
  "application_id": "string",
  "bureau_profile": {
    "bureau_score": "integer | null",
    "delinquency_count": "integer",
    "active_loan_count": "integer",
    "historical_defaults": "integer",
    "bureau_vintage_months": "integer | null",
    "synthetic_profile_tier": "thin_file | new_to_credit | near_prime | prime | stressed"
  },
  "risk_assessment": {
    "policy_version": "string",
    "risk_score": "number",
    "propensity_score": "number",
    "risk_band": "low | medium | high | very_high",
    "decision_status": "eligible | conditionally_eligible | ineligible | manual_review",
    "fraud_flags": [],
    "policy_hits": [],
    "decision_explanations": []
  },
  "offers": [
    {
      "offer_id": "string",
      "offer_rank": "integer",
      "eligible_min_amount": "number",
      "eligible_max_amount": "number",
      "tenure_options": [],
      "interest_rate_range": {
        "min_apr": "number",
        "max_apr": "number"
      },
      "emi_options": [],
      "offer_rationale": []
    }
  ]
}
```

### Error responses
- `400 invalid_request`: Missing `application_id`.
- `404 application_not_found`: Unknown application.
- `409 consent_missing`: Consent is not granted.
- `422 policy_evaluation_failed`: Required fields are missing for deterministic assessment.

### Internal services called
- `bureau_service`
- `risk_scoring_service`
- `rule_engine_service`
- `offer_generation_service`
- `audit_service`

## `GET /application/{id}`

### Description
Returns the full demo summary for review, including transcript, signals, assessment, offers, audit trail, and artifact references.

### Path parameters
```json
{
  "id": "string"
}
```

### Response body
```json
{
  "application": {
    "application_id": "string",
    "session_id": "string",
    "full_name": "string | null",
    "declared_age": "integer | null",
    "estimated_age": "number | null",
    "employment_type": "string | null",
    "employer_name": "string | null",
    "monthly_income_declared": "number | null",
    "loan_purpose": "string | null",
    "requested_amount": "number | null",
    "requested_tenure_months": "integer | null",
    "consent_status": "pending | granted | declined | revoked",
    "autofill_confidence": "number | null",
    "review_status": "draft | needs_review | reviewed | locked"
  },
  "session": {
    "session_id": "string",
    "link_id": "string",
    "video_provider": "daily | twilio | mock",
    "session_status": "initialized | started | in_progress | completed | abandoned | failed",
    "ip_address": "string | null",
    "device_type": "mobile | desktop | tablet | unknown",
    "network_type": "wifi | cellular | ethernet | unknown",
    "geo_permission_status": "prompted | granted | denied | unavailable"
  },
  "transcript_segments": [],
  "signals": [],
  "bureau_profile": {},
  "llm_classification": {},
  "risk_assessment": {},
  "offers": [],
  "artifacts": [],
  "audit_events": []
}
```

### Error responses
- `404 application_not_found`: No application exists for the supplied ID.
- `500 summary_fetch_failed`: Unexpected aggregation failure.

### Internal services called
- `application_query_service`
- `artifact_service`
- `audit_service`
- `transcript_service`

## Internal Contract Notes
- Transcript extraction must return strict fields and field-level confidence.
- LLM output is advisory and must be validated against a local JSON schema before persistence.
- The rule engine is authoritative for `decision_status`, `policy_hits`, `rejection_reasons`, and `offer_constraints`.
- Offer generation can consume LLM hints only where the policy explicitly allows them.
