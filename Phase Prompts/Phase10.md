# Phase 10 - Build Wiring, Tests, and Local Hygiene Cleanup

You are the executor in a two-model orchestration system. Implement a small reliability cleanup pass for this repository.

Read these files before editing:
- `README.md`
- `package.json`
- `.gitignore`
- `static/index.html`
- `static/form.html`
- `src/services/extraction_utils.py`
- `src/services/bureau.py`

## Goals

Fix the three concrete issues identified in repo scouting:

1. `npm run build` fails because Vite cannot find an entry module.
2. The repo has effectively no automated tests.
3. Local secrets and generated runtime artifacts are not ignored robustly enough for safe sharing.

## Required changes

### A. Frontend build wiring

Make `npm run build` succeed without changing how the FastAPI app serves the prototype today.

Constraints:
- Do not rewrite the static app into React.
- Keep `static/index.html` and `static/form.html` as the source-of-truth entrypoints.
- The fix should be minimal and explicit, ideally through Vite configuration.
- If useful, include both HTML entrypoints in the build.

### B. Add meaningful tests

Create a small but real pytest suite under `tests/`.

Prefer pure-function coverage that runs fast and does not need live providers or a running server.

Good candidates include:
- `src/services/extraction_utils.py`
- `src/services/bureau.py`

At minimum, add tests that cover:
- rupee / lakh parsing behavior
- transcript extraction for consent + employment + income + purpose
- bureau fixture / provided / synthetic loading behavior where practical

Tests should be deterministic and easy to read.

### C. Local hygiene / safe sharing

Tighten `.gitignore` so common local-only files are excluded, including:
- `.env`
- Python caches
- local database / artifact outputs if appropriate
- `node_modules`
- pytest cache / temp outputs

Do not remove user data files from the working tree. Only improve ignore rules and documentation where helpful.

If needed, update `README.md` briefly so the setup/build story matches the repo reality and clarifies local secret handling.

## Acceptance criteria

- `npm run build` succeeds.
- `python -m pytest` succeeds.
- `python -m compileall src` still succeeds.
- `.gitignore` clearly protects local secrets and generated artifacts better than before.
- The repo still uses the existing static HTML files and FastAPI app flow.

## Deliverable summary format

Return:

## Phase Summary: Cleanup Pass

### Built
- ...

### Decisions
- ...

### Deviations
- ...

### Open Questions
- ...

### Status: COMPLETE | BLOCKED | PARTIAL
