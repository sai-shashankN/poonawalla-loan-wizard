from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from src.models.database import canonical_json, generate_uuid


EXPECTED_CONSENT_KEYWORDS = (
    "consent",
    "audio",
    "video",
    "location",
    "loan",
    "risk assessment",
    "offer",
)
LOW_CONFIDENCE_THRESHOLD = 0.70
MIN_CV_CONFIDENCE = 0.65
MAX_GEO_ACCURACY_METERS = 5000.0
INDIA_BOUNDS = {
    "min_lat": 6.0,
    "max_lat": 37.6,
    "min_lng": 68.0,
    "max_lng": 97.5,
}
REGION_HINTS = {
    "mumbai": (19.0760, 72.8777),
    "pune": (18.5204, 73.8567),
    "delhi": (28.6139, 77.2090),
    "bangalore": (12.9716, 77.5946),
    "bengaluru": (12.9716, 77.5946),
    "hyderabad": (17.3850, 78.4867),
    "chennai": (13.0827, 80.2707),
    "kolkata": (22.5726, 88.3639),
}
VPN_PREFIXES = (
    "34.",
    "35.",
    "52.",
    "54.",
    "104.",
    "172.64.",
    "172.65.",
    "172.66.",
    "198.51.100.",
    "203.0.113.",
)
AUTOMATION_MARKERS = (
    "headless",
    "playwright",
    "puppeteer",
    "selenium",
    "phantomjs",
    "curl/",
    "python-requests",
    "postmanruntime",
)


@dataclass(slots=True)
class FraudDetectionResult:
    signals: list[dict[str, Any]]
    fraud_flags: list[str]
    risk_penalty: float
    unique_flag_count: int


def detect_fraud_signals(
    application: Mapping[str, Any],
    existing_signals: Sequence[Mapping[str, Any]],
    llm_record: Mapping[str, Any] | None = None,
) -> FraudDetectionResult:
    llm_record = llm_record or {}
    signals: list[dict[str, Any]] = []
    fraud_flag_codes: list[str] = []

    geo_signal = _geo_mismatch_signal(application)
    if geo_signal:
        signals.append(geo_signal)
        fraud_flag_codes.append("geo_mismatch")

    age_signal = _age_mismatch_signal(application, existing_signals)
    if age_signal:
        signals.append(age_signal)
        fraud_flag_codes.append("age_mismatch")

    consent_signal = _consent_signal(application, existing_signals)
    if consent_signal:
        signals.append(consent_signal)
        fraud_flag_codes.append("consent")

    low_confidence_signal = _low_confidence_signal(existing_signals, llm_record)
    if low_confidence_signal:
        signals.append(low_confidence_signal)
        fraud_flag_codes.append("low_confidence")

    device_signal = _device_risk_signal(application)
    if device_signal:
        signals.append(device_signal)
        fraud_flag_codes.append("device_risk")

    unique_flag_codes = sorted(set(fraud_flag_codes))
    if len(unique_flag_codes) >= 2:
        signals.append(_multi_signal_correlation(unique_flag_codes, signals))
        unique_flag_codes.append("multi_signal_correlation")

    unique_flag_count = len(set(unique_flag_codes))
    risk_penalty = min(0.3, 0.06 * unique_flag_count)
    if "multi_signal_correlation" in unique_flag_codes:
        risk_penalty = min(0.35, risk_penalty + 0.05)

    return FraudDetectionResult(
        signals=signals,
        fraud_flags=sorted(set(unique_flag_codes)),
        risk_penalty=round(risk_penalty, 3),
        unique_flag_count=unique_flag_count,
    )


def fraud_signal_types() -> set[str]:
    return {"geo_mismatch", "age_mismatch", "consent", "device_risk", "fraud_flag"}


def _signal(
    signal_type: str,
    value: Mapping[str, Any],
    source: str,
    confidence: float | None,
    evidence_ref: str | None,
) -> dict[str, Any]:
    return {
        "signal_id": generate_uuid(),
        "signal_type": signal_type,
        "value_json": canonical_json(dict(value)),
        "source": source,
        "confidence": confidence,
        "evidence_ref": evidence_ref,
    }


def _geo_mismatch_signal(application: Mapping[str, Any]) -> dict[str, Any] | None:
    permission = str(application.get("geo_permission_status") or "unavailable")
    accuracy = application.get("geo_accuracy_meters")
    lat = application.get("geo_lat")
    lng = application.get("geo_lng")
    campaign_name = str(application.get("campaign_name") or "").lower()
    reasons: list[str] = []

    if permission != "granted":
        reasons.append(f"geo_permission_{permission}")
    if accuracy is None or float(accuracy) > MAX_GEO_ACCURACY_METERS:
        reasons.append("geo_accuracy_low")
    if lat is None or lng is None:
        reasons.append("geo_coordinates_missing")
    elif not _within_india(float(lat), float(lng)):
        reasons.append("outside_service_area")

    region_keyword = next((key for key in REGION_HINTS if key in campaign_name), None)
    if region_keyword and lat is not None and lng is not None:
        expected_lat, expected_lng = REGION_HINTS[region_keyword]
        distance_km = _haversine_km(float(lat), float(lng), expected_lat, expected_lng)
        if distance_km > 400:
            reasons.append(f"campaign_region_mismatch:{region_keyword}")

    if not reasons:
        return None

    confidence = 0.92 if "outside_service_area" in reasons else 0.82
    return _signal(
        signal_type="geo_mismatch",
        value={
            "reasons": reasons,
            "geo_permission_status": permission,
            "geo_accuracy_meters": accuracy,
            "geo_lat": lat,
            "geo_lng": lng,
        },
        source="frontend",
        confidence=confidence,
        evidence_ref=str(application.get("session_id") or ""),
    )


