from __future__ import annotations

import math
from statistics import pstdev
from typing import Any, Mapping, Sequence

from src.services.fraud_detection import AUTOMATION_MARKERS, MAX_GEO_ACCURACY_METERS, VPN_PREFIXES


def compute_alternate_data(
    application: dict,
    transcript_segments: list[dict],
    signals: list[dict],
    bureau_profile: dict | None,
) -> list[dict]:
    return [
        _alternate_geo_accuracy(application),
        _alternate_device_risk(application),
        _alternate_confidence_stability(transcript_segments),
        _alternate_session_behavior(application, transcript_segments),
        _alternate_age_delta(application),
        _alternate_completeness(application, signals, bureau_profile),
    ]


def _alternate_geo_accuracy(application: Mapping[str, Any]) -> dict[str, Any]:
    accuracy = _float_or_none(application.get("geo_accuracy_meters"))
    within_range = accuracy is not None and accuracy < MAX_GEO_ACCURACY_METERS
    confidence = 0.95 if application.get("geo_permission_status") == "granted" else 0.45
    return {
        "signal_type": "alternate_geo_accuracy",
        "value_json": {
            "geo_accuracy_meters": accuracy,
            "within_acceptable_range": within_range,
            "geo_permission_status": application.get("geo_permission_status"),
            "description": (
                "Captured location accuracy is within the compliance threshold."
                if within_range
                else "Location signal is missing or too imprecise for a strong trust signal."
            ),
            "feeds_into": ["fraud_detection", "manual_review"],
        },
        "source": "frontend",
        "confidence": confidence,
        "description": (
            "Geo capture quality based on browser precision and permission outcome."
        ),
        "feeds_into": ["fraud_detection", "manual_review"],
    }


def _alternate_device_risk(application: Mapping[str, Any]) -> dict[str, Any]:
    ip_address = str(application.get("ip_address") or "")
    user_agent = str(application.get("user_agent") or "").lower()
    device_type = str(application.get("device_type") or "unknown")
    vpn_suspected = bool(ip_address and any(ip_address.startswith(prefix) for prefix in VPN_PREFIXES))
    automation_detected = any(marker in user_agent for marker in AUTOMATION_MARKERS)
    risk_score = 0.15
    risk_score += 0.45 if vpn_suspected else 0.0
    risk_score += 0.35 if automation_detected else 0.0
    risk_score += 0.05 if device_type == "desktop" else 0.0
    risk_score = min(1.0, round(risk_score, 2))
    risk_level = "high" if risk_score >= 0.7 else "medium" if risk_score >= 0.35 else "low"
    return {
        "signal_type": "alternate_device_risk",
        "value_json": {
            "vpn_suspected": vpn_suspected,
            "automation_detected": automation_detected,
            "device_type": device_type,
            "risk_score": risk_score,
            "risk_level": risk_level,
            "description": "Composite signal from IP reputation markers, user agent traits, and device class.",
            "feeds_into": ["fraud_detection", "ml_features"],
        },
        "source": "system",
        "confidence": 0.82,
        "description": "Device and network integrity composite.",
        "feeds_into": ["fraud_detection", "ml_features"],
    }


