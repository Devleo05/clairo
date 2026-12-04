# DuCO-Agent final integration and submission readiness

**Candidate verdict · 2026-12-04:** The synthetic Windows demo passed the final integration gates. No critical defect was reproduced on the rehearsed path. Submission remains on hold pending candidate approval and confirmation that the required evaluator has accepted access to the private repository. The project implements a conditional, deterministic Sen workflow. Broader autonomous planning and general clinical interpretation remain partial.

## Reproduced gates

| Gate | Observed result |
|---|---|
| Baseline regression | Merged E baseline `5476a9a` passed 69 checks twice with real OCR and Windows speech, zero failures and skips. |
| Candidate regression | 71 checks passed twice in a fresh Python 3.12.10 environment installed from `backend/requirements.txt`, with Tesseract 5.4.0.20240606 and `DUCO_VERIFY_WINDOWS_TTS=1`. Both runs had zero failures and skips. `pip check` passed and tracked fixtures stayed unchanged. |
| Frontend and startup | Fresh `npm ci` from the lockfile on Node 26.13.0 / npm 11.20.0. TypeScript, the cost-flow test, full `npm run lint` and production build passed. Full lint initially flagged CommonJS imports in the test harness. Its ESM conversion preserves the assertions. Documented Uvicorn and Next dev startup returned health OK and HTTP 200 on alternate local ports. The frontend ran from an isolated copy because an existing dev server held the repository's Next lock. |
| Four-input rehearsal | Chrome and Edge added the missing MRI to the same case after the other three uploads. They read the actual transcript, rejected a wrong estimate amount, completed evidence review, showed both insurer lookups and pending mock authorization, handled timeout/retry and downloaded the report and both letters. Desktop and 390 px mobile layout plus keyboard access to the cost-flow table passed. |
| Real extraction | Tesseract selected ₹30,000 for PT and ₹4,50,000 for surgery. Independent reads also produced ₹2,30,000 and ₹24,50,000 respectively. Both entered HITL before release. The invoice yielded three dates, two simulated note lines and CPT candidates 97161/97110, with ICD-10 absent. The estimate yielded 29888/29881 and the expected amounts. The MRI yielded both ACL and meniscus findings. |
| PDFs and audio | Rendered and inspected the final three PDFs. Checked the two payer roles, distinct policyholders, MRI and estimate filenames, confirmed CPTs, missing clinical fields and explicit draft labels. Audio from the reviewed four-input case matched Windows device loopback in Chrome and Edge. Both browsers exercised play, pause, stop and replay in the separate briefing test. Edge also passed the real transcript-only run with speech disabled. |
| Negative and release gates | HTTP invalid type, per-file and aggregate upload rejection, wrong OCR totals, stale review, stale report/letters/audio, conflicting payer rules, exclusions, unknown benefits, invalid or unreconciled amounts, timeout/500/inactive carrier, duplicate/concurrent posting, TTS timeout/malformed response, and evidence changes during quote or synthesis passed. |
| Reproducibility | Python runtime and test imports are available from the declared requirements and their transitive dependencies. Frontend runtime and Playwright test dependency are locked. Tesseract English data, Windows desktop speech, and an installed browser are OS prerequisites. [Install and start](README.md) · [Demo and browser commands](DEMO.md) |

## Sen estimate and separate rollover oracle

| INR | Aarav | Priya | Household |
|---|---:|---:|---:|
| Billed | 4,50,000 | 30,000 | 4,80,000 |
| Primary payment | 3,52,000 | Undetermined | Undetermined |
| Secondary payment | 68,600 | Undetermined | Undetermined |
| Patient responsibility | 29,400 | Undetermined | Undetermined |

Aarav's order is Insurer2 then Insurer1. Priya's order is Insurer1 then Insurer2. Aarav's insurer payments and OOP sum to billed. Unknown PT coverage and diagnosis stay visible.

## Approved fictional decisions

