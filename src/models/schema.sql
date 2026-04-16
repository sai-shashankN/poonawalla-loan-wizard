PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS campaign_link (
    link_id TEXT PRIMARY KEY,
    channel TEXT NOT NULL CHECK (channel IN ('sms', 'whatsapp', 'email', 'campaign')),
    campaign_name TEXT NOT NULL,
    issued_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    customer_ref TEXT,
    customer_name TEXT,
    customer_email TEXT,
    delivered_at TEXT,
    delivery_ref TEXT,
    status TEXT NOT NULL DEFAULT 'issued'
        CHECK (status IN ('issued', 'opened', 'joined', 'expired', 'revoked', 'delivered')),
    CHECK (expires_at > issued_at)
);

CREATE INDEX IF NOT EXISTS idx_campaign_link_status ON campaign_link(status);
CREATE INDEX IF NOT EXISTS idx_campaign_link_campaign_name ON campaign_link(campaign_name);
CREATE INDEX IF NOT EXISTS idx_campaign_link_expires_at ON campaign_link(expires_at);

CREATE TABLE IF NOT EXISTS onboarding_session (
    session_id TEXT PRIMARY KEY,
    link_id TEXT NOT NULL,
    video_provider TEXT NOT NULL CHECK (video_provider IN ('daily', 'twilio', 'mock')),
    provider_room_id TEXT NOT NULL,
    started_at TEXT NOT NULL,
    ended_at TEXT,
    session_status TEXT NOT NULL DEFAULT 'initialized'
        CHECK (session_status IN ('initialized', 'started', 'in_progress', 'completed', 'abandoned', 'failed')),
    ip_address TEXT,
    user_agent TEXT,
    device_type TEXT NOT NULL DEFAULT 'unknown' CHECK (device_type IN ('mobile', 'desktop', 'tablet', 'unknown')),
    network_type TEXT NOT NULL DEFAULT 'unknown' CHECK (network_type IN ('wifi', 'cellular', 'ethernet', 'unknown')),
    geo_lat REAL CHECK (geo_lat IS NULL OR (geo_lat BETWEEN -90.0 AND 90.0)),
    geo_lng REAL CHECK (geo_lng IS NULL OR (geo_lng BETWEEN -180.0 AND 180.0)),
    geo_accuracy_meters REAL CHECK (geo_accuracy_meters IS NULL OR geo_accuracy_meters >= 0),
    geo_permission_status TEXT NOT NULL DEFAULT 'prompted'
        CHECK (geo_permission_status IN ('prompted', 'granted', 'denied', 'unavailable')),
    recording_uri TEXT,
    FOREIGN KEY (link_id) REFERENCES campaign_link(link_id) ON UPDATE CASCADE ON DELETE RESTRICT,
    CHECK (ended_at IS NULL OR ended_at >= started_at)
);

CREATE INDEX IF NOT EXISTS idx_onboarding_session_link_id ON onboarding_session(link_id);
CREATE INDEX IF NOT EXISTS idx_onboarding_session_status ON onboarding_session(session_status);
CREATE INDEX IF NOT EXISTS idx_onboarding_session_started_at ON onboarding_session(started_at);

