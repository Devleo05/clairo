# DuCO-Agent takeover plan

## Verified baseline · 2026-12-04

- Checkout started clean at `main` `62b568e` (merge PR #31), with zero divergence from local `origin/main`. OCR gating (`2b44c9a`) and realistic synthetic scans (`2816f63`) are already in its ancestry. Old PR descriptions in `REMAINING_WORK.md` are historical. Remote visibility and protection were not rechecked. Keep the repository private.
- Backend runner on a scratch copy with local Tesseract 5.4 on the process PATH: **45 passed, 0 skipped, 2 failed**. The failures were the estimate OCR candidate assertion (line 146) and estimate checkpoint lookup (line 137). The invoice assertion failed in the supplied baseline and is reproducible against the tracked invoice. The scratch run left tracked fixtures untouched. Without Tesseract exposed to the process, four checks skip.
- Frontend cost-flow test passed. Supplied baseline records passing startup, health, TypeScript, production build, fixture generation and pip check. The audit used in-process FastAPI requests and real OCR on tracked and scratch-generated fixtures. Full browser acceptance remains open.
- Fixed fictional Sen oracle: Aarav Insurer2 → Insurer1, ₹4,50,000 billed, ₹3,52,000 primary, ₹68,600 secondary, ₹29,400 estimated OOP. Priya Insurer1 → Insurer2, ₹30,000 billed, OOP undetermined. Household billed ₹4,80,000, household OOP undetermined.

## Requirements traceability

Appendix A and §§5–17, 21–24, 29 govern acceptance. VERIFIED applies to the evidenced scope. PARTIAL means some required behavior exists. BROKEN means an observed or directly evidenced defect. MISSING means absent. BLOCKED means a required input or decision is outstanding. UNVERIFIED means evidence is insufficient.

| Rubric and reference | Requirement | Status and evidence | Work |
|---|---|---|---|
| Autonomy 40%, FR-03, 15–16 | Query-driven plan, tool choice, branching state, reflection and changed-strategy retries | **PARTIAL**. `agents/orchestrator.py` has a fixed five-step plan and conditional pauses. OCR actually changes preprocessing. Simulated retries count separate run calls. The intake audit claims query parsing although blank and unrelated queries produced the same case. Policy conflicts still release results. | A, B |
| FR-17, 25 | Evidence-bound HITL, resume and audit | **PARTIAL**. Upload/review tests pass. Real tracked scans pause with zero calculations. `api/cases.py` accepts arbitrary resolution dictionaries. Reviews are keyed by filename, and uploads do not invalidate completed results. Tool inputs, rule versions and transitions are incompletely logged. | A, B |
| FR-10 | Both mock APIs supply policy, member, eligibility, coverage, benefits and COB | **PARTIAL**. Routes and standalone tests in `api/mock_insurers.py`. Case workflow loads policy JSON directly and bypasses the mock failure contracts. | B |
| Multimodal 20%, FR-01–02 | All four actual inputs, validation and classification | **PARTIAL**. Three clinical uploads work via UI/API, classification is filename-based, and TXT extraction exists. `page.tsx` sends a canned query and the case never uses uploaded transcript text. File count, aggregate size and page limits are absent. | A |
| FR-04, 07 | Crumpled PNG and estimate JPEG, exact INR, notes, dates, discrepancy safety | **BROKEN** test baseline, **PARTIAL** extraction. Real OCR runs and retains contradictory totals. Parser omits invoice dates/notes and does not fully reconcile corrected line items. Simulated handwriting exists in the fixture. | A |
| FR-05 | MRI PDF findings and scanned-PDF fallback | **VERIFIED** for fixture findings and real fallback execution. Scanned-PDF test only checks a substring for amount accuracy. | A |
| FR-06, 08–09 | Field provenance, medical findings, code extraction/inference and reference validation | **PARTIAL**. Parser retains source/page/evidence/confidence, extracts estimate CPTs, and leaves PT ICD-10 missing with CPT 97161/97110 candidates when supported by fixture text. `validate_cpt_code` is an isolated keyword check. Provenance is incomplete across workflow and outputs. | A |
| Accuracy 20%, FR-11 | Config-driven payer order, rationale and conflict handling | **BROKEN** end to end. Evaluator returns a conflict, but a runtime probe still emitted an estimate and two drafts. Calculation and draft roles are hardcoded. Sen happy-path ordering passes. | B |
| FR-12–14 | INR fees, exclusions, deductible, coinsurance, copay, limits, COB and missing data | **PARTIAL**. Integer-paise Sen oracle passes, Priya remains unknown, and deductible/coinsurance/copay/limit math exists. Explicit primary exclusion still paid ₹3,52,000 in a probe. Secondary coverage is unchecked. Sublimits and unsupported contribution rules are inadequately handled, and only Aarav's invariants gate completion. | B, C |
| FR-18a | Cross-plan deductible and limit consumption/rollover | **BLOCKED** on fictional policy semantics. No shared claims ledger or period carry-over exists. | C |
| FR-18, 20 | Per-insurer pre-auth requirements for both CPTs and response-backed status | **PARTIAL**. Mock endpoints exist and standalone submit/poll passes. The case makes no requirement checks and only produces drafts. | B |
| Usability 20%, FR-19 | Separate insurer-specific clinical PDFs | **PARTIAL**. Two downloadable draft attachments and required-content tests exist. Roles, policy/clinical provenance and required-field completeness need end-to-end checks against §16. | B, D |
| FR-21–22, 24 | Dashboard, visual cost flow, household totals and final report | **PARTIAL**. Per-claim cost flow and accessible table mapping verified. Complete combined breakdown and consolidated auditable report are absent. Browser accessibility, responsiveness and all output states are **UNVERIFIED**. | D |
| FR-23 | Playable patient briefing and transcript | **VERIFIED** on the Windows demo. Local PCM WAV played in Edge and Chrome with audio confirmed at the Windows output device. Transcript-only mode verified separately. | E |
| FR-26–28, §§7, 23 | Suggested claim submission/streaming and deployment readiness | **PARTIAL**. Standalone claim endpoints and in-process resume exist. Streaming, restart-safe persistence, case-scoped auth, encryption and deletion are absent. Synthetic-only local demo is the assessed scope assumed here. | F |

## Preserve

Keep the current modular FastAPI/Next.js paths, deterministic INR oracle, source-backed clinical findings and CPT candidates, mock contracts, bounded OCR preprocessing, pause/resume, separate draft PDFs, cost flow with table alternative, and transcript fallback. Preserve the explicit no-upload Sen demo, labeling its provenance as scenario facts. Keep fictional policies and missing clinical or policy data visibly distinct from confirmed facts.

## Confirmed defects and release risks

- `test_document_ocr.py` asserts specific wrong OCR readings. The tracked invoice selects ₹30,000 while a sparse pass reads ₹2,30,000. The tracked estimate selects ₹4,50,000, its line items reconcile, and a sparse pass reads ₹24,50,000. `orchestrator.py` therefore emits `amount_confirmation` for the estimate. `test_intake_workflow.py` searches only for `total_mismatch`. The tracked artifacts showed no bypass of the existing pause.
- Alphabetical discovery runs `test_mock_inputs.py` after the OCR and intake modules, so a run can change the fixtures that the next run reads. Those tests call the generator against `mock_data/inputs`. All three regenerated binaries differed from tracked files in the scratch run. The generator selects host fonts, and the regenerated images returned the correct totals without conflicts in a direct probe. Re-running can change which OCR assertions fail. FastAPI TestClient imports `httpx`, which is installed locally but undeclared.
- A human-entered estimate total can bypass line-item mismatch without reconciling the rows used in letters. Blocked calculations remain on state and the audio endpoint checks calculation count rather than release status. Replacing a file can leave stale review or output state. Treat these as output-gating regressions.
- `DEMO.md`, `implementation-status.md` and `remaining-gaps.md` contain older OCR/setup claims. Local ignored `start-local.sh` uses POSIX venv paths and opens the UI on 127.0.0.1 while the API allowlist permits localhost only. Demo verification must use the actual origin. `.env.example` advertises LLM/database settings without corresponding default runtime wiring.

## Decisions and blockers

- Resolve OD-1–5 and OD-18 before C. Specify per-policy calculation order, supported contribution methods, conflict escalation, rounding metadata, cashless/reimbursement treatment, ledger key, same- and cross-period carry-over, and claim ordering. Preserve the current oracle unless the reviewed fictional rules change it. Use a separate fully specified synthetic two-claim case to verify rollover while Priya remains undetermined.
- Resolve OD-9 with a small approved code-reference table and tested description matches. Preserve the surgery-only letter scope pending OD-10. Priya's ICD-10 and confirmed PT coverage are genuinely unavailable.
- Resolve OD-16 with an approved runtime, voice and language. A local provider is a candidate for the synthetic demo. Retain transcript fallback until real playback is verified.
- Confirm packaging and review base before the first PR. Append the approved milestones below to `sequence.md` before implementation. Keep `REMAINING_WORK.md` local. Confirm separate deployment scope before auth, durable storage, retention or production logging work (OD-12–14). Existing implementation choices already establish a single mock app, ReportLab, an unknown PT outcome, custom cost flow and `backend/services` (OD-6–8, 11, 17).

## Prioritized backlog, PR order and acceptance gates

Each row is one sequential prompt and PR. Branch from updated `main` after the prior milestone has been reviewed, approved and merged. Target `main` through a feature PR. Fix gate failures on the same branch, use semantic commits, and leave merge and submission for explicit human approval. The approved sequential cadence supersedes the old default stacking instructions.

| Task | Priority and proposed branch | Acceptance tests |
|---|---|---|
| A · Intake, OCR and review | P0 · `feature/audited-intake` | Declare the test dependency. Generate fixtures in temp directories and run the backend gate twice with identical results and clean fixture status. On real tracked images assert exact confirmed totals and estimate CPT amounts. On scanned PDF assert an exact structured total. Use injected OCR disagreement for deterministic conflict and incorrect-sum tests, including pause, typed correction and resume. Reject invalid resolutions, stale evidence, incomplete line items, invalid/oversized/extra uploads and inconsistent patient identity. Verify invoice notes/dates or visible uncertainty, code-reference mismatch and missing ICD-10. Ingest the actual transcript, derive intents and plan, demonstrate a changed request and ensure transcript instructions cannot override validated financial facts. |
| B · Insurer orchestration and release gates | P0 · `feature/insurer-workflow-main` | Invoke both insurers through a typed client with auditable tool calls and bounded recovery. Exercise success, timeout, unavailable, inactive member, exclusion and conflicting rules through the case API. Calculation and drafts follow resolved payer order. Verify both CPT requirements for both insurers, separate mock submission/poll and response-backed pending/approved/rejected/clarification paths. Block all report/audio/letter paths on unsafe state and stale results. Demonstrate at least five distinct transitions with reflected validation outcomes. |
| C · COB correctness and rollover | P0 · `feature/cob-rollover` | Apply approved rules in paise to both payers. Verify per-line eligibility, exclusions, unknown benefits, deductibles, coinsurance, copay, sublimits, caps and rounding. Validate both claim results, no negative or excess payment, accurate breakdown and reconciliation. Test same-period depletion, period boundaries, retry/idempotency and unresolved claims without ledger consumption. Run unchanged or explicitly revised Sen oracle. |
| D · Report and workflow usability | P1 · `feature/case-report-and-demo` | Browser-test four-file intake, review, run and downloads against the API. Verify combined billed ₹4,80,000, unknown household OOP, status labels, INR totals and accessible cost-flow table. Produce a consolidated §17.5 report. Inspect both PDFs against §16. Test supported browsers/viewports and keyboard operation, and enforce §17.5a iconography. |
| E · Spoken briefing | P1 · `feature/tts-output` | Verify actual synthesized audio decodes and plays in browser. Verify transcript reflects payer order, contributions, missing data, pre-auth status and next actions. Exercise provider timeout/error and transcript-only fallback. |
| F · Submission and optional deployment scope | P2 · final gate on the last applicable PR | Reconcile existing docs with observed results and run a fresh synthetic demo. Verify logs for synthetic-data/privacy controls and record demo limitations. Defer optional streaming and case claim-submission UI. If non-local deployment is approved, scope auth, TLS, persistence, retention and observability as a separate follow-on milestone. |

## Final integration and submission checklist

- [ ] Run `backend/venv/Scripts/python.exe backend/run_checks.py` twice with real OCR, zero failed/skipped checks and no changed tracked fixtures. Verify declared dependencies with `pip check`.
- [ ] Run frontend TypeScript, cost-flow tests and production build. Verify actual startup origin, health and API connectivity.
- [ ] Rehearse baseline Sen, four-file OCR, wrong total, bad input, policy conflict, timeout and pre-auth rejection. Confirm safe state, audit events and no premature outputs.
- [ ] Download and inspect both PDFs and consolidated report, and play the real briefing alongside its transcript. Verify evidence, status, missing fields, labels and INR arithmetic.
- [ ] Update README, DEMO, status/gaps and resolved decisions. Record verification commands, remaining limitations, and feature-branch PR links in the private repository. Confirm clean handoff and no direct writes to `main`.

## Progress tracker

| Scope | State |
|---|---|
| Takeover audit | Complete. Review pending. |
| A | Reviewed and merged in PR #32. |
| B | Reviewed and merged in PR #33. |
| C | Reviewed and merged in PR #34. |
| D | Reviewed and merged in PR #35. |
| E | OD-16 resolved for the Windows demo. Candidate on `feature/tts-output`; review and merge pending. |
| F | Pending integration gates. |

### Milestone A candidate

- Generator tests use temporary outputs; real OCR tests read tracked fixtures. `httpx` is declared. Image tests verify exact totals and CPT amounts. The scanned-PDF test checks exact independent OCR evidence and a review state when its selected reading disagrees.
- Case uploads now enforce file count, aggregate size, PDF page limits, and UTF-8 transcripts. Document changes reset the run, reviews and results. The actual transcript yields supported intents and controls whether drafts are requested. Claim amounts still come from clinical evidence or the explicit Sen demo.
- An estimate correction must reconcile with extracted line items, and conflicting line-item readings, mismatched patients and mismatched code descriptions require replacement evidence. Submitted review payloads are checked against the current checkpoint.
- Accepted audit assumptions for this candidate: the built-in Sen demo retains its current plan when no transcript file is uploaded. Invoice notes and service dates use fixture-oriented extraction. Unavailable or irreconcilable clinical evidence must be replaced. Browser acceptance remains scheduled for D, and insurer and calculation defects remain scheduled for B/C.

- Milestone A gate on 2026-12-04: two consecutive backend runs with real Tesseract each passed 49 checks, with zero skips or failures. Tracked fixture binaries remained unchanged and pip check passed. The candidate contains backend and test changes only.

### Milestone B candidate

- The case uses typed HTTP requests to both fictional insurers through an in-process ASGI transport, exercising the same mock routes without another local service. Policy, membership, eligibility, coverage, benefits, COB rules and CPT-specific requirements are validated and audited. GET requests retry transient failures once with a bounded attempt time. Mock submissions are explicit and deduplicated per case run and insurer.
- Workflow branches block invalid insurer data and conflicting COB rules before releasing estimates, downloads or audio. Reversed rules drive both payer calculations and draft roles. Calculation invariants apply to both claims. If uploads change while lookup is in flight, the old run cannot publish.
- Shared CPT exclusions reduce the eligible amount. Payer-specific exclusion allocation and unsupported terms return an explicit unknown until the fictional policy semantics are agreed in C. The Sen oracle and Priya's unknown responsibility remain intact.
- Case API submission and polling use `POST/GET /api/cases/{case_id}/preauthorizations/{insurer}`. Responses track mock pending, approved, rejected and clarification states. Downloaded clinical letters remain drafts and the audio transcript reports separate mock status. Browser controls for the status workflow remain in D.

- Milestone B gate on 2026-12-04: 55 backend checks passed with real OCR, zero skipped or failed. This preserves the 49 prior checks and adds six case API regressions. Pip check passed and tracked fixtures were unchanged.

- The original remote branch name is occupied by historical commit `7abb304` from the previous stacked workflow. The reviewed candidate uses a distinct branch from merged main, preserving the older remote branch.

### Milestone C · approved fictional policy decisions

Baseline is merged PR #33 at `e47f27f`. Existing fictional policy fields establish the following scope for OD-1–5: exclusions → sublimits → deductible → insurer coinsurance → copay → remaining policy limit, integer paise and basis points with half-up rounding, and secondary contribution capped at its own benefit and the remaining eligible balance. Preserve OD-3's fail-closed handling of conflicting or incomplete payer order. The calculation is a reimbursement estimate. The configured primary EOB requirement gates secondary claim submission, while the demo can estimate both insurer contributions before an EOB. The Sen oracle stays unchanged and Priya's OOP stays undetermined.

Approved fictional semantics where the original Sen policy JSON is silent:

| Decision | Approved behavior |
|---|---|
| Payer-specific allocation, OD-1/2 | Allow explicit CPT exclusions for either payer. Compute each payer's eligible charges from its own verified coverage. Treat each configured CPT sublimit as a per-claim cap across lines with that CPT, before the deductible. Allocate the primary payment proportionally across its eligible lines in paise with largest remainders and stable line IDs as tie-breakers. For each line the secondary eligible amount is the lesser of its own allowed amount and the unpaid billed amount after the line's primary payment. Secondary then applies its own configured deductible, coinsurance, copay and limit. Unknown coverage, unsupported exclusion rules or unsupported financial terms yield an explicit undetermined result with zero balance changes. |
| Period and sharing, OD-18 | Use explicit synthetic service dates and inclusive policy start/end dates. Track deductible and benefit balances independently by insurer, policy and period, shared across covered members and primary/secondary roles only for the approved synthetic ledger. Consume only that payer's deductible applied to its eligible charge and limit equal to its payment. Same-period balances carry forward. A new explicitly configured period starts from its own opening balances with no inter-period transfer. Missing or overlapping period data yield an undetermined ledger result. Keep the undated Sen surgery as a read-only estimate. |
| Order and idempotency, OD-18 | Process synthetic ledger claims by service date, then stable claim ID. An identical retry returns the recorded outcome. Re-use of an ID with changed facts is rejected, as is retroactive insertion before an already posted claim that shares a balance. Atomically commit both payer balance changes with the outcome only for a fully determined claim. Estimates, validation failures and unresolved outcomes consume nothing. The local ledger remains in memory. |

**Separate synthetic test case.** Declare two fictional policy periods with the same opening terms and two covered members on both policies. For the fixed payment order under test, primary has a ₹30 deductible, 80% insurer coinsurance and a ₹1,000 limit. Secondary has a ₹15 deductible, 50% insurer coinsurance and a ₹1,000 limit. Both cover the test CPT with no copay or sublimit. For two ₹100 claims by different members in the first period, expected primary / secondary / OOP are ₹56 / ₹14.50 / ₹29.50, then ₹80 / ₹10 / ₹10. Retrying the first claim returns its original result without further consumption. On day one of the second period, a new ₹100 claim returns to ₹56 / ₹14.50 / ₹29.50. Additional fixtures cover asymmetric coverage, per-CPT caps, copay and rounding ties.

Candidate approved these fictional semantics before implementation.
Merged baseline verification: 55 backend checks passed with real OCR, zero skipped or failed. Tracked fixture binaries were unchanged.

**Implementation evidence.** `backend/services/calculation.py` powers the existing case estimates with payer-specific allowed expenses, proportional CPT sublimits and line-level payment reconciliation. Combined payments cannot exceed the billed or eligible amount on a line. Each payer's aggregate payment equals its line allocations, and combined payments plus OOP equal total billed charges. A nonempty unsupported exclusion rule or unverified policy term produces an undetermined amount. Explicit CPT exclusions use the payer's `covered: false` setting.

`backend/services/claim_ledger.py` posts the separate fixture in `mock_data/expected_outputs/fictional_rollover_scenario.json`. The ledger is process-local and opt-in. The existing case API remains an estimate, with no ledger consumption or new posting endpoint. The tests verify same-period balance sharing across members and payer roles, fresh period balances, concurrent duplicate claims, changed retries, invalid periods, retroactive rejection, and no consumption for estimates or failed calculations. The verified Sen oracle and Priya's undetermined OOP are preserved.

The next milestone adds consolidated reporting and browser verification. Production storage and external claims settlement remain outside the assessed local demo.

Milestone C gate: 63 backend checks passed with real OCR, zero skips or failures. The 55 baseline checks were retained. The existing asymmetric exclusion regression now asserts the approved exact payments instead of the former undetermined outcome. Eight new financial and posting checks passed. Pip check passed and tracked inputs were unchanged.

### Milestone D candidate

- Synced merged PR #34 at `e77d3e8`. The dashboard now lists all processed inputs, transcript intents, execution steps, and timestamped tool activity. Inline review supports typed totals, evidence confirmation, missing-data acknowledgments, and same-case replacement. The UI exposes blocked recovery and separate mock submission and polling.
- `financial_summary` is derived on the backend only after release. The dashboard and report use the same claim and household values, preserving unknowns. `/api/cases/{case_id}/report/pdf` generates financial, evidence, authorization and audit sections. Both insurer PDFs remain distinct clinical drafts.
- Backend gate: 64 passed with real OCR, zero skips or failures, including all 63 baseline checks. Frontend cost-flow checks, scoped ESLint, TypeScript and Next.js production build passed. No fixture modifications.
- Actual production-browser gate: Edge and Chrome on Windows at 1365×900 and 390×844. Verified malformed transcript feedback, adding the fourth input to the same case, rejected and accepted totals, resume, household and individual oracle amounts, keyboard access to the flow table, tool audit, mock pending status, timeout and retry, and three PDF attachment downloads. Rendered all three PDFs and checked content, displayed payer roles and missing fields.
- Remaining output gap: playable audio in E. This gate verified desktop and mobile-sized Chromium viewports. Safari, Firefox and assistive-technology runs were outside this gate.

### Milestone E candidate

- Synced merged PR #35 at `5094e61`. OD-16 uses opt-in `DUCO_TTS=windows`: Windows PowerShell and System.Speech produce PCM WAV locally. Prefer Indian English, then another enabled English desktop voice. No browser voice, API key, network synthesis or paid service is required. Other hosts and missing or failing voice engines retain the transcript.
- The validated case supplies current payer order, insurer contributions, billed and out-of-pocket amounts, unknowns, current mock pre-authorization and next steps. Spoken text expands INR into Indian place values and paise and verbalizes insurer numbers. Audio requests retain release gates and reject a case changed during synthesis. The dashboard clears old playback on case or authorization changes and offers Play, Pause, Stop and Replay.
- Backend gate: 69 passed, zero skips or failures, with real image OCR and a non-silent Windows PCM synthesis check enabled. All 64 existing checks were retained. Pip check, scoped ESLint, TypeScript, Next.js production build and cost-flow checks passed.
- Actual playback passed in Edge and Chrome against the production build. Each browser sent non-silent generated speech to its audio output and passed pause, stop, replay and status-invalidation checks. A separate Windows WASAPI loopback check matched the captured device waveforms to the generated WAV in both browsers. Edge separately passed transcript-only mode and the full dashboard acceptance run.
- F remains pending review and merge of E. Non-Windows audio synthesis is outside the selected local demo scope. See `DEMO.md` for activation and verification.
