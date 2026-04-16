# Submission Checklist

Use this before demoing, zipping, or sharing the repository.

## Local Hygiene

- [ ] `.env` contains only the provider settings needed for this run.
- [ ] `secrets/` contains only local credentials you intend to use.
- [ ] `data/app.db` and `data/artifacts/` are reset if you want a clean demo state.
- [ ] No real customer data or private recordings are sitting in `data/artifacts/`.

## Verification

- [ ] Run `.\scripts\verify.ps1` from the project root.
- [ ] Confirm `python -m pytest` passes.
- [ ] Confirm `python -m compileall src` passes.
- [ ] Confirm `npm run build` produces a fresh `dist/` output.

## Demo Readiness

- [ ] Start the app with `python run.py`.
- [ ] Open `http://127.0.0.1:8000/static/index.html`.
- [ ] Call `POST /admin/seed-demo`.
- [ ] Verify the happy-path summary opens correctly.
- [ ] Check at least one edge case outcome from the seeded `edge_cases`.
- [ ] If using real providers, confirm credentials are loaded and `/health` shows the expected provider modes.
- [ ] If demoing mock mode, confirm the flow still works without external services.

## Submission Packaging

- [ ] Include core docs: `README.md`, `PLAN.md`, `BLUEPRINT.md`, and the `docs/` folder.
- [ ] Include `Phase Prompts/` so implementation history stays traceable.
- [ ] Exclude local-only files such as `.env`, `secrets/`, `node_modules/`, `dist/`, `data/app.db`, and `data/artifacts/`.
- [ ] Recheck `.gitignore` if you added any new local outputs.
- [ ] Make sure the final package still contains `static/`, `src/`, `scripts/`, and `submission/`.

## Final Sanity Check

- [ ] README quick start still matches the repo.
- [ ] Demo flow matches the current UI and endpoints.
- [ ] No placeholder values remain in customer-facing screenshots or exported artifacts.