CREATE TABLE IF NOT EXISTS customer_application (
    application_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL UNIQUE,
    full_name TEXT,
    declared_age INTEGER CHECK (declared_age IS NULL OR (declared_age BETWEEN 18 AND 100)),
    estimated_age REAL CHECK (estimated_age IS NULL OR (estimated_age BETWEEN 0 AND 100)),
    estimated_age_confidence REAL CHECK (
        estimated_age_confidence IS NULL OR (estimated_age_confidence BETWEEN 0 AND 1)
    ),
    employment_type TEXT CHECK (
        employment_type IS NULL OR employment_type IN (
            'salaried',
            'self_employed',
            'business_owner',
            'freelancer',
            'homemaker',
            'retired',
            'student',
            'unemployed',
            'other'
        )
    ),
    employer_name TEXT,
    monthly_income_declared NUMERIC CHECK (monthly_income_declared IS NULL OR monthly_income_declared >= 0),
    loan_purpose TEXT,
    requested_amount NUMERIC CHECK (requested_amount IS NULL OR requested_amount >= 0),
    requested_tenure_months INTEGER CHECK (
        requested_tenure_months IS NULL OR requested_tenure_months > 0
    ),
    consent_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (consent_status IN ('pending', 'granted', 'declined', 'revoked')),
    consent_text TEXT,
    consent_timestamp TEXT,
    form_status TEXT NOT NULL DEFAULT 'draft'
        CHECK (form_status IN ('draft', 'confirmed', 'submitted')),
    confirmed_at TEXT,
    submitted_at TEXT,
    autofill_confidence REAL CHECK (autofill_confidence IS NULL OR (autofill_confidence BETWEEN 0 AND 1)),
    review_status TEXT NOT NULL DEFAULT 'draft'
        CHECK (review_status IN ('draft', 'needs_review', 'reviewed', 'locked')),
    FOREIGN KEY (session_id) REFERENCES onboarding_session(session_id) ON UPDATE CASCADE ON DELETE CASCADE,
    CHECK (
        consent_status <> 'granted'
        OR (consent_text IS NOT NULL AND consent_timestamp IS NOT NULL)
    )
);

CREATE INDEX IF NOT EXISTS idx_customer_application_consent_status ON customer_application(consent_status);
CREATE INDEX IF NOT EXISTS idx_customer_application_review_status ON customer_application(review_status);
CREATE INDEX IF NOT EXISTS idx_customer_application_income ON customer_application(monthly_income_declared);