- **OD-1–5:** Exclusions → CPT sublimits → deductible → insurer coinsurance → copay → remaining benefit limit. Integer paise and basis points use half-up rounding. Primary payments allocate proportionally using largest remainders and stable line IDs. The secondary applies its own terms to its covered unpaid amounts. Missing terms produce undetermined results. Payer conflicts block release. These are reimbursement estimates. The mock primary EOB prerequisite concerns submission, while estimates can be calculated before an EOB.
- **OD-18:** The separate in-memory ledger keys balances by insurer, policy and inclusive service period. Covered members and payer roles share a policy's balances in a period. New periods use configured opening balances. Posting is ordered by date and stable claim identity. Both payer balances update atomically, identical retries are idempotent, changed retries and retroactive insertion are rejected, and estimates or failures consume nothing. Two synthetic ₹100 claims yield primary / secondary / OOP of ₹56 / ₹14.50 / ₹29.50 and ₹80 / ₹10 / ₹10. The next configured period resets to the first result. The Sen API remains estimate-only. [Synthetic ledger oracle](mock_data/expected_outputs/fictional_rollover_scenario.json)
- **OD-16:** Opt-in `DUCO_TTS=windows` uses local System.Speech. An enabled Indian English desktop voice is preferred, with another installed English voice as fallback. Unsupported or disabled synthesis retains the transcript. No browser speech-engine voice is needed.

## Assignment traceability

Appendix A in [context-part-05.md](context-part-05.md) governs the original scenario and rubric. The FR identifiers below are the adjacent project specification's detailed traceability. VERIFIED is scoped to the fictional assessment demo. PARTIAL identifies the unsupported part. No numeric grading score is inferred.

