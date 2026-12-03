# DuCO-Agent — Project Handover and Continuation Guide

This document records the repository state inspected on **2026-12-04**, including the intake upload work and the five-part context reorganization. It distinguishes project requirements from code that exists in this checkout. When this guide conflicts with the live repository, inspect the code and Git state and update the documentation rather than relying on an old status claim.

## 1. Project overview

**Repository:** `duco-agent-ai-assessment`  
**Product:** DuCO-Agent (Dual-Coverage Coordination-of-Benefits Agent)

The project is a demo of coordinating two fictional health insurance policies for a Mumbai couple, Priya and Aarav Sen. It models payer order, calculates estimated payments and patient responsibility using mock policy configuration, and prepares insurer-specific pre-authorization letter drafts.

The project specification describes a broader multimodal agent: image and PDF intake, clinical extraction, mock insurer calls, configurable COB reasoning, deterministic calculations, validation, human review, PDF letters, a visual cost flow, and synthesized audio. Several of those are still specification or follow-up work, not implemented behavior.

## 2. Scenario and supplied facts

- **Aarav Sen:** planned ACL reconstruction and meniscus procedure. The estimate has CPT 29888 for ₹3,50,000 and CPT 29881 for ₹1,00,000, total ₹4,50,000.
- **Priya Sen:** PT invoice for ₹30,000. No confirmed ICD-10 diagnosis or PT coverage is provided in the mock policies.
- **Plans:** Plan A is Insurer1, with Priya as policyholder and Aarav as dependent. Plan B is Insurer2, with Aarav as policyholder and Priya as dependent.
- The mock policies use fictional configured rules. In the checked configuration, the policyholder's plan is primary. This yields Insurer2 then Insurer1 for Aarav and Insurer1 then Insurer2 for Priya. This is a mock result, not real insurance guidance.
- The committed mock scenario oracle records Aarav's estimate as ₹4,50,000, primary payment ₹3,52,000, secondary payment ₹68,600, and patient responsibility ₹29,400. Priya's final OOP is `cannot_determine` because the ICD-10 and PT coverage are missing. These are oracle values from the fictional configuration, not actual insurer terms.

The three image/PDF scenario inputs are **not present** in `mock_data/inputs/`. Only `user_query.txt` is present. The workflow currently supplies the claims as fixed demo data; it does not extract these facts from user-uploaded files.

## 3. Architecture and implemented components

### Backend

- Python 3 with FastAPI; app setup and health routes are in `backend/main.py`.
- `backend/api/cases.py` exposes case creation, run, read, checkpoint resolution, document upload, letter text, and audio transcript routes under `/api/cases`.
- `backend/api/mock_insurers.py` exposes fictional policy, member, coverage, eligibility, benefits, COB, preauthorization, and claim endpoints. It supports scenario headers for mock failures/statuses.
- `backend/models/state.py` defines Pydantic case state, plan steps, checkpoints, validations, audit events, and provenance classes.
- `backend/agents/orchestrator.py` runs the demo workflow: intake with fixed Sen claims, extraction validation, COB decisions from JSON policy files, deterministic calculations, and two pre-auth draft summaries. It simulates low-confidence retry and total mismatch cases.
- `backend/services/cob.py` evaluates configured ordering rules.
- `backend/services/calculation.py` and `money.py` compute with integer paise and basis points; calculation status and invariant checks are returned with the breakdown.
- `backend/services/extraction.py` provides file validation/classification, a configured CPT reference, UTF-8 text extraction, searchable PDF text extraction through PyMuPDF, and PNG/JPEG OCR through pytesseract/Pillow when Tesseract is installed.
- `POST /api/cases/{case_id}/documents` accepts one multipart file, validates it, extracts available text, and adds a source record to in-memory case state. It does not yet map text to structured claim fields; confidence remains `null`, and scanned-PDF OCR is not supported.
- `backend/services/outputs.py` returns plain text pre-auth drafts and an audio briefing transcript. PDF rendering and audio synthesis are not present.

The case store in `backend/api/cases.py` is a process-local dictionary. It is not persistent, and the current workflow reads policy JSON directly rather than orchestrating all lookups through the mock insurer HTTP endpoints.

### Frontend