CREATE TABLE IF NOT EXISTS transcript_segment (
    segment_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    speaker TEXT NOT NULL CHECK (speaker IN ('customer', 'agent', 'system', 'unknown')),
    start_ms INTEGER NOT NULL CHECK (start_ms >= 0),
    end_ms INTEGER NOT NULL CHECK (end_ms > start_ms),
    text TEXT NOT NULL,
    confidence REAL CHECK (confidence IS NULL OR (confidence BETWEEN 0 AND 1)),
    source_audio_uri TEXT,
    FOREIGN KEY (session_id) REFERENCES onboarding_session(session_id) ON UPDATE CASCADE ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_transcript_segment_session_id ON transcript_segment(session_id);
CREATE INDEX IF NOT EXISTS idx_transcript_segment_speaker ON transcript_segment(speaker);
CREATE INDEX IF NOT EXISTS idx_transcript_segment_start_ms ON transcript_segment(session_id, start_ms);

CREATE TABLE IF NOT EXISTS extracted_signal (
    signal_id TEXT PRIMARY KEY,
    application_id TEXT NOT NULL,
    signal_type TEXT NOT NULL CHECK (
        signal_type IN (
            'income',
            'employment',
            'purpose',
            'consent',
            'declared_age',
            'estimated_age',
            'age_mismatch',
            'geo_mismatch',
            'device_risk',
            'fraud_flag',
            'llm_red_flag',
            'bureau_summary',
            'offer_hint',
            'alternate_geo_accuracy',
            'alternate_device_risk',
            'alternate_confidence_stability',
            'alternate_session_behavior',
            'alternate_age_delta',
            'alternate_completeness'
        )
    ),
    value_json TEXT NOT NULL CHECK (json_valid(value_json)),
    source TEXT NOT NULL CHECK (source IN ('stt', 'cv', 'bureau', 'llm', 'rules', 'frontend', 'system')),
    confidence REAL CHECK (confidence IS NULL OR (confidence BETWEEN 0 AND 1)),
    evidence_ref TEXT,
    FOREIGN KEY (application_id) REFERENCES customer_application(application_id) ON UPDATE CASCADE ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_extracted_signal_application_id ON extracted_signal(application_id);
CREATE INDEX IF NOT EXISTS idx_extracted_signal_type ON extracted_signal(signal_type);
CREATE INDEX IF NOT EXISTS idx_extracted_signal_source ON extracted_signal(source);

CREATE TABLE IF NOT EXISTS bureau_profile (
    bureau_profile_id TEXT PRIMARY KEY,
    application_id TEXT NOT NULL UNIQUE,
    bureau_score INTEGER CHECK (bureau_score IS NULL OR (bureau_score BETWEEN 300 AND 900)),
    delinquency_count INTEGER NOT NULL DEFAULT 0 CHECK (delinquency_count >= 0),
    active_loan_count INTEGER NOT NULL DEFAULT 0 CHECK (active_loan_count >= 0),
    historical_defaults INTEGER NOT NULL DEFAULT 0 CHECK (historical_defaults >= 0),
    bureau_vintage_months INTEGER CHECK (bureau_vintage_months IS NULL OR bureau_vintage_months >= 0),
    synthetic_profile_tier TEXT NOT NULL CHECK (
        synthetic_profile_tier IN ('thin_file', 'new_to_credit', 'near_prime', 'prime', 'stressed')
    ),
    bureau_payload_json TEXT NOT NULL CHECK (json_valid(bureau_payload_json)),
    FOREIGN KEY (application_id) REFERENCES customer_application(application_id) ON UPDATE CASCADE ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_bureau_profile_application_id ON bureau_profile(application_id);
CREATE INDEX IF NOT EXISTS idx_bureau_profile_tier ON bureau_profile(synthetic_profile_tier);
CREATE INDEX IF NOT EXISTS idx_bureau_profile_score ON bureau_profile(bureau_score);

CREATE TABLE IF NOT EXISTS policy_config (
    policy_version TEXT PRIMARY KEY,
    effective_from TEXT NOT NULL,
    effective_to TEXT,
    min_age INTEGER NOT NULL CHECK (min_age BETWEEN 18 AND 100),
    max_age INTEGER NOT NULL CHECK (max_age BETWEEN 18 AND 100),
    income_floor NUMERIC NOT NULL CHECK (income_floor >= 0),
    eligible_purposes_json TEXT NOT NULL CHECK (json_valid(eligible_purposes_json)),
    exclusion_rules_json TEXT NOT NULL CHECK (json_valid(exclusion_rules_json)),
    amount_cap_rules_json TEXT NOT NULL CHECK (json_valid(amount_cap_rules_json)),
    tenure_rules_json TEXT NOT NULL CHECK (json_valid(tenure_rules_json)),
    rate_rules_json TEXT NOT NULL CHECK (json_valid(rate_rules_json)),
    manual_review_rules_json TEXT NOT NULL CHECK (json_valid(manual_review_rules_json)),
    CHECK (max_age >= min_age),
    CHECK (effective_to IS NULL OR effective_to > effective_from)
);

CREATE INDEX IF NOT EXISTS idx_policy_config_effective_from ON policy_config(effective_from);
CREATE INDEX IF NOT EXISTS idx_policy_config_effective_to ON policy_config(effective_to);

CREATE TABLE IF NOT EXISTS risk_assessment (
    risk_assessment_id TEXT PRIMARY KEY,
    application_id TEXT NOT NULL UNIQUE,
    policy_version TEXT NOT NULL,
    risk_score REAL NOT NULL CHECK (risk_score BETWEEN 0 AND 1),
    propensity_score REAL NOT NULL CHECK (propensity_score BETWEEN 0 AND 1),
    risk_band TEXT NOT NULL CHECK (risk_band IN ('low', 'medium', 'high', 'very_high')),
    ml_available INTEGER NOT NULL DEFAULT 0 CHECK (ml_available IN (0, 1)),
    ml_risk_probability REAL CHECK (ml_risk_probability IS NULL OR (ml_risk_probability BETWEEN 0 AND 1)),
    ml_propensity_probability REAL CHECK (
        ml_propensity_probability IS NULL OR (ml_propensity_probability BETWEEN 0 AND 1)
    ),
    deterministic_risk_score REAL NOT NULL DEFAULT 0 CHECK (deterministic_risk_score BETWEEN 0 AND 1),
    deterministic_propensity_score REAL NOT NULL DEFAULT 0 CHECK (
        deterministic_propensity_score BETWEEN 0 AND 1
    ),
    fraud_flags_json TEXT NOT NULL CHECK (json_valid(fraud_flags_json)),
    policy_hits_json TEXT NOT NULL CHECK (json_valid(policy_hits_json)),
    decision_status TEXT NOT NULL CHECK (
        decision_status IN ('eligible', 'conditionally_eligible', 'ineligible', 'manual_review')
    ),
    decision_explanations_json TEXT NOT NULL CHECK (json_valid(decision_explanations_json)),
    FOREIGN KEY (application_id) REFERENCES customer_application(application_id) ON UPDATE CASCADE ON DELETE CASCADE,
    FOREIGN KEY (policy_version) REFERENCES policy_config(policy_version) ON UPDATE CASCADE ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_risk_assessment_application_id ON risk_assessment(application_id);
CREATE INDEX IF NOT EXISTS idx_risk_assessment_policy_version ON risk_assessment(policy_version);
CREATE INDEX IF NOT EXISTS idx_risk_assessment_decision_status ON risk_assessment(decision_status);
CREATE INDEX IF NOT EXISTS idx_risk_assessment_risk_band ON risk_assessment(risk_band);

CREATE TABLE IF NOT EXISTS llm_classification (
    classification_id TEXT PRIMARY KEY,
    application_id TEXT NOT NULL UNIQUE,
    persona TEXT NOT NULL CHECK (
        persona IN (
            'stable_salaried',
            'cashflow_sensitive',
            'credit_rebuilder',
            'thin_file_emerging',
            'self_employed_growth',
            'unclear'
        )
    ),
    intent_summary TEXT NOT NULL,
    confidence_indicators_json TEXT NOT NULL CHECK (json_valid(confidence_indicators_json)),
    normalized_fields_json TEXT NOT NULL CHECK (json_valid(normalized_fields_json)),
    model_name TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    response_schema_version TEXT NOT NULL,
    FOREIGN KEY (application_id) REFERENCES customer_application(application_id) ON UPDATE CASCADE ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_llm_classification_application_id ON llm_classification(application_id);
CREATE INDEX IF NOT EXISTS idx_llm_classification_persona ON llm_classification(persona);
CREATE INDEX IF NOT EXISTS idx_llm_classification_model_name ON llm_classification(model_name);

CREATE TABLE IF NOT EXISTS loan_offer (
    offer_id TEXT PRIMARY KEY,
    application_id TEXT NOT NULL,
    offer_rank INTEGER NOT NULL CHECK (offer_rank >= 1),
    eligible_min_amount NUMERIC NOT NULL CHECK (eligible_min_amount >= 0),
    eligible_max_amount NUMERIC NOT NULL CHECK (eligible_max_amount >= eligible_min_amount),
    tenure_options_json TEXT NOT NULL CHECK (json_valid(tenure_options_json)),
    interest_rate_range_json TEXT NOT NULL CHECK (json_valid(interest_rate_range_json)),
    emi_options_json TEXT NOT NULL CHECK (json_valid(emi_options_json)),
    offer_rationale_json TEXT NOT NULL CHECK (json_valid(offer_rationale_json)),
    generated_at TEXT NOT NULL,
    offer_status TEXT NOT NULL DEFAULT 'generated'
        CHECK (offer_status IN ('generated', 'presented', 'accepted', 'rejected', 'expired')),
    FOREIGN KEY (application_id) REFERENCES customer_application(application_id) ON UPDATE CASCADE ON DELETE CASCADE,
    UNIQUE (application_id, offer_rank)
);

CREATE INDEX IF NOT EXISTS idx_loan_offer_application_id ON loan_offer(application_id);
CREATE INDEX IF NOT EXISTS idx_loan_offer_status ON loan_offer(offer_status);
CREATE INDEX IF NOT EXISTS idx_loan_offer_generated_at ON loan_offer(generated_at);

CREATE TABLE IF NOT EXISTS artifact (
    artifact_id TEXT PRIMARY KEY,
    application_id TEXT,
    session_id TEXT,
    artifact_type TEXT NOT NULL CHECK (
        artifact_type IN (
            'recording',
            'transcript',
            'screenshot',
            'model_input',
            'model_output',
            'report',
            'video_recording',
            'application_form_pdf',
            'campaign_email'
        )
    ),
    storage_uri TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    created_at TEXT NOT NULL,
    retention_class TEXT NOT NULL CHECK (
        retention_class IN ('demo_temp', 'audit_30d', 'audit_90d', 'audit_1y', 'legal_hold')
    ),
    checksum TEXT NOT NULL,
    FOREIGN KEY (application_id) REFERENCES customer_application(application_id) ON UPDATE CASCADE ON DELETE CASCADE,
    FOREIGN KEY (session_id) REFERENCES onboarding_session(session_id) ON UPDATE CASCADE ON DELETE CASCADE,
    CHECK (application_id IS NOT NULL OR session_id IS NOT NULL)
);

CREATE INDEX IF NOT EXISTS idx_artifact_application_id ON artifact(application_id);
CREATE INDEX IF NOT EXISTS idx_artifact_session_id ON artifact(session_id);
CREATE INDEX IF NOT EXISTS idx_artifact_type ON artifact(artifact_type);

CREATE TABLE IF NOT EXISTS audit_event (
    event_id TEXT PRIMARY KEY,
    application_id TEXT,
    session_id TEXT,
    event_type TEXT NOT NULL CHECK (
        event_type IN (
            'link_issued',
            'link_opened',
            'link_delivery_requested',
            'link_delivered',
            'link_delivery_failed',
            'session_started',
            'session_joined',
            'metadata_captured',
            'geo_permission_granted',
            'geo_permission_denied',
            'consent_prompted',
            'consent_prompt_versioned',
            'consent_captured',
            'consent_declined',
            'recording_started',
            'recording_stopped',
            'video_uploaded',
            'transcript_completed',
            'application_extracted',
            'cv_age_estimated',
            'bureau_profile_loaded',
            'llm_classified',
            'risk_assessment_completed',
            'offer_generated',
            'form_opened',
            'field_corrected',
            'form_confirmed',
            'application_submitted',
            'manual_review_requested',
            'manual_review_completed',
            'artifact_created',
            'application_summary_viewed',
            'provider_fallback',
            'dropoff_before_join',
            'dropoff_during_call'
        )
    ),
    event_ts TEXT NOT NULL,
    actor_type TEXT NOT NULL CHECK (actor_type IN ('customer', 'system', 'model', 'rule_engine', 'reviewer')),
    artifact_ref TEXT,
    payload_json TEXT NOT NULL CHECK (json_valid(payload_json)),
    checksum TEXT NOT NULL,
    FOREIGN KEY (application_id) REFERENCES customer_application(application_id) ON UPDATE CASCADE ON DELETE CASCADE,
    FOREIGN KEY (session_id) REFERENCES onboarding_session(session_id) ON UPDATE CASCADE ON DELETE CASCADE,
    FOREIGN KEY (artifact_ref) REFERENCES artifact(artifact_id) ON UPDATE CASCADE ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_audit_event_application_id ON audit_event(application_id);
CREATE INDEX IF NOT EXISTS idx_audit_event_session_id ON audit_event(session_id);
CREATE INDEX IF NOT EXISTS idx_audit_event_event_type ON audit_event(event_type);
CREATE INDEX IF NOT EXISTS idx_audit_event_event_ts ON audit_event(event_ts);
