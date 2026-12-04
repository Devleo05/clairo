# implementation-status.md — duco-agent-ai-assessment

> **Purpose:** records what has **actually been implemented and verified**. `context-part-01.md` through `context-part-05.md` define what the project *should* do; `context.md` is their index, and this file says what *exists*.
> **Rule:** never mark anything VERIFIED unless it was verified (file exists, command run, tests pass). Planned ≠ done.
> **Last updated:** 2026-12-04 · **Updated by:** Prompt 9 integration and demo readiness

## 1. Status legend

| Status | Meaning |
|---|---|
| VERIFIED | Exists and was checked (command output / tests passing) |
| UNVERIFIED | Reported as started; not yet checked in the real repo |
| PLANNED | Designed in `context-part-01.md` through `context-part-05.md`, not started |
| NOT STARTED | No work yet |
| BLOCKED | Waiting on a decision or input |

## 2. Repository verification (fill in from the REAL repo)

Run these and paste results/dates. Until then everything is unverified.

| Check | Command | Status | Result / date |
|---|---|---|---|
| Repo name is `duco-agent-ai-assessment` | `basename "$(git rev-parse --show-toplevel)"` | VERIFIED | `duco-agent-ai-assessment` (2026-12-03) |
| Current branch | `git branch --show-current` | VERIFIED | `chore/integration-demo` (2026-12-04) |
| Remote configured, repo private | `git remote -v` | VERIFIED | `origin https://github.com/Devleo05/duco-agent-ai-assessment.git` (2026-12-03) |
| `main` not committed to directly | `git log origin/main --oneline` | VERIFIED | `4c21c1b (origin/main, origin/HEAD) Merge pull request #14 from Devleo05/chore/test-runner` (2026-12-04) |
| Local pre-commit hook blocking `main` | `ls -l .git/hooks/pre-commit` | VERIFIED | Hook exists in this checkout and blocks commits when `branch = main` (2026-12-04) |
| `.gitignore` covers `.env`, `venv`, `node_modules`, `__pycache__`, uploads | `cat .gitignore` | VERIFIED | Covers `.env`, `.env.*`, `venv/`, `.venv/`, `frontend/node_modules/`, `__pycache__/`, `uploads/` (2026-12-03) |
| `.env.example` exists, no real secrets | `cat .env.example` | VERIFIED | Exists with placeholder keys (`BACKEND_PORT`, `OPENAI_API_KEY`, `DATABASE_URL`) (2026-12-03) |
| `context.md` in root | `ls context.md` | VERIFIED | Exists (2026-12-03) |
| `README.md` in root | `ls README.md` | VERIFIED | Exists (2026-12-03) |
| Backend: `requirements.txt`, `main.py` | `ls backend` | VERIFIED | `main.py`, `requirements.txt`, `agents/`, `api/`, `models/`, `services/`, `tests/` exist (2026-12-03) |
| FastAPI installed and app starts | `uvicorn backend.main:app` | VERIFIED | Uvicorn started locally; `/health`, `/docs`, and `/openapi.json` returned 200 (2026-12-04) |
| Python venv created (not committed) | `ls venv .venv` | VERIFIED | `backend/venv/` exists (2026-12-03) |
| Frontend: Next.js app initialized | `ls frontend` | VERIFIED | `package.json`, `next.config.ts`, `tsconfig.json`, `src/app/`, `node_modules/` exist (2026-12-03) |
| `mock_data/{inputs,policies,expected_outputs}` exist | `ls mock_data` | VERIFIED | `inputs/`, `policies/`, `expected_outputs/` directories exist (2026-12-03) |

## 3. Phase progress

Branch names follow §25 in `context-part-05.md`. Phases follow §28 in `context-part-05.md`.