def _age_mismatch_signal(
    application: Mapping[str, Any],
    existing_signals: Sequence[Mapping[str, Any]],
) -> dict[str, Any] | None:
    declared_age = application.get("declared_age")
    estimated_age = application.get("estimated_age")
    estimated_confidence = application.get("estimated_age_confidence")
    if (
        declared_age is None
        or estimated_age is None
        or estimated_confidence is None
        or float(estimated_confidence) < MIN_CV_CONFIDENCE
        or abs(float(declared_age) - float(estimated_age)) <= 6
    ):
        return None

    evidence_ref = next(
        (
            signal.get("evidence_ref")
            for signal in existing_signals
            if signal.get("signal_type") in {"declared_age", "estimated_age"}
            and signal.get("evidence_ref")
        ),
        None,
    )
    return _signal(
        signal_type="age_mismatch",
        value={
            "declared_age": declared_age,
            "estimated_age": estimated_age,
            "difference_years": round(abs(float(declared_age) - float(estimated_age)), 1),
            "cv_confidence": estimated_confidence,
        },
        source="system",
        confidence=min(0.99, round(float(estimated_confidence), 2)),
        evidence_ref=evidence_ref,
    )


def _consent_signal(
    application: Mapping[str, Any],
    existing_signals: Sequence[Mapping[str, Any]],
) -> dict[str, Any] | None:
    consent_status = str(application.get("consent_status") or "pending")
    consent_text = str(application.get("consent_text") or "")
    missing_keywords = [
        keyword for keyword in EXPECTED_CONSENT_KEYWORDS if keyword not in consent_text.lower()
    ]
    if consent_status == "granted" and not missing_keywords:
        return None

    evidence_ref = next(
        (
            signal.get("evidence_ref")
            for signal in existing_signals
            if signal.get("signal_type") == "consent" and signal.get("evidence_ref")
        ),
        None,
    )
    return _signal(
        signal_type="consent",
        value={
            "status": consent_status,
            "missing_keywords": missing_keywords,
            "valid_text": not missing_keywords,
        },
        source="system",
        confidence=0.98,
        evidence_ref=evidence_ref,
    )


def _low_confidence_signal(
    existing_signals: Sequence[Mapping[str, Any]],
    llm_record: Mapping[str, Any],
) -> dict[str, Any] | None:
    low_fields: dict[str, float] = {}
    evidence_refs: list[str] = []
    tracked_signal_fields = {
        "income": "income",
        "employment": "employment",
        "purpose": "purpose",
        "consent": "consent",
        "declared_age": "declared_age",
    }

    for signal in existing_signals:
        signal_type = str(signal.get("signal_type") or "")
        confidence = signal.get("confidence")
        if (
            signal_type in tracked_signal_fields
            and confidence is not None
            and float(confidence) < LOW_CONFIDENCE_THRESHOLD
        ):
            low_fields[tracked_signal_fields[signal_type]] = round(float(confidence), 2)
            if signal.get("evidence_ref"):
                evidence_refs.append(str(signal["evidence_ref"]))

    for field_name, confidence in (llm_record.get("confidence_indicators") or {}).items():
        if confidence is not None and float(confidence) < LOW_CONFIDENCE_THRESHOLD:
            normalized = str(field_name).replace("_confidence", "")
            low_fields[normalized] = round(float(confidence), 2)

    if not low_fields:
        return None

    return _signal(
        signal_type="fraud_flag",
        value={
            "category": "low_confidence_extraction",
            "fields": low_fields,
            "manual_review": True,
        },
        source="system",
        confidence=round(min(low_fields.values()), 2),
        evidence_ref=",".join(sorted(set(evidence_refs))) if evidence_refs else None,
    )


def _device_risk_signal(application: Mapping[str, Any]) -> dict[str, Any] | None:
    ip_address = str(application.get("ip_address") or "")
    user_agent = str(application.get("user_agent") or "")
    reasons: list[str] = []

    if ip_address and any(ip_address.startswith(prefix) for prefix in VPN_PREFIXES):
        reasons.append("datacenter_ip_prefix")
    lowered_user_agent = user_agent.lower()
    if any(marker in lowered_user_agent for marker in AUTOMATION_MARKERS):
        reasons.append("automation_user_agent")

    if not reasons:
        return None

    return _signal(
        signal_type="device_risk",
        value={
            "ip_address": ip_address or None,
            "user_agent": user_agent or None,
            "reasons": reasons,
        },
        source="system",
        confidence=0.88,
        evidence_ref=str(application.get("session_id") or ""),
    )


def _multi_signal_correlation(
    fraud_flag_codes: Sequence[str],
    signals: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    evidence_refs = sorted(
        {
            str(signal.get("evidence_ref"))
            for signal in signals
            if signal.get("evidence_ref")
        }
    )
    return _signal(
        signal_type="fraud_flag",
        value={
            "category": "multi_signal_correlation",
            "correlated_flags": sorted(set(fraud_flag_codes)),
            "severity": "high",
            "manual_review": True,
        },
        source="rules",
        confidence=0.95,
        evidence_ref=",".join(evidence_refs) if evidence_refs else None,
    )


def _within_india(lat: float, lng: float) -> bool:
    return (
        INDIA_BOUNDS["min_lat"] <= lat <= INDIA_BOUNDS["max_lat"]
        and INDIA_BOUNDS["min_lng"] <= lng <= INDIA_BOUNDS["max_lng"]
    )


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    radius_km = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lng / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return radius_km * c
