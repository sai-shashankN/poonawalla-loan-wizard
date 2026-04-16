from __future__ import annotations

import json
from typing import Any

from src.models.database import canonical_json, compute_checksum, generate_uuid, hash_token, utc_now_iso
from src.services.audit import emit_event
from src.services.fraud_detection import detect_fraud_signals
from src.services.offer_generator import generate_offers
from src.services.risk_scoring import compute_risk_scores
from src.services.rule_engine import evaluate_rules


def demo_summary_link(application_id: str) -> str:
    return f"/static/index.html?application_id={application_id}&view=review"


CONSENT_NOTICE = (
    "Please provide explicit verbal consent to Poonawalla Fincorp collecting your audio, "
    "video, location, and application details for loan onboarding, risk assessment, "
    "and offer generation."
)
CONSENT_PROMPT_VERSION = "v1-2026-04"


async def clear_demo_data(db: Any) -> None:
    for table in (
        "audit_event",
        "artifact",
        "loan_offer",
        "risk_assessment",
        "llm_classification",
        "bureau_profile",
        "extracted_signal",
        "transcript_segment",
        "customer_application",
        "onboarding_session",
        "campaign_link",
    ):
        await db.execute(f"DELETE FROM {table}")


async def seed_demo_data(db: Any) -> dict[str, str]:
    return await _seed_scenario(db, _happy_path_scenario())


async def seed_demo_edge_cases(db: Any) -> dict[str, dict[str, str]]:
    seeded: dict[str, dict[str, str]] = {}
    for scenario in (
        _happy_path_scenario(label="eligible_happy_path", campaign_name="eligible-demo"),
        _conditional_scenario(),
        _manual_review_scenario(),
        _ineligible_scenario(),
    ):
        seeded[scenario["decision_key"]] = await _seed_scenario(db, scenario)
    return seeded


def json_value(value: str) -> dict[str, Any]:
    return json.loads(value)


def _decision_explanations(
    rejection_reasons: list[dict[str, Any]],
    policy_hits: list[dict[str, Any]],
    pricing_notes: list[str],
) -> list[str]:
    explanations = [reason["message"] for reason in rejection_reasons]
    explanations.extend(hit["message"] for hit in policy_hits if hit["message"] not in explanations)
    explanations.extend(note for note in pricing_notes if note not in explanations)
    return explanations or ["Application satisfied deterministic policy checks."]


def _base_policy_config() -> dict[str, Any]:
    return {
        "policy_version": "PL_IN_PF_2026_V1",
        "min_age": 21,
        "max_age": 58,
        "income_floor": 25000,
        "eligible_purposes": [
            "debt_consolidation",
            "medical",
            "education",
            "home_improvement",
            "wedding",
            "consumer_durable",
            "business_support",
            "travel",
        ],
        "exclusion_rules": {
            "unsupported_purposes": [
                "gambling",
                "speculative_investment",
                "crypto_trading",
                "illegal_activity",
            ]
        },
        "amount_cap_rules": {
            "absolute_cap": 600000,
            "income_multiplier_by_employment": {
                "salaried": 16,
                "self_employed": 12,
                "business_owner": 12,
                "freelancer": 10,
                "other": 8,
            },
            "bureau_cap_by_score": [
                {"min_score": 780, "max_amount": 600000},
                {"min_score": 720, "max_amount": 450000},
                {"min_score": 650, "max_amount": 300000},
                {"min_score": 580, "max_amount": 150000},
            ],
        },
        "tenure_rules": {
            "default_options": [12, 18, 24, 36],
            "restricted_by_risk_band": {
                "low": [12, 18, 24, 36],
                "medium": [12, 18, 24],
                "high": [12, 18],
                "very_high": [],
            },
        },
        "rate_rules": {
            "band_adjustments": {
                "low": {"min_apr": 12.99, "max_apr": 16.49},
                "medium": {"min_apr": 16.5, "max_apr": 20.99},
                "high": {"min_apr": 21.0, "max_apr": 24.99},
            }
        },
        "manual_review_rules": {
            "age_mismatch_years": 6,
            "min_cv_confidence": 0.65,
            "low_stt_field_confidence": 0.7,
            "geo_accuracy_meters_max": 5000,
            "manual_review_red_flags": [
                "income_uncertain",
                "purpose_inconsistent",
                "script_non_cooperation",
                "multi_speaker_detected",
            ],
        },
    }