| Rubric / ID | Status | Evidence and scope |
|---|---|---|
| **Agentic autonomy and control flow · 40%** | | |
| FR-03 Plan and request intent | PARTIAL | `intake.py` consumes the actual transcript and identifies each assignment intent. It can skip drafting and detect missing inputs. The starting plan is a fixed Sen template and the strategy vocabulary is bounded. |
| FR-10 Both mock insurers | VERIFIED | Case API integration tests and browser audit show typed policy, member, eligibility, coverage, benefits and COB tools for both insurers. No direct policy JSON bypass in the orchestration path. |
| FR-15 Reflection and validation | PARTIAL | Extract/verify, policy lookup, math and release checkpoints reflect testable outcomes. OCR retries with different preprocessing, and 5xx/timeout reads retry once. No general-purpose planner or independent LLM reflection. |
| FR-16 Conditional routing | VERIFIED | Real OCR review, retry, missing-file repair, rejected resolution, conflicting rules, incomplete data and blocked/recovered paths differ based on observed results. This is more than a fixed linear chain within the scoped scenario. |
| FR-17 Human review and resume | VERIFIED | Inline typed corrections and explicit evidence approval resume the same browser case. Replacement rejects stale reviews and revokes artifacts. |
| FR-25 Audit trail | PARTIAL | Browser and report expose timestamped validation, review actions and HTTP tool outcomes. Audit is process-local and does not preserve every invocation parameter or complete field-level provenance. |
| **Multimodal integration · 20%** | | |
| FR-01 Four-input intake | VERIFIED | Actual scanned PNG, PDF, JPG and supplied transcript processed through dashboard/API. |
| FR-02 Classification and validation | PARTIAL | Filename-assisted document classification, file/content checks, UTF-8, count/size and PDF page limits verified. Arbitrary layouts and names outside supported conventions remain limited. |
| FR-04 Image OCR and retries | VERIFIED | Real Tesseract recognized both tracked scans. Independent readings and bounded retry were exercised. |
| FR-05 PDF and scanned fallback | VERIFIED | Native MRI text extracted both findings. Real scanned-PDF fallback regression verified. |
| FR-06 Field evidence | PARTIAL | Source, page, evidence text and confidence recorded for supported fields. Fine-grained bounding boxes and provenance for every derived value remain incomplete. |
| FR-07 Conflicting values | VERIFIED | Actual conflicting OCR and an unreconciled amount both blocked the workflow until reviewed. |
| FR-08 Clinical extraction and inference | PARTIAL | ACL and meniscus evidence, both surgery CPTs, PT dates/notes and PT CPT candidates verified. Missing ICD-10 remains absent as required. Inference is fixture-oriented and simulated handwriting does not establish general handwriting accuracy. |
| FR-09 Code reference | PARTIAL | Configured fixture CPT/description consistency checked and mismatches require replacement. There is no comprehensive licensed reference or general ICD-10 inference. |
| **Mathematical and compliance accuracy · 20%** | | |
| FR-11 Payer rules | VERIFIED | Verified both Sen roles, reversed rules and conflict blocking with mock endpoint responses. |
| FR-12 INR COB math | VERIFIED | Supported fictional terms, payer-specific exclusions, CPT sublimits, deductible, coinsurance, copay and caps tested. Per-line allocations and Sen oracle reconcile. |
| Appendix A OOP optimization | PARTIAL | Estimates coordinate the configured payer sequence and apply the secondary benefit against eligible unpaid expenses. Broader plan or ordering optimization is outside the configured demo. |
| FR-13 Per-claim financial breakdown | VERIFIED | API and case PDF expose billed/eligible amounts, payment splits, patient responsibility and calculation steps. |
| FR-14 Missing data and unknown OOP | VERIFIED | Priya and household OOP stay undetermined in case state, dashboard, report and narration. |
| FR-18 Pre-auth requirements | VERIFIED | Both surgery CPTs evaluated independently against both mock insurers and displayed on dashboard. |
| FR-18a Deductible rollover | VERIFIED | Separate synthetic multi-claim ledger tests cover same-period consumption, period reset, role swaps, idempotency, atomicity and no change on failure. |
| FR-20 Pre-auth status | PARTIAL | Draft, pending, approved, rejected and clarification-required verified. The mock returns result states directly, so a discrete submitted transition is unexercised, and no-request state is implicit. |
| **Output aesthetics and usability · 20%** | | |
| FR-19 Two clinical PDFs | VERIFIED | Separate insurer-specific drafts verified in browser and rendered. Include fictional policyholder, payer role, MRI evidence, confirmed CPTs, costs and missing information. Independent clinician justification/identifiers remain missing. |
| FR-21 Financial dashboard | VERIFIED | Browser shows individual and household figures, eligibility, payer order and workflow state from API data. |
| FR-22 Visual cost flow | VERIFIED | Per-claim flow plus accessible table show validated figures or explicit unknowns. Keyboard and viewport checks passed. Estimates stay distinct from documented billing and pending review. |
| FR-23 Patient audio | VERIFIED | Actual four-input narrated WAV reached the Windows output device in both browsers. Controls and fallback verified. |
| FR-24 Final case report | VERIFIED | Downloaded consolidated PDF includes evidence, claim and household figures, authorization state, open items, validations and audit. |
| **Recommended scope** | | |
| FR-26 Mock claims | VERIFIED | Standalone fictional claim POST and GET returned pending against the running API. No real claims workflow or settlement. |
| FR-27 Multi-case and persistence | PARTIAL | Case IDs and in-process resume work. Restart-safe storage is absent. |
| FR-28 Streaming progress | MISSING | UI presents snapshot status and audit after API responses. |
| Production privacy and deployment (§23) | PARTIAL | Synthetic fixtures, process-local state, upload checks and audit. Durable storage, access control, production TLS and real-data handling are outside the local demo. |
| Evaluator access | BLOCKED | Authenticated GitHub API shows zero accepted external collaborators and one pending invitation. Required evaluator identity and accepted access still need confirmation. |
| Other browsers, Unix runtime and assistive technology | UNVERIFIED | Windows Chrome and Edge were tested. Unix commands are documented. |

## Repository and release checklist

- [x] A–E merged via PRs #32–36. Local `main` synchronized to `origin/main` at `5476a9a`.
- [x] Authenticated GitHub API confirmed private visibility and matched all 23 first-parent merge commits to PRs targeting `main`. The sole non-merge first-parent commit is repository initialization. Development commit subjects follow semantic conventions.
- [x] Tracked environment material is limited to the example file. No recognizable token or private-key signatures in the reachable text-history scan. Downloads, screenshots, clean dependency installs and independent device-loopback tools remain outside Git.
- [x] F candidate fixes, docs and final checks are on `chore/final-readiness`. [Verified implementation status](implementation-status.md)
- [ ] Human review and merge of the Milestone F PR.
- [ ] Confirm the required evaluator's account and accepted private access. No repository access, visibility or protection changes were made.
- [ ] Submit only after candidate approval.
