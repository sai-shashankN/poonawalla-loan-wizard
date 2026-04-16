# Phase 11 - Repo Polish: Verification Helper and Submission Checklist

You are the executor in a two-model orchestration system. Use this prompt as the reference for a lightweight polish pass after the Phase 10 cleanup.

Read these files before editing:
- `README.md`
- `package.json`
- `Phase Prompts/README.md`

## Goals

Add two operator-friendly polish items without changing product behavior:

1. A lightweight PowerShell helper that runs the local verification checks in one command.
2. A submission-ready checklist that can be used before demos, zip exports, or sharing the project.

## Required changes

### A. Verification helper

Create a PowerShell script under `scripts/` that:
- runs `python -m pytest`
- runs `python -m compileall src`
- runs `npm run build`
- stops on the first failure
- prints clear pass/fail progress messages

It should work from the project root and be suitable for Windows/PowerShell users.

If helpful, wire it into `package.json`, but keep the script itself as the primary source of truth.

### B. Submission checklist

Create a concise markdown checklist that covers:
- local config hygiene (`.env`, secrets, artifacts)
- verification steps
- demo flow readiness
- submission packaging sanity checks

Keep it practical and specific to this repo.

### C. Docs

Update `README.md` briefly so someone onboarding to the project can discover the helper and checklist quickly.

## Acceptance criteria

- the helper script runs successfully from the project root
- the checklist is easy to scan and clearly tied to this repo
- existing build/test behavior remains unchanged

## Deliverable summary format

Return:

## Phase Summary: Repo Polish

### Built
- ...

### Decisions
- ...

### Deviations
- ...

### Open Questions
- ...

### Status: COMPLETE | BLOCKED | PARTIAL