def _base_scenario(label: str, campaign_name: str) -> dict[str, Any]:
    consent_timestamp = utc_now_iso()
    return {
        "label": label,
        "decision_key": label,
        "channel": "campaign",
        "campaign_name": campaign_name,
        "customer_ref": f"demo-{label}",
        "session": {
            "video_provider": "mock",
            "provider_room_id": f"mock-room-{label}",
            "ip_address": "49.43.120.18",
            "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) DemoBrowser/1.0",
            "device_type": "desktop",
            "network_type": "wifi",
            "geo_lat": 18.5204,
            "geo_lng": 73.8567,
            "geo_accuracy_meters": 35.0,
            "geo_permission_status": "granted",
        },
        "application": {
            "full_name": "Riya Sharma",
            "declared_age": 29,
            "estimated_age": 30.0,
            "estimated_age_confidence": 0.84,
            "employment_type": "salaried",
            "employer_name": "Infosys Limited",
            "monthly_income_declared": 62000.0,
            "loan_purpose": "home_improvement",
            "requested_amount": 250000.0,
            "requested_tenure_months": 24,
            "consent_status": "granted",
            "consent_text": (
                "I consent to Poonawalla Fincorp collecting my audio, video, location, "
                "and application details for loan onboarding, risk assessment, and offer generation."
            ),
            "consent_timestamp": consent_timestamp,
            "autofill_confidence": 1.0,
            "review_status": "draft",
        },
        "llm": {
            "persona": "stable_salaried",
            "intent_summary": "Customer seeks a home_improvement loan and appears salaried.",
            "confidence_indicators": {
                "income_confidence": 0.97,
                "purpose_confidence": 0.94,
                "employment_confidence": 0.95,
                "consent_confidence": 0.99,
            },
            "normalized_fields": {
                "employment_type": "salaried",
                "loan_purpose": "home_improvement",
                "requested_amount": 250000.0,
                "requested_tenure_months": 24,
            },
            "red_flags": [],
            "model_name": "mock-llm-classifier",
            "prompt_version": "phase5-demo-seed",
        },
        "bureau_profile": {
            "bureau_score": 742,
            "delinquency_count": 1,
            "active_loan_count": 2,
            "historical_defaults": 0,
            "bureau_vintage_months": 48,
            "synthetic_profile_tier": "near_prime",
            "bureau_payload_json": {"mode": "seeded_demo", "scenario": label},
        },
        "policy_config": _base_policy_config(),
        "provider_fallback": None,
    }


def _happy_path_scenario(
    label: str = "happy_path_demo",
    campaign_name: str = "phase5-demo-happy-path",
) -> dict[str, Any]:
    scenario = _base_scenario(label, campaign_name)
    scenario["decision_key"] = "eligible"
    scenario["provider_fallback"] = {
        "provider_name": "claude",
        "fallback_provider": "mock",
        "operation": "classify",
        "error": "Seeded demo fallback to guarantee deterministic judging flow.",
    }
    return scenario


def _conditional_scenario() -> dict[str, Any]:
    scenario = _base_scenario("conditionally_eligible_demo", "conditional-demo")
    scenario["decision_key"] = "conditionally_eligible"
    scenario["application"]["full_name"] = "Aman Verma"
    scenario["application"]["monthly_income_declared"] = 42000.0
    scenario["application"]["loan_purpose"] = "education"
    scenario["application"]["requested_amount"] = 180000.0
    scenario["llm"]["intent_summary"] = "Customer seeks an education loan and appears salaried."
    scenario["llm"]["normalized_fields"]["loan_purpose"] = "education"
    scenario["llm"]["normalized_fields"]["requested_amount"] = 180000.0
    scenario["bureau_profile"] = {
        "bureau_score": 668,
        "delinquency_count": 0,
        "active_loan_count": 1,
        "historical_defaults": 0,
        "bureau_vintage_months": 12,
        "synthetic_profile_tier": "new_to_credit",
        "bureau_payload_json": {"mode": "seeded_demo", "scenario": "conditionally_eligible"},
    }
    return scenario


def _manual_review_scenario() -> dict[str, Any]:
    scenario = _base_scenario("manual_review_demo", "manual-review-demo")
    scenario["decision_key"] = "manual_review"
    scenario["application"]["full_name"] = "Neha Kulkarni"
    scenario["session"]["geo_permission_status"] = "denied"
    scenario["session"]["geo_lat"] = None
    scenario["session"]["geo_lng"] = None
    scenario["session"]["geo_accuracy_meters"] = None
    scenario["application"]["review_status"] = "needs_review"
    scenario["llm"]["intent_summary"] = "Customer seeks a home_improvement loan but geo evidence is missing."
    return scenario