def _alternate_confidence_stability(transcript_segments: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    confidences = [
        float(segment["confidence"])
        for segment in transcript_segments
        if segment.get("confidence") is not None
    ]
    deviation = round(pstdev(confidences), 4) if len(confidences) > 1 else 0.0
    stability_band = "stable" if deviation < 0.08 else "moderate" if deviation < 0.15 else "volatile"
    return {
        "signal_type": "alternate_confidence_stability",
        "value_json": {
            "segment_confidence_stddev": deviation,
            "segment_count": len(confidences),
            "stability_band": stability_band,
            "description": "Variance in transcript confidence across the session.",
            "feeds_into": ["manual_review", "ml_features"],
        },
        "source": "stt",
        "confidence": 0.78 if confidences else 0.3,
        "description": "Speech confidence consistency across transcript segments.",
        "feeds_into": ["manual_review", "ml_features"],
    }


def _alternate_session_behavior(
    application: Mapping[str, Any],
    transcript_segments: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    last_end_ms = max((int(segment.get("end_ms") or 0) for segment in transcript_segments), default=0)
    segment_count = len(transcript_segments)
    average_segment_ms = round(
        sum(max(0, int(segment.get("end_ms") or 0) - int(segment.get("start_ms") or 0)) for segment in transcript_segments)
        / segment_count,
        2,
    ) if segment_count else 0.0
    return {
        "signal_type": "alternate_session_behavior",
        "value_json": {
            "session_duration_ms": last_end_ms,
            "segment_count": segment_count,
            "average_segment_length_ms": average_segment_ms,
            "session_started_at": application.get("started_at"),
            "description": "Session completion and speaking-pattern summary from the captured transcript.",
            "feeds_into": ["ml_features", "display"],
        },
        "source": "system",
        "confidence": 0.74 if segment_count else 0.2,
        "description": "Behavioral summary of how the session progressed.",
        "feeds_into": ["ml_features", "display"],
    }


def _alternate_age_delta(application: Mapping[str, Any]) -> dict[str, Any]:
    declared_age = _float_or_none(application.get("declared_age"))
    estimated_age = _float_or_none(application.get("estimated_age"))
    delta = None
    direction = "unavailable"
    if declared_age is not None and estimated_age is not None:
        delta = round(abs(declared_age - estimated_age), 2)
        if math.isclose(declared_age, estimated_age, abs_tol=0.5):
            direction = "aligned"
        elif estimated_age > declared_age:
            direction = "cv_higher"
        else:
            direction = "cv_lower"
    return {
        "signal_type": "alternate_age_delta",
        "value_json": {
            "declared_age": declared_age,
            "estimated_age": estimated_age,
            "age_delta": delta,
            "direction": direction,
            "description": "Difference between declared age and computer-vision estimate.",
            "feeds_into": ["fraud_detection", "manual_review"],
        },
        "source": "system",
        "confidence": _float_or_none(application.get("estimated_age_confidence")) or 0.35,
        "description": "Age-consistency delta between declared and observed values.",
        "feeds_into": ["fraud_detection", "manual_review"],
    }


def _alternate_completeness(
    application: Mapping[str, Any],
    signals: Sequence[Mapping[str, Any]],
    bureau_profile: Mapping[str, Any] | None,
) -> dict[str, Any]:
    signal_lookup = {str(signal.get("signal_type")) for signal in signals}
    manual_corrected_fields = set(application.get("manual_corrected_fields") or [])
    required_fields = {
        "employment": "employment_type",
        "income": "monthly_income_declared",
        "purpose": "loan_purpose",
        "consent": "consent_status",
    }
    auto_filled = 0
    manual_filled = 0
    filled = 0
    for signal_type, application_field in required_fields.items():
        has_value = application.get(application_field) not in {None, "", "pending"}
        if has_value:
            filled += 1
        if application_field in manual_corrected_fields:
            manual_filled += 1
        elif signal_type in signal_lookup:
            auto_filled += 1
        elif has_value:
            manual_filled += 1

    completeness_ratio = round(filled / len(required_fields), 2)
    return {
        "signal_type": "alternate_completeness",
        "value_json": {
            "required_fields_total": len(required_fields),
            "filled_fields": filled,
            "auto_filled_fields": auto_filled,
            "manual_fields": manual_filled,
            "completeness_ratio": completeness_ratio,
            "bureau_available": bool(bureau_profile),
            "description": "How much of the minimum underwriting set was auto-filled versus manually touched.",
            "feeds_into": ["ml_features", "display"],
        },
        "source": "system",
        "confidence": 0.88,
        "description": "Completeness and manual-intervention ratio for the core application set.",
        "feeds_into": ["ml_features", "display"],
    }


def _float_or_none(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
