from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path
from typing import Any

try:
    import joblib
except ModuleNotFoundError:  # pragma: no cover - runtime fallback only
    joblib = None

try:
    import pandas as pd
except ModuleNotFoundError:  # pragma: no cover - runtime fallback only
    pd = None


PROJECT_ROOT = Path(__file__).resolve().parents[2]
FEATURE_NAMES = [
    "bureau_score",
    "delinquency_count",
    "active_loan_count",
    "historical_defaults",
    "bureau_vintage_months",
    "synthetic_profile_tier",
    "monthly_income_declared",
    "declared_age",
    "employment_type",
    "loan_purpose",
    "requested_amount",
    "requested_tenure_months",
    "geo_accuracy_meters",
    "age_delta",
    "stt_confidence_mean",
    "llm_red_flag_count",
    "fraud_signal_count",
]
EMPLOYMENT_TYPES = {
    "salaried",
    "self_employed",
    "business_owner",
    "freelancer",
    "homemaker",
    "retired",
    "student",
    "unemployed",
    "other",
}
PURPOSE_KEYWORDS = {
    "home_renovation": ("home", "renovation", "improvement", "furniture", "repair"),
    "education": ("education", "college", "school", "fees", "tuition"),
    "medical": ("medical", "hospital", "health", "surgery", "treatment"),
    "business": ("business", "inventory", "working capital", "shop", "expansion"),
    "vehicle": ("vehicle", "car", "bike", "auto", "scooter"),
    "debt_consolidation": ("debt", "consolidation", "credit card", "repay", "loan closure"),
}
RISK_SIGNAL_TYPES = {
    "fraud_flag",
    "geo_mismatch",
    "device_risk",
    "age_mismatch",
}