def _ineligible_scenario() -> dict[str, Any]:
    scenario = _base_scenario("ineligible_demo", "ineligible-demo")
    scenario["decision_key"] = "ineligible"
    scenario["application"]["full_name"] = "Karan Singh"
    scenario["application"]["monthly_income_declared"] = 18000.0
    scenario["llm"]["intent_summary"] = "Customer seeks a home_improvement loan but income is below policy."
    return scenario


def _transcript_segments(
    session_id: str,
    full_name: str,
    declared_age: int,
    employment_type: str,
    employer_name: str,
    monthly_income_declared: float,
    loan_purpose: str,
    requested_amount: float,
    requested_tenure_months: int,
    consent_text: str,
) -> list[dict[str, Any]]:
    purpose_copy = loan_purpose.replace("_", " ")
    employment_copy = employment_type.replace("_", " ")
    return [
        {
            "segment_id": f"{session_id}-1",
            "speaker": "agent",
            "start_ms": 0,
            "end_ms": 5000,
            "text": f"Welcome {full_name}. We will complete your onboarding now.",
            "confidence": 0.99,
        },
        {
            "segment_id": f"{session_id}-2",
            "speaker": "customer",
            "start_ms": 5000,
            "end_ms": 13000,
            "text": consent_text,
            "confidence": 0.99,
        },
        {
            "segment_id": f"{session_id}-3",
            "speaker": "customer",
            "start_ms": 13000,
            "end_ms": 18000,
            "text": f"I am {employment_copy} and I work at {employer_name}.",
            "confidence": 0.95,
        },
        {
            "segment_id": f"{session_id}-4",
            "speaker": "customer",
            "start_ms": 18000,
            "end_ms": 23000,
            "text": f"My monthly take-home income is {int(monthly_income_declared):,} rupees.",
            "confidence": 0.94,
        },
        {
            "segment_id": f"{session_id}-5",
            "speaker": "customer",
            "start_ms": 23000,
            "end_ms": 29000,
            "text": f"I need the loan for {purpose_copy}.",
            "confidence": 0.93,
        },
        {
            "segment_id": f"{session_id}-6",
            "speaker": "customer",
            "start_ms": 29000,
            "end_ms": 35000,
            "text": (
                f"I am looking for about {int(requested_amount):,} rupees and "
                f"{requested_tenure_months} months would be comfortable."
            ),
            "confidence": 0.93,
        },
        {
            "segment_id": f"{session_id}-7",
            "speaker": "customer",
            "start_ms": 35000,
            "end_ms": 39000,
            "text": f"I am {declared_age} years old.",
            "confidence": 0.95,
        },
    ]


