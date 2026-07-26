# Agentic AI Video Call-Based Loan Onboarding

Hackathon prototype for Poonawalla Fincorp: secure-link video onboarding, transcript-driven application extraction, deterministic risk decisioning, explainable offers, and an operator review dashboard. The FinGuard extension adds governed KYC/risk review, synthetic policy RAG, a mandatory human approval gate, tamper-evident audit events, and a repeatable 75-case evaluation pack.

## Quick Start

```bash
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python run.py
```

Open `http://127.0.0.1:8000/static/index.html`.

## Verification

```bash
.\scripts\verify.ps1
```

That helper runs `python -m pytest`, `python -m compileall src`, and `npm run build` in sequence and stops on the first failure.

The Vite build validates the two static HTML entrypoints at `static/index.html` and `static/form.html` without changing how FastAPI serves the prototype during normal use.

Frontend source files stay in `static/`. `npm run build` performs a Vite production build of
`static/index.html` and `static/form.html` into `dist/`, but the FastAPI app continues to serve
the prototype directly from `static/` during local development.

## Local Configuration

Copy `.env.example` to `.env` and fill in only the providers you want to enable. `.env`,
`secrets/`, local SQLite files, and generated artifacts are intentionally gitignored so the repo
can be shared safely without leaking credentials or runtime output.

Before a demo or handoff, use `SUBMISSION_CHECKLIST.md` as the final packaging and readiness pass.

## Demo Script

1. Call `POST /admin/seed-demo`.
2. Open the returned `summary_path`.
3. Review the seeded happy-path dashboard.
4. Use `edge_cases` from the response to show `eligible`, `conditionally_eligible`, `manual_review`, and `ineligible` outcomes.
5. Call `POST /admin/reset` for a clean rerun.

## Architecture Summary

- `static/index.html`: judge-facing flow and operator review dashboard
- `src/api/`: FastAPI entrypoint and route handlers
- `src/services/`: extraction, fraud, scoring, rules, offers, analytics, audit, demo fixtures
- `src/services/providers/`: Daily, Deepgram, Whisper, Rekognition, Claude, Gemini, Google Cloud, and mock provider wrappers
- `src/models/`: SQLite schema, seed policy config, and resilient DB helpers

## Features

- Secure link issuance and controlled session bootstrap
- Metadata capture: geo, IP, user agent, device, network
- Audio upload plus transcript finalization
- CV age estimation and LLM normalization with advisory-only AI boundaries
- Deterministic eligibility engine with fraud correlation and explainable offers
- Audit trail, artifacts, analytics, `/health`, demo reset, and demo seeding
- FinGuard evidence review with versioned synthetic-policy citations and injection/hallucination guardrails
- Checksum-bound named reviewer decisions; the agent cannot autonomously approve a loan or KYC outcome
- Exactly 75 deterministic evaluation cases with accuracy, citation, approval, latency, cost, and failure-mode metrics

## FinGuard

Run the reproducible evaluation pack:

```bash
python scripts/generate_finguard_cases.py
python scripts/run_finguard_evals.py
```

The report is written to `artifacts/finguard_eval_report.json` and
`artifacts/finguard_eval_report.md`. See `docs/finguard.md` for the API contract,
governance boundary, evaluation taxonomy, and reviewer workflow.

## Provider Configuration

Providers are configured through `.env`.

- `VIDEO_PROVIDER=mock|daily`
- `STT_PROVIDER=mock|deepgram|whisper|google`
- `CV_PROVIDER=mock|rekognition|google`
- `LLM_PROVIDER=mock|claude|gemini`

If a real provider throws at runtime, the backend degrades to mock mode, logs a warning, and records a `provider_fallback` audit event.

Keep `.env`, `secrets/`, and generated runtime artifacts local only. This repository includes `.env.example` as the shareable template; use `secrets/gcp-sa.json` only as an untracked local credential file.

## Supported Providers

Providers are swappable via `.env`, and any unavailable real provider automatically falls back to mock mode when credentials or SDKs are missing.

| Capability | Mock (default) | Alt (existing) | GCP |
|---|---|---|---|
| STT | MockSTTProvider | Deepgram / Whisper | Google Speech-to-Text |
| CV (age) | MockCVProvider | AWS Rekognition | Google Vision + Vertex AI Gemini |
| LLM | MockLLMProvider | Anthropic Claude | Vertex AI Gemini |
| Video | MockVideoProvider | Daily.co | — |

## Directory Structure

```text
docs/      submission docs, diagrams, demo script, validation
src/       backend code
static/    single-page demo UI
data/      SQLite DB and local artifacts
tests/     pytest coverage for pure extraction and bureau logic
```

## License Note

This repository was prepared for a hackathon submission and does not currently include a production license package.