class MLScoringService:
    def __init__(self, models_dir: Path):
        self.models_dir = models_dir if models_dir.is_absolute() else (PROJECT_ROOT / models_dir).resolve()
        self.available = False
        self._loaded = False
        self._risk_model: Any | None = None
        self._propensity_model: Any | None = None

    def score_risk(self, features: dict[str, Any]) -> dict[str, Any]:
        if not self._ensure_loaded() or self._risk_model is None:
            return {"p_default": None, "model_name": "unavailable", "available": False}
        probability = float(self._risk_model.predict_proba(self._feature_frame(features))[0][1])
        return {
            "p_default": round(_clamp(probability), 4),
            "model_name": "risk_model",
            "available": True,
        }

    def score_propensity(self, features: dict[str, Any]) -> dict[str, Any]:
        if not self._ensure_loaded() or self._propensity_model is None:
            return {"p_accept": None, "model_name": "unavailable", "available": False}
        probability = float(self._propensity_model.predict_proba(self._feature_frame(features))[0][1])
        return {
            "p_accept": round(_clamp(probability), 4),
            "model_name": "propensity_model",
            "available": True,
        }

    def extract_features(
        self,
        application: dict[str, Any],
        bureau: dict[str, Any],
        signals: list[dict[str, Any]],
        llm: dict[str, Any],
    ) -> dict[str, Any]:
        declared_age = _safe_float(application.get("declared_age"), 30.0)
        estimated_age = _safe_float(
            application.get("estimated_age") or _extract_signal_value(signals, "estimated_age", "estimated_age"),
            declared_age,
        )
        stt_confidences = [
            _safe_float(signal.get("confidence"))
            for signal in signals
            if signal.get("signal_type") in {"income", "employment", "purpose", "consent"}
            and signal.get("confidence") is not None
        ]
        red_flags = llm.get("red_flags") or [
            signal.get("value", {}).get("flag")
            for signal in signals
            if signal.get("signal_type") == "llm_red_flag"
        ]
        red_flag_count = len([flag for flag in red_flags if flag])
        fraud_signal_count = len(
            {
                signal.get("signal_type")
                for signal in signals
                if signal.get("signal_type") in RISK_SIGNAL_TYPES
            }
        )
        employment_type = _normalize_employment(application.get("employment_type"))
        loan_purpose = _normalize_purpose(application.get("loan_purpose"))
        geo_accuracy = _safe_float(application.get("geo_accuracy_meters"), 250.0)
        bureau_score = _safe_float(bureau.get("bureau_score"), 650.0)
        tier = str(bureau.get("synthetic_profile_tier") or _tier_from_score(bureau_score))

        return {
            "bureau_score": bureau_score,
            "delinquency_count": _safe_float(bureau.get("delinquency_count"), 0.0),
            "active_loan_count": _safe_float(bureau.get("active_loan_count"), 0.0),
            "historical_defaults": _safe_float(bureau.get("historical_defaults"), 0.0),
            "bureau_vintage_months": _safe_float(bureau.get("bureau_vintage_months"), 6.0),
            "synthetic_profile_tier": tier,
            "monthly_income_declared": _safe_float(application.get("monthly_income_declared"), 30000.0),
            "declared_age": declared_age,
            "employment_type": employment_type,
            "loan_purpose": loan_purpose,
            "requested_amount": _safe_float(application.get("requested_amount"), 150000.0),
            "requested_tenure_months": _safe_float(application.get("requested_tenure_months"), 24.0),
            "geo_accuracy_meters": geo_accuracy,
            "age_delta": abs(declared_age - estimated_age),
            "stt_confidence_mean": (
                round(sum(stt_confidences) / len(stt_confidences), 4) if stt_confidences else 0.78
            ),
            "llm_red_flag_count": float(red_flag_count),
            "fraud_signal_count": float(fraud_signal_count),
        }

    def _ensure_loaded(self) -> bool:
        if self._loaded:
            return self.available

        if joblib is None or pd is None:
            self.available = False
            return False

        risk_path = self.models_dir / "risk_model.joblib"
        propensity_path = self.models_dir / "propensity_model.joblib"
        if not risk_path.exists() or not propensity_path.exists():
            self.available = False
            return False

        try:
            self._risk_model = joblib.load(risk_path)
            self._propensity_model = joblib.load(propensity_path)
        except Exception:
            self._risk_model = None
            self._propensity_model = None
            self.available = False
            return False

        self._loaded = True
        self.available = True
        return True

    def _feature_frame(self, features: dict[str, Any]) -> pd.DataFrame:
        return pd.DataFrame([{name: features.get(name) for name in FEATURE_NAMES}], columns=FEATURE_NAMES)


@lru_cache(maxsize=8)
def get_ml_scoring_service(models_dir: str | Path) -> MLScoringService:
    return MLScoringService(Path(models_dir))


def _safe_float(value: Any, default: float | None = None) -> float:
    try:
        if value is None or value == "":
            raise ValueError
        return float(value)
    except (TypeError, ValueError):
        return 0.0 if default is None else default


def _extract_signal_value(signals: list[dict[str, Any]], signal_type: str, key: str) -> Any:
    for signal in signals:
        if signal.get("signal_type") != signal_type:
            continue
        payload = signal.get("value")
        if isinstance(payload, dict):
            return payload.get(key)
    return None


def _normalize_employment(value: Any) -> str:
    normalized = str(value or "").strip().lower()
    return normalized if normalized in EMPLOYMENT_TYPES else "other"


def _normalize_purpose(value: Any) -> str:
    normalized = str(value or "").strip().lower()
    if not normalized:
        return "other"
    if normalized in PURPOSE_KEYWORDS:
        return normalized
    for canonical, keywords in PURPOSE_KEYWORDS.items():
        if any(keyword in normalized for keyword in keywords):
            return canonical
    return "other"


def _tier_from_score(score: float) -> str:
    if score >= 760:
        return "prime"
    if score >= 700:
        return "near_prime"
    if score >= 660:
        return "new_to_credit"
    if score >= 620:
        return "thin_file"
    return "stressed"


def _clamp(value: float) -> float:
    if math.isnan(value):
        return 0.0
    return max(0.0, min(1.0, value))