def _base_signals(
    application_id: str,
    transcript_segments: list[dict[str, Any]],
    scenario: dict[str, Any],
) -> list[dict[str, Any]]:
    segment_by_suffix = {
        segment["segment_id"].split("-")[-1]: segment["segment_id"] for segment in transcript_segments
    }
    signals = [
        {
            "signal_id": generate_uuid(),
            "application_id": application_id,
            "signal_type": "consent",
            "value_json": canonical_json(
                {"status": "granted", "text": scenario["application"]["consent_text"]}
            ),
            "source": "stt",
            "confidence": 0.99,
            "evidence_ref": segment_by_suffix["2"],
        },
        {
            "signal_id": generate_uuid(),
            "application_id": application_id,
            "signal_type": "employment",
            "value_json": canonical_json(
                {
                    "employment_type": scenario["application"]["employment_type"],
                    "employer_name": scenario["application"]["employer_name"],
                }
            ),
            "source": "stt",
            "confidence": scenario["llm"]["confidence_indicators"]["employment_confidence"],
            "evidence_ref": segment_by_suffix["3"],
        },
        {
            "signal_id": generate_uuid(),
            "application_id": application_id,
            "signal_type": "income",
            "value_json": canonical_json(
                {"monthly_income_declared": scenario["application"]["monthly_income_declared"]}
            ),
            "source": "stt",
            "confidence": scenario["llm"]["confidence_indicators"]["income_confidence"],
            "evidence_ref": segment_by_suffix["4"],
        },
        {
            "signal_id": generate_uuid(),
            "application_id": application_id,
            "signal_type": "purpose",
            "value_json": canonical_json({"loan_purpose": scenario["application"]["loan_purpose"]}),
            "source": "stt",
            "confidence": scenario["llm"]["confidence_indicators"]["purpose_confidence"],
            "evidence_ref": segment_by_suffix["5"],
        },
        {
            "signal_id": generate_uuid(),
            "application_id": application_id,
            "signal_type": "declared_age",
            "value_json": canonical_json({"declared_age": scenario["application"]["declared_age"]}),
            "source": "stt",
            "confidence": 0.95,
            "evidence_ref": segment_by_suffix["7"],
        },
        {
            "signal_id": generate_uuid(),
            "application_id": application_id,
            "signal_type": "estimated_age",
            "value_json": canonical_json(
                {
                    "estimated_age": scenario["application"]["estimated_age"],
                    "confidence": scenario["application"]["estimated_age_confidence"],
                    "frame_ref": "mock://cv/default-frame",
                }
            ),
            "source": "cv",
            "confidence": scenario["application"]["estimated_age_confidence"],
            "evidence_ref": "mock://cv/default-frame",
        },
    ]
    if abs(
        float(scenario["application"]["declared_age"]) - float(scenario["application"]["estimated_age"])
    ) > 6:
        signals.append(
            {
                "signal_id": generate_uuid(),
                "application_id": application_id,
                "signal_type": "age_mismatch",
                "value_json": canonical_json(
                    {
                        "declared_age": scenario["application"]["declared_age"],
                        "estimated_age": scenario["application"]["estimated_age"],
                    }
                ),
                "source": "system",
                "confidence": min(0.95, scenario["application"]["estimated_age_confidence"]),
                "evidence_ref": segment_by_suffix["7"],
            }
        )
    return signals