`frontend/` is a Next.js, React, and TypeScript app. `frontend/src/app/page.tsx` can attach multiple documents to a case before starting the Sen demo, toggle low-confidence and mismatch simulations, show the numeric claim breakdown and human checkpoint, view letter drafts, show the transcript, and inspect the audit trail. Uploaded text is retained but does not drive the fixed demo calculations. The dashboard does not draw the specified Sankey/stepped cost-flow visualization.

### Mock data and configuration

- `mock_data/policies/insurer1_plan_a.json` and `insurer2_plan_b.json` hold fictional coverage and COB parameters.
- `mock_data/expected_outputs/sen_scenario_oracle.json` records expected demo results.
- `mock_data/inputs/user_query.txt` holds the scenario request.
- `.env.example` has placeholder backend, OpenAI, and database settings. Current code does not establish that an LLM or database is wired in.
- The intake dependencies (`python-multipart`, `Pillow`, `PyMuPDF`, `pytesseract`, and `httpx`) are listed in `backend/requirements.txt` and were installed into this checkout's ignored `backend/venv` for the test run. The Tesseract executable is not installed, so real image OCR was not exercised.

## 4. Repository map

```text
backend/
  agents/orchestrator.py       Demo workflow and conditional routing
  api/cases.py                 In-memory case API and output routes
  api/mock_insurers.py         Fictional insurer API routes
  models/state.py              Typed shared workflow state
  services/                    Calculation, COB, extraction validation, outputs
  tests/                       Unit and integration test modules
frontend/
  src/app/                     Next.js dashboard
  AGENTS.md                    Required local Next.js agent instructions
mock_data/
  expected_outputs/            Scenario oracle
  inputs/                      Currently contains user_query.txt only
  policies/                    Fictional insurer policy configs
context.md                     Index to the five requirements parts
context-part-01.md … -05.md     Complete project context, sections 1–30 and Appendix A
implementation-status.md       Progress record; has stale/conflicting entries
remaining-gaps.md              Short gap summary; compare with live tree
README.md                      Basic local run instructions
EXPLANATION.md                 This handover
rules.md                       Current workflow and test-gate rules
sequence.md                    Nine ordered prompts and verification steps
```

## 5. Technology and local setup

- Backend packages are pinned in `backend/requirements.txt`; the checked list includes FastAPI and Uvicorn.
- Frontend dependencies and scripts are in `frontend/package.json`; run the dev server with `cd frontend && npm run dev`.
- The root README's backend command is `./backend/venv/bin/uvicorn backend.main:app --reload --port 8000`.
- The expected local UI is `http://localhost:3000`; FastAPI docs are at `http://localhost:8000/docs` while the API is running.
- `.gitignore` excludes virtual environments, `frontend/node_modules/`, `.env` files, uploads, caches, and generated frontend outputs.

The existence of a local virtual environment or installed frontend dependencies was stated in `implementation-status.md` but was not rechecked as part of this documentation pass. Do not treat those environment-specific claims as guaranteed on another account or machine.

## 6. Git and repository state observed

At inspection:

- Current branch: `docs/split-context`.
- Base commit: `6096cb0` (`feat: add case document upload and extraction`), on `feature/intake-upload`.
- `origin` is configured to `https://github.com/Devleo05/duco-agent-ai-assessment.git`.
- `main` is at `184ae43` (`Merge pull request #10 from Devleo05/feature/multi-modal-outputs`).
- The `docs/split-context` branch contains the five-part context split. Inspect `git status` for any pending changes.
- `.git/hooks/pre-commit` exists in this checkout and blocks commits made while the branch name is exactly `main`. Hooks are local and may not exist after cloning or on another account.

Follow §25 in `context-part-05.md`: work on feature branches, never commit or push directly to `main`, use semantic commit messages, and use PRs. GitHub Free/private-repository constraints mean server-side branch protection must not be assumed. The project requires the labels **CONTINUE WORKING**, **COMMIT NOW**, **PUSH NOW**, and **CREATE PR** when giving implementation instructions.

## 7. Completion state and documentation conflicts

The live tree contains the backend modules, frontend app, mock policies, scenario oracle, and test modules listed above. On `feature/intake-upload`, all 23 backend checks passed, including the new multipart/text/PDF upload checks, and `npx tsc --noEmit` passed from `frontend/`. Actual OCR was not exercised because Tesseract is not installed. The test status tables were updated with those results.

The exact unresolved work described by `remaining-gaps.md` is:

1. Create synthetic `priya_pt_invoice.png`, `aarav_mri_report.pdf`, and `surgeon_estimate.jpg` under `mock_data/inputs/`.
2. Install and exercise the intake dependencies, add source-region and confidence tracking, implement scanned-PDF OCR/image preprocessing and structured extraction, and connect uploaded fields to the case workflow. The new upload route currently only retains extracted text.
3. Render pre-authorization drafts as downloadable PDFs.
4. Synthesize audio output (for example MP3/WAV) instead of returning only a transcript.
5. Add a visual cost-flow diagram to the dashboard.

The requirements in `context-part-05.md` list broader open decisions, including calculation-order semantics, COB contribution methods/conflict handling, cashless versus reimbursement modeling, PDF/TTS provider choices, data persistence/security/authentication, PT pre-auth scope, and shared deductible/limit rollover across claims. Consult §27.3 before deciding these; retain `TBD` where no decision has been made. Do not silently present fictional mock policy terms as real coverage.

## 8. Recommended continuation sequence

1. Read `rules.md`, `sequence.md`, `context.md` and all five context parts in order, then inspect Git status, `implementation-status.md`, `README.md`, `remaining-gaps.md`, `EXPLANATION.md`, and `frontend/AGENTS.md`.
2. Finish the first missing input milestone: generate `priya_pt_invoice.png`, `aarav_mri_report.pdf`, and `surgeon_estimate.jpg` from the assignment facts. Keep any dates or handwritten annotations clearly labeled as synthetic and do not invent diagnoses, provider names, or codes for Priya.
3. Continue intake by extracting structured fields with provenance/confidence and discrepancy flags and connecting only validated fields to the demo workflow. Preserve the deterministic calculation behavior.
4. Before implementing a disputed insurance or product behavior, check the corresponding open decision in `context-part-05.md`. Record a decision there if established; otherwise mark the behavior as unknown and ask the project owner only when required to proceed.
5. Extend the UI and outputs only after the backend contract for that slice is clear. Keep generated letters marked as drafts until explicit mock API responses establish a status.
6. Update `implementation-status.md`, `remaining-gaps.md`, and relevant API/decision documentation with evidence as work is completed. Use the existing test modules and frontend checks when validation is requested by the project task.
7. Use a feature branch, semantic commits, push only to that branch, and create a PR targeting `main` when the feature is ready. State the required Git action label.

## 9. Prompt to continue in the other Codex account

Copy and paste this prompt after opening the repository in the other account:

> You are continuing the existing `duco-agent-ai-assessment` repository. Do not repeat project setup or recreate the repository. First read `rules.md`, `sequence.md`, `context.md`, `context-part-01.md` through `context-part-05.md` in order, `implementation-status.md`, `README.md`, `remaining-gaps.md`, and `EXPLANATION.md`, then inspect actual Git state, file tree, implementation, and relevant tests. Treat the five context parts as requirements; treat code and fresh command output as evidence of what exists. Continue one prompt from `sequence.md` at a time on the current branch. The previous intake feature is committed as `6096cb0`; verify the current checkout before relying on dated status statements.
>
> Preserve the existing architecture and uncommitted work. Do not assume files, test results, dependencies, hooks, or environment setup are present merely because a document says so. For implementation, follow `frontend/AGENTS.md` before changing Next.js code, use a feature branch, never commit or push to `main`, and follow the semantic commit/PR rules in `context-part-05.md` §25. The project is private on GitHub Free; do not assume server-side branch protection.
>
> Keep fictional policy values labeled as mock configuration. Never invent real insurance rules, missing diagnoses, provider details, or confirmed insurer statuses. Preserve deterministic integer-paise calculations, explicit unknowns, auditability, and human review. Check `context-part-05.md` §27.3 before resolving open product or insurance decisions. Do not repeat initial setup; continue from the synthetic input files and outstanding gaps, updating status documentation with evidence as you go. State whether the Git action is CONTINUE WORKING, COMMIT NOW, PUSH NOW, or CREATE PR.

## 10. Source documents

- `context.md` — index; read all five `context-part-*.md` files for requirements, constraints, architecture, Git rules, decisions, roadmap, and acceptance criteria.
- `rules.md` and `sequence.md` — revised execution cadence and test-gated prompt chain.
- `implementation-status.md` — implementation progress record; reconcile its current entries against the checkout.
- `README.md` — brief local run guide.
- `remaining-gaps.md` — concise implementation/gap summary; reconcile its test claims before treating them as current.
- `EXPLANATION.md` — this verified-state handover and continuation prompt.
