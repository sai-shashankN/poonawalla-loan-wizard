# Live Demo Walkthrough

Target duration: about 5 minutes.

## 1. Reset and seed

### What to click
- Call `POST /admin/reset`.
- Call `POST /admin/seed-demo`.
- Open the returned `summary_path`.

### What to say
- "I am resetting the prototype so the judges are seeing a known state, not stale data from an earlier run."
- "Now I seed a complete end-to-end case plus edge scenarios in one call."

### Expected outcome
- Clean dashboard opens directly on a completed application summary.

### Fallback line
- "Even if capture fails in a live run, the demo-safe seeding path still proves the full audit, decision, and dashboard experience."

## 2. Show application and session evidence

### What to click
- Stay on the `Application Review` tab.
- Point to the `Application Overview` and `Session Metadata` cards.

### What to say
- "The flow starts from a secure campaign link and every downstream artifact ties back to that session."
- "We capture consent, employment, income, purpose, geo permission status, IP, device, and timing."

### Expected outcome
- Reviewer sees declared fields, session metadata, recording URI, and consent timestamp.

### Fallback line
- "If the real browser capture is unavailable, the seeded summary still shows the exact evidence model we persist."

## 3. Walk the transcript and extracted signals

### What to click
- Scroll the `Transcript Viewer`.
- Highlight the `Signals Panel`.

### What to say
- "The transcript is the evidence backbone. Signals are linked back to transcript segments, CV outputs, frontend metadata, or rules."
- "This is where the prototype stays explainable rather than acting like a black box."

### Expected outcome
- Transcript segments and color-coded signals are visible.

### Fallback line
- "If STT or CV provider APIs fail, the system falls back to mock providers and records a provider fallback audit event instead of breaking the journey."

## 4. Explain the decision and offers

### What to click
- Focus on `Risk Assessment`.
- Then show `Offer Panel`.

### What to say
- "The key design choice is that the LLM only normalizes and classifies. The deterministic rule engine owns the final decision."
- "For the happy path, the applicant is eligible and receives explainable offer ranges, tenure options, and EMI outputs."

### Expected outcome
- Decision badge, rule hits, explanations, and one or more offers are visible.

### Fallback line
- "If a judge wants a failure or borderline case, I can open seeded manual-review or ineligible scenarios immediately."

## 5. Show audit and reliability posture

### What to click
- Scroll to `Audit Trail`.
- Mention `/health`.

### What to say
- "Every critical step becomes an audit event: consent, transcript completion, LLM classification, risk completion, offer generation, and provider fallback."
- "The `/health` endpoint also shows database status and which providers are active as real, local, or mock."

### Expected outcome
- Audit timeline shows chronological events.

### Fallback line
- "The important thing for a judging environment is graceful degradation. The app hardens for demo reliability instead of assuming all third-party APIs stay healthy."

## 6. Show edge cases quickly

### What to click
- Use the `edge_cases` application IDs from `POST /admin/seed-demo`.
- Open one `conditionally_eligible`, one `manual_review`, and one `ineligible` summary path in sequence.

### What to say
- "This lets us show all decision branches without rerunning capture."
- "The difference between statuses is policy-driven and explainable, not hidden in prompt logic."

### Expected outcome
- Judges see all four statuses with different explanations.

### Fallback line
- "If time is short, I can summarize these edge cases from the seeded IDs without reopening every tab."