async def _seed_scenario(db: Any, scenario: dict[str, Any]) -> dict[str, str]:
    link_id = generate_uuid()
    session_id = generate_uuid()
    application_id = generate_uuid()
    now = utc_now_iso()
    recording_artifact_id = generate_uuid()
    transcript_artifact_id = generate_uuid()
    transcript_segments = _transcript_segments(
        session_id=session_id,
        full_name=scenario["application"]["full_name"],
        declared_age=scenario["application"]["declared_age"],
        employment_type=scenario["application"]["employment_type"],
        employer_name=scenario["application"]["employer_name"],
        monthly_income_declared=scenario["application"]["monthly_income_declared"],
        loan_purpose=scenario["application"]["loan_purpose"],
        requested_amount=scenario["application"]["requested_amount"],
        requested_tenure_months=scenario["application"]["requested_tenure_months"],
        consent_text=scenario["application"]["consent_text"],
    )
    recording_uri = f"local://artifacts/audio/{session_id}.webm"
    transcript_uri = f"local://artifacts/transcripts/{session_id}.json"

    await db.execute(
        """
        INSERT INTO campaign_link (
            link_id,
            channel,
            campaign_name,
            issued_at,
            expires_at,
            token_hash,
            customer_ref,
            status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 'joined')
        """,
        (
            link_id,
            scenario["channel"],
            scenario["campaign_name"],
            now,
            "2026-12-31T23:59:59Z",
            hash_token(f"demo-{scenario['label']}"),
            scenario["customer_ref"],
        ),
    )
    await db.execute(
        """
        INSERT INTO onboarding_session (
            session_id,
            link_id,
            video_provider,
            provider_room_id,
            started_at,
            ended_at,
            session_status,
            ip_address,
            user_agent,
            device_type,
            network_type,
            geo_lat,
            geo_lng,
            geo_accuracy_meters,
            geo_permission_status,
            recording_uri
        ) VALUES (?, ?, ?, ?, ?, ?, 'completed', ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            session_id,
            link_id,
            scenario["session"]["video_provider"],
            scenario["session"]["provider_room_id"],
            now,
            now,
            scenario["session"]["ip_address"],
            scenario["session"]["user_agent"],
            scenario["session"]["device_type"],
            scenario["session"]["network_type"],
            scenario["session"]["geo_lat"],
            scenario["session"]["geo_lng"],
            scenario["session"]["geo_accuracy_meters"],
            scenario["session"]["geo_permission_status"],
            recording_uri,
        ),
    )
    await db.execute(
        """
        INSERT INTO customer_application (
            application_id,
            session_id,
            full_name,
            declared_age,
            estimated_age,
            estimated_age_confidence,
            employment_type,
            employer_name,
            monthly_income_declared,
            loan_purpose,
            requested_amount,
            requested_tenure_months,
            consent_status,
            consent_text,
            consent_timestamp,
            autofill_confidence,
            review_status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            application_id,
            session_id,
            scenario["application"]["full_name"],
            scenario["application"]["declared_age"],
            scenario["application"]["estimated_age"],
            scenario["application"]["estimated_age_confidence"],
            scenario["application"]["employment_type"],
            scenario["application"]["employer_name"],
            scenario["application"]["monthly_income_declared"],
            scenario["application"]["loan_purpose"],
            scenario["application"]["requested_amount"],
            scenario["application"]["requested_tenure_months"],
            scenario["application"]["consent_status"],
            scenario["application"]["consent_text"],
            scenario["application"]["consent_timestamp"],
            scenario["application"]["autofill_confidence"],
            scenario["application"]["review_status"],
        ),
    )

    for segment in transcript_segments:
        await db.execute(
            """
            INSERT INTO transcript_segment (
                segment_id,
                session_id,
                speaker,
                start_ms,
                end_ms,
                text,
                confidence,
                source_audio_uri
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                segment["segment_id"],
                session_id,
                segment["speaker"],
                segment["start_ms"],
                segment["end_ms"],
                segment["text"],
                segment["confidence"],
                recording_uri,
            ),
        )

    for artifact_id, artifact_type, storage_uri, mime_type in (
        (recording_artifact_id, "recording", recording_uri, "audio/webm"),
        (transcript_artifact_id, "transcript", transcript_uri, "application/json"),
    ):
        await db.execute(
            """
            INSERT INTO artifact (
                artifact_id,
                application_id,
                session_id,
                artifact_type,
                storage_uri,
                mime_type,
                created_at,
                retention_class,
                checksum
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'audit_90d', ?)
            """,
            (
                artifact_id,
                application_id,
                session_id,
                artifact_type,
                storage_uri,
                mime_type,
                now,
                f"demo-checksum-{artifact_id}",
            ),
        )

    llm_payload = scenario["llm"]
    base_signals = _base_signals(application_id, transcript_segments, scenario)
    fraud_input_application = {
        "application_id": application_id,
        "session_id": session_id,
        "campaign_name": scenario["campaign_name"],
        "consent_status": scenario["application"]["consent_status"],
        "consent_text": scenario["application"]["consent_text"],
        "declared_age": scenario["application"]["declared_age"],
        "estimated_age": scenario["application"]["estimated_age"],
        "estimated_age_confidence": scenario["application"]["estimated_age_confidence"],
        "geo_permission_status": scenario["session"]["geo_permission_status"],
        "geo_accuracy_meters": scenario["session"]["geo_accuracy_meters"],
        "geo_lat": scenario["session"]["geo_lat"],
        "geo_lng": scenario["session"]["geo_lng"],
        "ip_address": scenario["session"]["ip_address"],
        "user_agent": scenario["session"]["user_agent"],
    }
    fraud_result = detect_fraud_signals(
        fraud_input_application,
        base_signals,
        llm_payload,
    )
    signals = list(base_signals)
    for red_flag in llm_payload["red_flags"]:
        signals.append(
            {
                "signal_id": generate_uuid(),
                "application_id": application_id,
                "signal_type": "llm_red_flag",
                "value_json": canonical_json({"flag": red_flag}),
                "source": "llm",
                "confidence": min(
                    [
                        confidence
                        for confidence in llm_payload["confidence_indicators"].values()
                        if confidence is not None
                    ]
                    or [0.5]
                ),
                "evidence_ref": None,
            }
        )
    for fraud_signal in fraud_result.signals:
        fraud_signal["application_id"] = application_id
        signals.append(fraud_signal)
    for signal in signals:
        await db.execute(
            """
            INSERT INTO extracted_signal (
                signal_id,
                application_id,
                signal_type,
                value_json,
                source,
                confidence,
                evidence_ref
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                signal["signal_id"],
                application_id,
                signal["signal_type"],
                signal["value_json"],
                signal["source"],
                signal["confidence"],
                signal["evidence_ref"],
            ),
        )

    await db.execute(
        """
        INSERT INTO llm_classification (
            classification_id,
            application_id,
            persona,
            intent_summary,
            confidence_indicators_json,
            normalized_fields_json,
            model_name,
            prompt_version,
            response_schema_version
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            generate_uuid(),
            application_id,
            llm_payload["persona"],
            llm_payload["intent_summary"],
            canonical_json(llm_payload["confidence_indicators"]),
            canonical_json(llm_payload["normalized_fields"]),
            llm_payload["model_name"],
            llm_payload["prompt_version"],
            "1.0",
        ),
    )

    bureau_profile = scenario["bureau_profile"]
    risk_scores = compute_risk_scores(
        scenario["application"],
        bureau_profile,
        {
            "risk_penalty": fraud_result.risk_penalty,
            "fraud_flags": fraud_result.fraud_flags,
        },
    )
    rule_result = evaluate_rules(
        {
            "application": {
                "application_id": application_id,
                "declared_age": scenario["application"]["declared_age"],
                "estimated_age": scenario["application"]["estimated_age"],
                "estimated_age_confidence": scenario["application"]["estimated_age_confidence"],
                "employment_type": scenario["application"]["employment_type"],
                "monthly_income_declared": scenario["application"]["monthly_income_declared"],
                "loan_purpose": scenario["application"]["loan_purpose"],
                "requested_amount": scenario["application"]["requested_amount"],
                "requested_tenure_months": scenario["application"]["requested_tenure_months"],
                "consent_status": scenario["application"]["consent_status"],
                "autofill_confidence": scenario["application"]["autofill_confidence"],
            },
            "bureau_profile": {
                key: value for key, value in bureau_profile.items() if key != "bureau_payload_json"
            },
            "cv_signal": {
                "estimated_age": scenario["application"]["estimated_age"],
                "confidence": scenario["application"]["estimated_age_confidence"],
            },
            "llm_classification": {
                "persona": llm_payload["persona"],
                "confidence_indicators": llm_payload["confidence_indicators"],
                "red_flags": llm_payload["red_flags"],
            },
            "frontend_signals": {
                "geo_permission_status": scenario["session"]["geo_permission_status"],
                "geo_accuracy_meters": scenario["session"]["geo_accuracy_meters"],
            },
            "fraud_signals": [
                {
                    "signal_type": signal["signal_type"],
                    "source": signal["source"],
                    "confidence": signal["confidence"],
                    "evidence_ref": signal["evidence_ref"],
                    "value": json_value(signal["value_json"]),
                }
                for signal in fraud_result.signals
            ],
            "policy_config": scenario["policy_config"],
        },
        risk_scores,
    )
    offers = generate_offers(
        decision_status=rule_result.decision_status,
        offer_constraints=rule_result.offer_constraints,
        application_preferences={
            "requested_amount": scenario["application"]["requested_amount"],
            "requested_tenure_months": scenario["application"]["requested_tenure_months"],
        },
    )
    decision_explanations = _decision_explanations(
        [reason.model_dump(mode="python") for reason in rule_result.rejection_reasons],
        [hit.model_dump(mode="python") for hit in rule_result.policy_hits],
        rule_result.offer_constraints.pricing_notes,
    )

    await db.execute(
        """
        INSERT INTO bureau_profile (
            bureau_profile_id,
            application_id,
            bureau_score,
            delinquency_count,
            active_loan_count,
            historical_defaults,
            bureau_vintage_months,
            synthetic_profile_tier,
            bureau_payload_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            generate_uuid(),
            application_id,
            bureau_profile["bureau_score"],
            bureau_profile["delinquency_count"],
            bureau_profile["active_loan_count"],
            bureau_profile["historical_defaults"],
            bureau_profile["bureau_vintage_months"],
            bureau_profile["synthetic_profile_tier"],
            canonical_json(bureau_profile["bureau_payload_json"]),
        ),
    )
    await db.execute(
        """
        INSERT INTO risk_assessment (
            risk_assessment_id,
            application_id,
            policy_version,
            risk_score,
            propensity_score,
            risk_band,
            fraud_flags_json,
            policy_hits_json,
            decision_status,
            decision_explanations_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            generate_uuid(),
            application_id,
            scenario["policy_config"]["policy_version"],
            risk_scores.risk_score,
            risk_scores.propensity_score,
            risk_scores.risk_band,
            canonical_json(fraud_result.fraud_flags),
            canonical_json([hit.model_dump(mode="python") for hit in rule_result.policy_hits]),
            rule_result.decision_status,
            canonical_json(decision_explanations),
        ),
    )
    offer_ids: list[str] = []
    for offer in offers:
        offer_payload = offer.model_dump(mode="python")
        offer_id = generate_uuid()
        offer_ids.append(offer_id)
        await db.execute(
            """
            INSERT INTO loan_offer (
                offer_id,
                application_id,
                offer_rank,
                eligible_min_amount,
                eligible_max_amount,
                tenure_options_json,
                interest_rate_range_json,
                emi_options_json,
                offer_rationale_json,
                generated_at,
                offer_status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'generated')
            """,
            (
                offer_id,
                application_id,
                offer_payload["offer_rank"],
                offer_payload["eligible_min_amount"],
                offer_payload["eligible_max_amount"],
                canonical_json(offer_payload["tenure_options"]),
                canonical_json(offer_payload["interest_rate_range"]),
                canonical_json(offer_payload["emi_options"]),
                canonical_json(offer_payload["offer_rationale"]),
                now,
            ),
        )

    await emit_event(
        event_type="link_issued",
        session_id=None,
        application_id=None,
        actor_type="system",
        payload={
            "link_id": link_id,
            "channel": scenario["channel"],
            "campaign_name": scenario["campaign_name"],
            "expires_at": "2026-12-31T23:59:59Z",
        },
    )
    await emit_event(
        event_type="link_opened",
        session_id=session_id,
        application_id=application_id,
        actor_type="customer",
        payload={
            "link_id": link_id,
            "opened_at": now,
            "entry_url": demo_summary_link(application_id),
        },
    )
    await emit_event(
        event_type="session_started",
        session_id=session_id,
        application_id=application_id,
        actor_type="system",
        payload={
            "session_id": session_id,
            "link_id": link_id,
            "video_provider": scenario["session"]["video_provider"],
            "provider_room_id": scenario["session"]["provider_room_id"],
        },
    )
    await emit_event(
        event_type="session_joined",
        session_id=session_id,
        application_id=application_id,
        actor_type="customer",
        payload={
            "session_id": session_id,
            "joined_at": now,
            "device_type": scenario["session"]["device_type"],
        },
    )
    await emit_event(
        event_type="metadata_captured",
        session_id=session_id,
        application_id=application_id,
        actor_type="system",
        payload={
            "session_id": session_id,
            "ip_address": scenario["session"]["ip_address"],
            "geo_permission_status": scenario["session"]["geo_permission_status"],
            "device_type": scenario["session"]["device_type"],
            "network_type": scenario["session"]["network_type"],
            "captured_at": now,
            "received_at": now,
        },
    )
    await emit_event(
        event_type=(
            "geo_permission_granted"
            if scenario["session"]["geo_permission_status"] == "granted"
            else "geo_permission_denied"
        ),
        session_id=session_id,
        application_id=application_id,
        actor_type="customer",
        payload=(
            {
                "session_id": session_id,
                "lat": scenario["session"]["geo_lat"],
                "lng": scenario["session"]["geo_lng"],
                "accuracy_meters": scenario["session"]["geo_accuracy_meters"],
            }
            if scenario["session"]["geo_permission_status"] == "granted"
            else {
                "session_id": session_id,
                "reason": scenario["session"]["geo_permission_status"],
            }
        ),
    )
    await emit_event(
        event_type="recording_started",
        session_id=session_id,
        application_id=application_id,
        actor_type="system",
        payload={
            "session_id": session_id,
            "recording_mode": "seeded_demo",
            "recording_uri": recording_uri,
            "started_at": now,
        },
        artifact_ref=recording_artifact_id,
    )
    await emit_event(
        event_type="recording_stopped",
        session_id=session_id,
        application_id=application_id,
        actor_type="system",
        payload={
            "session_id": session_id,
            "recording_uri": recording_uri,
            "duration_ms": 39000,
            "stopped_at": now,
        },
        artifact_ref=recording_artifact_id,
    )
    await emit_event(
        event_type="artifact_created",
        session_id=session_id,
        application_id=application_id,
        actor_type="system",
        payload={
            "artifact_id": transcript_artifact_id,
            "artifact_type": "transcript",
            "storage_uri": transcript_uri,
            "checksum": f"demo-checksum-{transcript_artifact_id}",
        },
        artifact_ref=transcript_artifact_id,
    )
    await emit_event(
        event_type="transcript_completed",
        session_id=session_id,
        application_id=application_id,
        actor_type="model",
        payload={
            "session_id": session_id,
            "provider": "mock",
            "segment_count": len(transcript_segments),
            "artifact_id": transcript_artifact_id,
        },
        artifact_ref=transcript_artifact_id,
    )
    await emit_event(
        event_type="consent_prompted",
        session_id=session_id,
        application_id=application_id,
        actor_type="system",
        payload={
            "session_id": session_id,
            "prompt_version": CONSENT_PROMPT_VERSION,
            "display_text": CONSENT_NOTICE,
        },
    )
    await emit_event(
        event_type="consent_prompt_versioned",
        session_id=session_id,
        application_id=application_id,
        actor_type="system",
        payload={
            "prompt_version": CONSENT_PROMPT_VERSION,
            "prompt_text_hash": compute_checksum(CONSENT_NOTICE),
            "displayed_at": now,
        },
    )
    await emit_event(
        event_type="consent_captured",
        session_id=session_id,
        application_id=application_id,
        actor_type="customer",
        payload={
            "application_id": application_id,
            "session_id": session_id,
            "consent_timestamp": scenario["application"]["consent_timestamp"],
            "transcript_segment_id": transcript_segments[1]["segment_id"],
            "prompt_version": CONSENT_PROMPT_VERSION,
        },
    )
    if scenario.get("provider_fallback"):
        await emit_event(
            event_type="provider_fallback",
            session_id=session_id,
            application_id=application_id,
            actor_type="system",
            payload=scenario["provider_fallback"],
        )
    await emit_event(
        event_type="cv_age_estimated",
        session_id=session_id,
        application_id=application_id,
        actor_type="model",
        payload={
            "application_id": application_id,
            "estimated_age": scenario["application"]["estimated_age"],
            "confidence": scenario["application"]["estimated_age_confidence"],
            "frame_ref": "mock://cv/default-frame",
        },
    )
    await emit_event(
        event_type="llm_classified",
        session_id=session_id,
        application_id=application_id,
        actor_type="model",
        payload={
            "application_id": application_id,
            "model_name": llm_payload["model_name"],
            "prompt_version": llm_payload["prompt_version"],
            "persona": llm_payload["persona"],
            "response_schema_version": "1.0",
        },
    )
    await emit_event(
        event_type="application_extracted",
        session_id=session_id,
        application_id=application_id,
        actor_type="system",
        payload={
            "application_id": application_id,
            "autofill_confidence": scenario["application"]["autofill_confidence"],
            "fields_completed": ["consent", "employment", "income", "purpose"],
        },
    )
    await emit_event(
        event_type="bureau_profile_loaded",
        session_id=session_id,
        application_id=application_id,
        actor_type="model",
        payload={
            "application_id": application_id,
            "bureau_score": bureau_profile["bureau_score"],
            "synthetic_profile_tier": bureau_profile["synthetic_profile_tier"],
        },
    )
    await emit_event(
        event_type="risk_assessment_completed",
        session_id=session_id,
        application_id=application_id,
        actor_type="rule_engine",
        payload={
            "application_id": application_id,
            "policy_version": scenario["policy_config"]["policy_version"],
            "decision_status": rule_result.decision_status,
            "risk_band": risk_scores.risk_band,
            "policy_hits": [hit.model_dump(mode="python") for hit in rule_result.policy_hits],
            "fraud_flags": fraud_result.fraud_flags,
        },
    )
    if rule_result.decision_status == "manual_review":
        await emit_event(
            event_type="manual_review_requested",
            session_id=session_id,
            application_id=application_id,
            actor_type="rule_engine",
            payload={
                "application_id": application_id,
                "review_reasons": decision_explanations,
                "policy_hits": [hit.model_dump(mode="python") for hit in rule_result.policy_hits],
            },
        )
    await emit_event(
        event_type="offer_generated",
        session_id=session_id,
        application_id=application_id,
        actor_type="rule_engine",
        payload={
            "application_id": application_id,
            "offer_ids": offer_ids,
            "offer_count": len(offers),
            "decision_status": rule_result.decision_status,
        },
    )

    return {
        "application_id": application_id,
        "session_id": session_id,
        "link_id": link_id,
        "summary_path": demo_summary_link(application_id),
    }
