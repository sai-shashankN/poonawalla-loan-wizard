# Phase 9 — Intelligence + Latency Story

You are the executor in a two-model orchestration system. Your job is to implement the 2 workstreams below. Read `GAP_FIX.md` for full context.

**Reference files you MUST read before writing any code:**
- `GAP_FIX.md` (Workstream 7 and 8 sections)
- `PROBLEM_STATEMENT.txt` (PS3 §2.1.6, §3.4, §3.5)
- `src/services/risk_scoring.py` (current deterministic scoring — you'll integrate ML here)
- `src/services/bureau.py` (bureau profile structure)
- `src/api/routes/application.py` (assessment flow — you'll add progress events)
- `src/api/main.py` (router mounting)
- `src/config/settings.py` (settings)
- `static/index.html` (frontend — you'll add progress UI)
- `requirements.txt`

---

## Workstream 8: ML Risk & Propensity Models (PS3 §2.1.6, §3.4)

### Problem
Current `risk_scoring.py` uses deterministic weighted formulas. PS3 §2.1.6 explicitly requires "Propensity and risk scores (ML models)". We need actual trained ML models while keeping the deterministic policy engine as final authority.

### Training Data Generation: `scripts/generate_training_data.py` (NEW)

Create a standalone script that generates synthetic training data:

```python
def generate_training_dataset(n_samples: int = 8000, seed: int = 42) -> pd.DataFrame:
```

Columns:
- `bureau_score` (300-900, biased toward mid-range)
- `delinquency_count` (0-10, skewed toward 0)
- `active_loan_count` (0-8)
- `historical_defaults` (0-5, mostly 0)
- `bureau_vintage_months` (0-240)
- `synthetic_profile_tier` (categorical: thin_file, new_to_credit, near_prime, prime, stressed)
- `monthly_income_declared` (15000-300000, log-normal)
- `declared_age` (18-75)
- `employment_type` (salaried, self_employed, business_owner, freelancer, homemaker, retired, student, unemployed, other)
- `loan_purpose` (home_renovation, education, medical, business, vehicle, debt_consolidation, other)
- `requested_amount` (50000-5000000)
- `requested_tenure_months` (6-84)
- `geo_accuracy_meters` (1-50000, skewed low)
- `age_delta` (|declared - estimated|, 0-20)
- `stt_confidence_mean` (0.5-1.0)
- `llm_red_flag_count` (0-5)
- `fraud_signal_count` (0-6)

Target labels (derived from synthetic rules with noise):
- `defaulted` (binary) — risk target:
  - P(default) ∝ f(bureau_score low, delinquency high, defaults > 0, income low, high tenure, high fraud signals)
  - Add 5-10% label noise
- `accepted_offer` (binary) — propensity target:
  - P(accept) ∝ f(reasonable rate, loan amount matches request, bureau decent, income stable, low APR)
  - Add 10-15% label noise

Save to `data/ml_training.csv`.

### Model Training: `scripts/train_ml_models.py` (NEW)

```python
# Train two models
# 1. risk_model: predicts P(default)
# 2. propensity_model: predicts P(accept_offer)
# For each: HistGradientBoostingClassifier (primary) + LogisticRegression (baseline)
# Split 80/20, report AUC on both
# Save to models/risk_model.joblib and models/propensity_model.joblib
# Save metadata (feature list, metrics, trained_at) to models/metadata.json
```

Use scikit-learn:
- `HistGradientBoostingClassifier` with max_iter=200, max_depth=6
- `LogisticRegression` with class_weight='balanced'
- Use `ColumnTransformer` + `OneHotEncoder` for categorical features
- Report ROC-AUC and Brier score for both
- Print comparison table at end
- Save via `joblib.dump()`

### Inference Service: `src/services/ml_scoring.py` (NEW)

```python
class MLScoringService:
    def __init__(self, models_dir: Path):
        # Lazy-load models. If missing, set self.available = False
    
    def score_risk(self, features: dict) -> dict:
        """Returns {p_default: float, model_name: str, available: bool}"""
    
    def score_propensity(self, features: dict) -> dict:
        """Returns {p_accept: float, model_name: str, available: bool}"""
    
    def extract_features(self, application: dict, bureau: dict, signals: list, llm: dict) -> dict:
        """Build the feature dict from application context"""
```

**Key requirements:**
- Graceful degradation: if model files missing or fail to load, `available = False` — deterministic scoring continues to work
- Feature extraction must handle missing/None values (use defaults)
- Singleton pattern via module-level instance or `@lru_cache`

### Integration: Modify `src/services/risk_scoring.py`

The function `compute_risk_scores()` should:
1. Compute deterministic scores (existing logic)
2. Try to get ML-based scores via `MLScoringService`
3. If ML available: blend or use as primary signal with deterministic as fallback
   - For `risk_score`: use ML `p_default` as the base, adjust with fraud_penalty
   - For `propensity_score`: use ML `p_accept` directly
4. If ML unavailable: use existing deterministic scores
5. Return extended `RiskScoreResult` with new fields:
   - `ml_available: bool`
   - `ml_risk_probability: float | None`
   - `ml_propensity_probability: float | None`
   - `deterministic_risk_score: float` (for comparison)
   - `deterministic_propensity_score: float`

**Hard rule from GAP_FIX.md:** ML informs scoring and personalization only. Deterministic policy rules still decide eligibility, manual review, and policy bounds. Do NOT feed ML scores into the rule engine's hard-stop logic.

### Settings: `src/config/settings.py`
Add:
```python
ML_MODELS_DIR: str = "models"
ML_ENABLED: bool = True  # If False, always use deterministic scoring
ML_RISK_WEIGHT: float = 0.7  # Blend weight for ML vs deterministic (0=deterministic only, 1=ML only)
```

### Requirements
Add to `requirements.txt`:
```
scikit-learn>=1.4
joblib>=1.3
pandas>=2.0
```

### Expose ML info in API
Modify `/assessment/run` response to include:
```json
"risk_assessment": {
  ...existing fields...,
  "ml_metadata": {
    "model_available": true,
    "ml_risk_probability": 0.23,
    "ml_propensity_probability": 0.67,
    "deterministic_risk_score": 0.28,
    "deterministic_propensity_score": 0.71,
    "blend_weight": 0.7
  }
}
```

Also update the form evidence panel (`src/api/routes/form.py`) to show ML metadata in `risk_assessment`.

### Acceptance Criteria for Workstream 8
- `scripts/generate_training_data.py` runs and creates `data/ml_training.csv` with 8000 rows
- `scripts/train_ml_models.py` trains both models, saves artifacts to `models/`, prints AUC scores
- `models/metadata.json` exists with feature list and metrics
- `/assessment/run` returns `ml_metadata` when models available
- App boots cleanly even if `models/` directory is empty (graceful degrade)
- Deterministic rule engine still decides eligibility (no ML influence on hard stops)

---

## Workstream 9: Progressive Processing Status (PS3 §3.5)

### Problem
PS3 §3.5 requires "Low latency for real-time decisioning" and "high concurrency". Current flow is batch — the user clicks a button and waits. We need progressive status updates.

### SSE Endpoint: `src/api/routes/progress.py` (NEW)

Use Server-Sent Events (simpler than WebSockets, no extra deps, works natively with browsers).

```python
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
import asyncio
import json

router = APIRouter(tags=["progress"])

# In-memory progress event store (per session)
_progress_queues: dict[str, asyncio.Queue] = {}

@router.get("/session/{session_id}/progress/stream")
async def stream_progress(session_id: str, request: Request):
    """SSE stream of progress events for a session."""
    queue = _progress_queues.setdefault(session_id, asyncio.Queue())
    
    async def event_generator():
        yield f"data: {json.dumps({'type': 'connected', 'session_id': session_id})}\n\n"
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=30.0)
                    yield f"data: {json.dumps(event)}\n\n"
                    if event.get("type") == "complete":
                        break
                except asyncio.TimeoutError:
                    yield f": keepalive\n\n"
        finally:
            _progress_queues.pop(session_id, None)
    
    return StreamingResponse(event_generator(), media_type="text/event-stream")


def publish_progress(session_id: str, stage: str, status: str, detail: dict | None = None):
    """Publish a progress event to the session's queue. Non-blocking."""
    queue = _progress_queues.get(session_id)
    if queue is None:
        return  # No active stream
    event = {
        "type": "progress",
        "stage": stage,
        "status": status,
        "timestamp": utc_now_iso(),
        "detail": detail or {},
    }
    try:
        queue.put_nowait(event)
    except asyncio.QueueFull:
        pass  # Drop if queue is full
```

### Progress Stages to Emit

Modify these endpoints to emit progress events:

**`/session/transcript/finalize`** (in `session.py`):
- `publish_progress(session_id, "transcript", "started")`
- `publish_progress(session_id, "transcript", "complete", {"segment_count": N})`

**`/application/extract`** (in `application.py`):
- `publish_progress(session_id, "extraction", "started")`
- After STT extraction: `publish_progress(session_id, "extraction", "stt_parsed")`
- After CV: `publish_progress(session_id, "extraction", "cv_complete", {"estimated_age": X})`
- After LLM: `publish_progress(session_id, "extraction", "llm_complete", {"persona": X})`
- At end: `publish_progress(session_id, "extraction", "complete", {"autofill_confidence": X})`

**`/assessment/run`** (in `application.py`):
- `publish_progress(session_id, "assessment", "started")`
- After bureau load: `publish_progress(session_id, "assessment", "bureau_loaded", {"source": ..., "tier": ...})`
- After fraud detection: `publish_progress(session_id, "assessment", "fraud_complete", {"flags": [...]})`
- After ML scoring: `publish_progress(session_id, "assessment", "ml_scored", {"ml_available": ...})`
- After rule evaluation: `publish_progress(session_id, "assessment", "rules_evaluated", {"decision": ...})`
- After offer generation: `publish_progress(session_id, "assessment", "offers_generated", {"count": N})`
- At end: `publish_progress(session_id, "assessment", "complete", {"decision_status": ...})`

**Note:** `publish_progress` should not fail the request if no subscriber exists. It's fire-and-forget.

### Frontend: Changes to `static/index.html`

Add progressive status UI:

1. **New state field:** `state.progressSource = null` (EventSource instance)

2. **New DOM section** (add to review screen or between extraction and assessment):
```html
<div class="progress-panel" id="progressPanel" style="display:none">
  <h3>Live Processing Status</h3>
  <div id="progressStages"></div>
</div>
```

3. **Connect to SSE on session start:**
```javascript
function connectProgressStream() {
  if (state.progressSource) state.progressSource.close();
  state.progressSource = new EventSource(`/session/${state.sessionId}/progress/stream`);
  state.progressSource.onmessage = (event) => {
    const data = JSON.parse(event.data);
    if (data.type === "progress") {
      renderProgressStage(data.stage, data.status, data.detail);
    }
  };
  state.progressSource.onerror = () => {
    // Silent — expected when session ends
  };
}
```

4. **`renderProgressStage()` function:** Appends/updates stages in the progress panel. Each stage shows icon + name + status + timestamp.

5. **Close stream on session end/reset.**

### Wire progress router into main.py:
- `from src.api.routes import progress`
- `app.include_router(progress.router)`

### Acceptance Criteria for Workstream 9
- `GET /session/{id}/progress/stream` returns SSE stream with `text/event-stream` content type
- Frontend opens EventSource and receives progress events
- Progress events fire during `/transcript/finalize`, `/application/extract`, `/assessment/run`
- Multiple concurrent session streams work independently (no cross-talk)
- Stream closes cleanly when session completes or client disconnects
- No blocking of request processing even if no subscriber

---

## Global Acceptance Criteria

1. `python -m compileall src/` passes with zero errors
2. App boots cleanly even without trained models (graceful degrade)
3. `pip install -r requirements.txt` succeeds with new dependencies
4. Training scripts run without errors and produce model artifacts
5. `/assessment/run` includes `ml_metadata` in response
6. SSE stream delivers events during processing
7. Frontend shows live progress stages during extraction + assessment
8. Deterministic rule engine still has final authority on eligibility decisions
9. Existing tests (if any) still pass — `POST /admin/seed-demo` still works

## Self-Review Checklist

- [ ] No circular imports
- [ ] ML scoring fails gracefully when models missing
- [ ] SSE `publish_progress()` never raises — no broken assessments if queue is full
- [ ] Training scripts are idempotent (can be re-run)
- [ ] `models/` directory created if it doesn't exist
- [ ] Feature extraction handles None/missing values
- [ ] Progress events include session_id for debugging
- [ ] ML-informed risk_score still in [0, 1] range (rule engine CHECK constraint)