| # | Phase | Branch | Status | Verified deliverables | Open items |
|---:|---|---|---|---|---|
| 0 | Project setup (structure, README, .env.example, .gitignore, hook) | `feature/project-setup` | VERIFIED | Merged via PR #1 (`8072fcc`) | — |
| 1 | Requirements, domain model, decisions OD-1…OD-5 | `feature/project-setup` or `docs/domain-decisions` | PLANNED | `context-part-01.md` through `context-part-05.md` | Resolve OD-1…OD-5 |
| 2 | Mock data + mock insurer APIs | `feature/mock-data`, `feature/mock-insurance-api` | VERIFIED | `insurer1_plan_a.json`, `insurer2_plan_b.json`, `user_query.txt`, `sen_scenario_oracle.json`, `mock_insurers.py` | — |
| 3 | Multi-modal intake (OCR, PDF, provenance) | `feature/intake-workflow` | VERIFIED (PR #18 open) | Synthetic inputs; searchable PDF extraction; OCR paths and explicit unavailable states; typed structured records; multipart upload API and dashboard upload control; document-driven claims with HITL and resumable workflow | Real image OCR unavailable here: Python connector exists, separate Tesseract program is not installed/on `PATH`; durable case storage remains open |
| 4 | Medical understanding + code validation | `feature/structured-extraction` | VERIFIED (PR #17 open) | Typed document records with per-field source/page/confidence/evidence; MRI findings; Aarav estimate line items/total validation; Priya missing ICD-10 and inferred CPT candidates; 6 focused structuring checks | OCR confidence from live Tesseract unavailable in this environment; generic clinical/code extraction remains open |
| 5 | Deterministic COB calculation engine | `feature/cob-logic` | VERIFIED | `money.py`, `cob.py`, `calculation.py`, 5 passing tests | — |
| 6 | Agent orchestration + reflection + HITL | `feature/agent-orchestration` | VERIFIED | `state.py`, `orchestrator.py`, `cases.py`, 2 passing tests | — |
| 7 | Pre-auth letters + mock submission | `feature/preauth-pdfs` | VERIFIED (PR #19 open) | Separate downloadable insurer draft PDFs with source findings, line items, INR amounts, missing fields, draft status; PDF text/header checks and one-page render inspection | Actual submission and approval still rely on explicit mock API responses |
| 8 | Frontend dashboard + cost flow | `feature/cost-flow` | VERIFIED (PR #20 open) | Responsive billed → primary → secondary → patient flow for both claims; estimated, pending, confirmed, and cannot-determine states; accessible table alternative; pure mapping test; browser dashboard review on 2026-12-04 showed unknown Priya values and transcript-only fallback | — |
| 9 | Audio briefing | `feature/audio-briefing` | VERIFIED (PR #22 open) | Transcript grounded in calculated values; injectable TTS provider protocol; transcript-only fallback; mock audio payload/API metadata tests | OD-16 stays open; no external TTS provider/voice/language selected |
| 10 | Integration, security review, demo | `chore/integration-demo` | VERIFIED (PR #24 open) | `DEMO.md`; upload/security scope review; live normal and fixture/HITL API flows; `/health`, `/docs`, `/openapi.json`; both generated PDFs; transcript-only response; audit trail; Chrome review | No aggregate upload size/file-count limit, authentication, persistent encrypted storage, or production OCR/TTS |

## 4. Open decisions (from `context-part-05.md` §27.3)

| ID | Decision | Status | Resolution (date) |
|---|---|---|---|
| OD-1 | Calc order: deductible / coinsurance / copay / limits | OPEN | — |
| OD-2 | Supported COB contribution methods | OPEN | — |
| OD-3 | Conflict precedence rule vs. always ask human | OPEN | — |
| OD-4 | Money representation + rounding mode | OPEN | — |
| OD-5 | Cashless vs. reimbursement modeling | OPEN | — |
| OD-6…OD-15 | See `context-part-05.md` §27.3 | OPEN | — |
| OD-16 | TTS provider, voice, and language | OPEN | No approved provider/configuration exists; transcript-only default recorded (2026-12-04) |
| OD-17…OD-18 | See `context-part-05.md` §27.3 (OD-18: claim order and deductible rollover) | OPEN | — |

## 5. Commit and PR log

Add one row per meaningful commit/PR. Keep messages semantic.

| Date | Branch | Commit / PR | Pushed? | PR | Notes |
|---|---|---|---|---|---|
| 2026-12-04 | `feature/intake-upload` | `feat: add case document upload and extraction` | No | — | 23 backend checks passed; frontend TypeScript check passed |
| 2026-12-04 | `docs/prompt-sequence` | Context split, rules, and prompt sequence | Yes | #13 merged | Five context parts under 500 lines and nine prompts with verification gates |
| 2026-12-04 | `chore/test-runner` | `test: add reusable backend check runner` (`20d9679`) | Yes | #14 merged | 16 backend checks and frontend TypeScript check passed |
| 2026-12-04 | `feature/mock-input-documents` | `feat: add synthetic multimodal input fixtures` (`f3c0e6a`) | Yes | #15 open | Three synthetic inputs, generator, and fixture tests |
| 2026-12-04 | `feature/mock-input-documents` | `fix: make generated MRI fixture deterministic` (`a37e4bf`) | Yes | #15 open | PDF bytes remain stable across regeneration |
| 2026-12-04 | `feature/document-ocr` | `feat: add bounded document OCR extraction` (`d7463e5`) | Yes | #16 open (stacked on #15) | Searchable PDF extraction and OCR paths; full runner 27 passed, 1 skipped, 0 failed; Tesseract unavailable |
| 2026-12-04 | `feature/structured-extraction` | `feat: structure extracted document fields` (`6ca048c`) | Yes | #17 open (stacked on #16) | Typed provenance records and deterministic fixture parser; full runner 33 passed, 1 skipped, 0 failed |
| 2026-12-04 | `feature/intake-workflow` | `feat: connect document intake to case workflow` (`85bb220`) | Yes | #18 open (stacked on #17) | Upload API, source-derived claims, HITL resume; full runner 38 passed, 1 skipped, 0 failed; frontend type check passed |
| 2026-12-04 | `feature/preauth-pdfs` | `feat: render pre-authorization draft PDFs` (`5b1d4b4`) | Yes | #19 open (stacked on #18) | Separate insurer PDFs; backend runner 39 passed, 1 skipped, 0 failed; frontend type check and PDF visual inspection passed |
| 2026-12-04 | `feature/cost-flow` | `feat: add accessible cost flow dashboard` (`78c1bb3`) | Yes | #20 open (stacked on #19) | Mapping test and TypeScript check passed; backend runner 39 passed, 1 skipped, 0 failed |
| 2026-12-04 | `feature/audio-briefing` | `feat: add transcript-first TTS provider interface` (`de0372b`) | Yes | #22 open (stacked on #20) | Full backend runner 42 passed, 1 skipped, 0 failed; frontend TypeScript check passed; OD-16 remains open |
| 2026-12-04 | `feature/audio-briefing` | `docs: align feature sequence with stacked PR workflow` (`858349a`) | Yes | #22 open (stacked on #20) | Updated `rules.md` and `sequence.md` to reflect the user's continuous feature-by-feature PR cadence |
| 2026-12-04 | `chore/integration-demo` | `chore: complete integration demo readiness` (`4126b04`) | Yes | #24 open (stacked on #22) | 43 backend checks passed, 1 optional Tesseract check skipped; cost-flow test, TypeScript, live API/PDF/audio/HITL smoke and Chrome review passed |
| 2026-12-04 | `chore/integration-demo` | `docs: record final integration PR and checks` (`d6888b0`) | Yes | #24 open (stacked on #22) | Recorded final verification and PR state |
| 2026-12-04 | `chore/integration-demo` | `docs: clarify estimate and HITL demo steps` (`22fd633`) | Yes | #24 open (stacked on #22) | Added the `450000` total prompt guidance, missing-MRI recovery, and checkpoint-specific instructions |
| 2026-12-04 | `chore/integration-demo` | `docs: log HITL demo clarification` (`2f8021e`) | Yes | #24 open (stacked on #22) | Recorded the HITL walkthrough update |
| 2026-12-04 | `chore/integration-demo` | `docs: clarify OCR and integration gaps` (`0ef39dc`) | Yes | #24 open (stacked on #22) | Explained the separate Tesseract requirement and documented unintegrated mock APIs, query fixture, and open deductible rollover |

## 6. Test status

| Area | Test files | Last run | Result |
|---|---|---|---|
| Money utilities | `test_cob_calculation.py` | 2026-12-04 | PASS |
| COB rules / calculation engine | `test_cob_calculation.py` | 2026-12-04 | PASS |
| Mock insurer APIs | `test_mock_insurers.py` | 2026-12-04 | PASS |
| Extraction and OCR | `test_extraction.py`, `test_document_ocr.py` | 2026-12-04 | PASS (includes per-file size limit; OCR unavailable paths and searchable PDF tested; real image OCR skipped because separate Tesseract program is unavailable) |
| Structured document extraction | `test_document_structuring.py` | 2026-12-04 | PASS (6 checks: MRI, estimate arithmetic/mismatch, Priya missing values/candidate codes, low confidence, and field provenance) |
| Document-to-case intake | `test_intake_workflow.py` | 2026-12-04 | PASS (5 checks: API upload, source-derived claims, mismatch/low-confidence resume, and missing PT coverage) |
| Cost flow mapping | `frontend/tests/test-cost-flow.cjs` | 2026-12-04 | PASS (`npm run test:cost-flow`; preserves API amounts and unknown states) |
| Agent routing | `test_orchestrator.py`, `test_e2e_integration.py` | 2026-12-04 | PASS |
| Letters / outputs | `test_outputs.py` | 2026-12-04 | PASS (separate insurer PDFs, text contents, MIME and download headers) |
| Audio transcript/TTS contract | `test_outputs.py` | 2026-12-04 | PASS (calculation consistency, transcript-only fallback, injected WAV payload/MIME/base64 metadata) |
| Backend test runner | `backend/run_checks.py` across `backend/tests/test_*.py` | 2026-12-04 | PASS (43 passed, 1 skipped, 0 failed) |
| Synthetic input documents | `test_mock_inputs.py` | 2026-12-04 | PASS (4 checks) |
| Frontend type check | `frontend/src/app/` | 2026-12-04 | PASS (`npx tsc --noEmit`) |
| Frontend flow mapping | `frontend/tests/test-cost-flow.cjs` | 2026-12-04 | PASS (`npm run test:cost-flow`) |
| API integration smoke | Live local Uvicorn | 2026-12-04 | PASS (`/health`, `/docs`, `/openapi.json`, normal calculations, both PDFs, transcript-only fallback, fixture upload/HITL, and audit trail) |
| Browser dashboard review | Chrome `localhost:3000` | 2026-12-04 | PASS (normal run rendered calculated cost flow, Priya unknown states, draft PDFs, transcript and audio-unavailable message) |

## 7. Known issues and risks

| # | Issue | Severity | Status |
|---|---|---|---|
| 1 | Server-side protection of `main` not available (private repo, GitHub Free); relies on local hook and discipline | Medium | Open |
| 2 | Only synthetic inputs are available; no real clinical source documents are included | Medium | Open |
| 3 | PT claim (Priya) has no diagnosis or coverage data; OOP must show "cannot be determined" until configured | Info | By design |
| 4 | Upload cap applies per file only; aggregate request size/file count is not bounded, and there is no malware scan | Medium | Open; synthetic inputs only |
| 5 | Case API has no authentication/authorization and in-memory case data is not a durable encrypted store | High | Open; local assessment demo only |
| 6 | OCR/TTS depend on unavailable/unapproved system/provider configuration | Medium | Open; unavailable states are surfaced truthfully |

## 8. How to update this file (every agent, every session)

1. Before finishing a session, update §2 (re-run checks), §3 (phase status), §5 (commits), §6 (tests).
2. Mark VERIFIED only with evidence (command output, passing test run). Otherwise UNVERIFIED.
3. Record new problems in §7 and resolved decisions in §4 (and in `context-part-05.md` §27).
4. Commit this file with the code it describes: `docs: update implementation status`.

## Milestone A candidate · 2026-12-04

The sequential intake milestone is implemented on `feature/audited-intake`. Two consecutive backend runs each passed 49 checks with real Tesseract, zero skipped, and unchanged tracked fixture binaries. Pip check passed. See [PLAN.md](PLAN.md) for observed OCR behavior, review validation, transcript routing, and remaining acceptance gates. Milestone B awaits human review and merge of A.

## Milestone B candidate · 2026-12-04

Implemented typed fictional insurer lookup, reflected release gates and explicit mock pre-authorization submission and polling. The merged A baseline is preserved. The backend gate passed 55 checks with real OCR and no fixture changes. See [PLAN.md](PLAN.md) for verified behavior and the decisions deferred to C. C awaits human review and merge of B.

## Milestone C candidate · 2026-12-04

Approved fictional COB rules now produce payer-specific line allocations and auditable reconciliation. The separate synthetic claims ledger verifies policy-period deductible and limit carry-forward, idempotent posting, and period resets. The case workflow remains an estimate and retains the Sen oracle and undetermined Priya OOP. The backend suite passed 63 checks with real OCR. See [PLAN.md](PLAN.md) for decisions, scope, and remaining work.

## Milestone D candidate · 2026-12-04

Dashboard workflow, shared backend financial summary, downloadable case report and both insurer drafts verified against the running API in Edge and Chrome. Backend gate passed 64 of 64 checks. TypeScript, production build, scoped lint and cost-flow checks passed. See [PLAN.md](PLAN.md) for acceptance details and remaining gaps.

## Milestone E candidate · 2026-12-04

OD-16 is resolved for the Windows demo using opt-in local WAV synthesis. Real playback was verified in Edge and Chrome, including Windows device loopback. The transcript-only and stale-output paths were verified separately. All 69 backend checks passed with real OCR and Windows speech verification enabled. See [PLAN.md](PLAN.md) and [DEMO.md](DEMO.md).
