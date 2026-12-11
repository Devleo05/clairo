# Implementation and verification

[Architecture](ARCHITECTURE.md) · [Reviewer guide](../TESTSTEPS.md) · [Repository working rules](../rules.md)

## Fictional policy decisions

Plan A (Insurer1) covers Priya as policyholder and Aarav as dependent. Plan B (Insurer2) reverses those roles. The configured policyholder-first rule determines payer order. Conflicting or missing required rules block or leave an explicit unknown. These configurations exercise the scenario and do not describe real insurer terms or statutory guidance.

The engine applies exclusions, CPT sublimits, the remaining deductible, insurer coinsurance, copay and the remaining benefit limit, in that order. After pre-deductible limits, the deductible is capped at covered expenses. The insurer’s share is the post-deductible amount times its coinsurance rate, less copay, clamped at zero and capped by remaining benefits and eligible expenses. Amounts use integer paise and rates use basis points with half-up rounding. Largest-remainder allocation with stable line IDs distributes primary payments across eligible lines. Using standard lesser-of COB (`standard_lesser_of`), the secondary insurer first calculates its own benefit as if it were primary on its allowed charges, then caps its payment at `min(own_benefit, remaining_eligible_after_primary)`. Patient responsibility is billed minus both payments when terms are sufficient. Reconciliation validates bounds and totals before publication.

For Aarav, ₹4,50,000 less the ₹10,000 primary deductible leaves ₹4,40,000. At 80% Plan B pays ₹3,52,000, leaving ₹98,000 unpaid. Plan A’s own benefit as primary is 70% of ₹4,50,000 = ₹3,15,000, so under lesser-of COB Plan A pays `min(₹3,15,000, ₹98,000)` = ₹98,000 and Aarav’s OOP is ₹0. For Priya’s ₹30,000 physical therapy claim (CPT 97110/97161 covered in the fictional plans, with `DIAGNOSIS_MISSING` preserved as a HITL checkpoint), Plan A pays 70% = ₹21,000, leaving ₹9,000; Plan B’s own benefit is 80% of (₹30,000 − ₹10,000) = ₹16,000, so Plan B pays `min(₹16,000, ₹9,000)` = ₹9,000 and Priya’s OOP is ₹0. Combined household totals reconcile cleanly to ₹4,80,000 (Primary ₹3,73,000, Secondary ₹1,07,000, OOP ₹0). If a policy omits PT coverage, the engine still fails closed as `cannot_determine`. [Sen oracle](../mock_data/expected_outputs/sen_scenario_oracle.json)

An opt-in assumption mode (`assumption_mode=true` on `POST /api/cases/{case_id}/run`, surfaced via a default-OFF toggle in the dashboard) computes clearly labeled illustrative PT and deductible-rollover scenarios on deep-copied policies (`per_member` vs. `family_shared` rollover). Under standard lesser-of COB, both models yield Plan A ₹21,000, Plan B ₹9,000, Priya OOP ₹0, and Household OOP ₹0, while recording the Plan B deductible rollover difference (`₹10,000` per-member vs. `₹0` family-shared).

The separate in-memory ledger sets deductible and benefit balances by insurer, policy and inclusive service period. The same policy shares its balances across covered members and payer roles. Claims are ordered by service date and stable identity. Eligible posting commits both payer updates atomically, identical retries reuse the result, and conflicting duplicates or out-of-order insertion are rejected. Estimates, failed calculations and unresolved claims consume nothing. The Sen dashboard remains estimate-only.

The [rollover oracle](../mock_data/expected_outputs/fictional_rollover_scenario.json) uses two ₹100 claims. Under standard lesser-of COB, primary / secondary / patient splits are ₹56 / ₹42.50 / ₹1.50 and ₹80 / ₹20 / ₹0 in one period. The first split recurs in the next period.

Preauthorization is checked per surgery CPT per insurer. Mock submission prerequisites such as a primary EOB are distinct from estimating a secondary payment. Both letters are marked as drafts and include available evidence and missing information. No clinical endorsement, real submission or approval is implied.

## Audio providers

| UI choice | Tested Windows desktop voice | Requirement |
|---|---|---|
| Male voice (default when available) | Microsoft Mark, US English, `MSTTS_V110_enUS_MarkM` | Installed Windows OneCore voice on the backend host |
| Female voice | Microsoft Heera, Indian English, `MSTTS_V110_enIN_HeeraM` | Installed Windows OneCore voice on the backend host |

The female voice delivers Priya’s case briefing as well as Aarav’s. Priya is the patient in the demo. The Windows voice itself is Heera. The UI uses anonymous icons and accessible labels. The installed voices endpoint supplies actual availability. Selected speech is synthesized from the current validated results into downloadable WAV, with lakh/thousand/rupee phrasing and synthesis bookmarks for highlighted transcript segments. Explicit voice requests are never silently switched. Generating new speech or changing voice invalidates the previous player output. If the selected voice cannot synthesize, the transcript is retained. Preview uses a short fixed synthetic sample and stops other playback.

On Windows, `npm start` enables offline speech (`DUCO_TTS=windows`). On macOS, `npm start` automatically enables offline speech (`DUCO_TTS=macos`) when `/usr/bin/say` and `/usr/bin/afconvert` are available, discovering installed English voices (preferring Indian English voices such as Rishi / Veena, then Daniel / Samantha) and synthesizing 16-bit PCM WAV with temp cleanup and transcript fallback. For a manual API launch use `DUCO_TTS=windows` or `DUCO_TTS=macos`. The [voice endpoint](http://127.0.0.1:8017/api/audio/voices) reports available offline and Azure voices without ever silently substituting unavailable voices.

There is an opt-in Azure REST adapter for the bundled synthetic case. It requires network access, an Azure Speech resource, `DUCO_TTS=azure`, `AZURE_SPEECH_REGION` and `AZURE_SPEECH_KEY`. The optional `DUCO_TTS_VOICE` defaults to `en-IN-NeerjaNeural` on that provider path. The voice picker offers the two verified Windows choices. Exact synthetic case gating and fallback are regression-tested with mocked Azure responses. Live Azure synthesis was not verified for this release. Do not enable it for real patient data. Keep credentials in the local process environment and outside Git.

## Requirement traceability

Verified describes the scoped synthetic behavior. Partial identifies the gap alongside the evidence.

| Rubric / requirement | Status and evidence |
|---|---|
| 40% · FR-03 intent and planning | Partial. Actual transcript yields surgery/PT/payers/cost/preauth intents. Scenario template and supported intent set bound planning. `test_intake_workflow.py` |
| FR-10 two insurer APIs | Verified. Typed policy/member/eligibility/coverage/benefits/COB tool responses and audit. `test_case_insurers.py` |
| FR-15 reflection and validation | Verified (deterministic) + opt-in LLM reflection. Tool results, bounded OCR retries, read retries and financial validation drive state. Optional `DUCO_LLM_PROVIDER` (`gemini` or `openai`, `off` by default) adds bounded (max 2 iterations) pre-auth draft critique, intent extraction, and pause/block explanations with deterministic fallback; never touches financial math. `test_orchestrator.py`, `test_llm_reasoner.py` |
| FR-16 conditional execution, FR-17 HITL | Verified. Missing-file repair, wrong amounts, re-review, blocked lookup and recovery. `test_submission_gates.py`, browser workflow |
| FR-25 audit, FR-27 multi-case state | Partial. Case IDs and timestamped events support in-process review. Complete invocation provenance and restart durability are absent. |
| 20% · FR-01 four inputs, FR-02 classification | Verified four inputs and upload guards. General classification is partial and filename-assisted. `test_e2e_integration.py`, browser workflow |
| FR-04 image OCR, FR-05 MRI PDF and scanned fallback | Verified with real Tesseract. `test_document_ocr.py` |
| FR-06 evidence provenance, FR-07 conflicting reads | Field snippets, source, page and confidence are partial provenance. Conflict gating is verified. `test_document_structuring.py` |
| FR-08 clinical extraction, FR-09 code reference | Partial. MRI findings and surgery CPTs, notes and PT candidates verified. No general reference, diagnosis inference or generalized handwriting accuracy. |
| 20% · FR-11 payer order, FR-12 COB and FR-13 figures | Verified Sen reconciliation, coverage exclusions, missing rules, limit and rounding edge cases. `test_cob_calculation.py`, `test_case_insurers.py`, browser workflow |
| FR-14 unknown liability, FR-18 preauth, FR-18a rollover | Verified unknowns, per-CPT checks, synthetic period reset and atomic/idempotent posting. `test_claim_ledger.py`, `test_mock_insurers.py`, browser workflow |
| FR-20 authorization status, FR-26 mock claims | Draft and mock result statuses exercised. A discrete submitted transition is partial. Mock claim POST and GET are verified. `test_mock_insurers.py` |
| 20% · FR-19 clinical letters, FR-24 report | Verified two drafts and consolidated PDF. Independent clinician identifiers and judgment are unavailable. `test_outputs.py`, `test_case_report.py`, browser workflow |
| FR-21 financial dashboard, FR-22 cost flow | Verified validated dashboard amounts, proportional SVG Sankey flow visual (household and per-claim, light/AMOLED theme parity), stage cards, and equivalent keyboard-accessible table. `test-cost-flow.mjs`, browser workflow |
| FR-23 patient speech | Verified local speech, Mark/Heera switching, transcript markers and download. `test_local_speech.py`, `test-voice-selector.mjs`, browser workflow |
| FR-28 live streaming progress | Missing. UI displays status and audit snapshots after API responses. |

## Release verification

| Gate | Observed result |
|---|---|
| Backend (macOS cross-OS release check, default flags) | **91 passed, 3 skipped** (2 Windows TTS + 1 opt-in live macOS TTS), **0 failed (94 total)**. Live `DUCO_VERIFY_MACOS_TTS=1` passed with Rishi (`en-IN`). `pip check` found no broken requirements. |
| Frontend | `test:cost-flow`, `tsc --noEmit`, `eslint`, and the Next.js 16.5.0 Turbopack production build all passed. |
| Git hygiene | `git log --first-parent main --no-merges --oneline` shows only `Initial commit`; all 73 subsequent non-merge commits use semantic prefixes (`feat`, `docs`, `test`, `fix`, `chore`, `style`). |
| Prior Windows release & Edge checks | 78 backend checks (with `DUCO_VERIFY_WINDOWS_TTS=1`), Mark/Heera voice switching, four-file intake, missing-file repair, three PDFs, timeout recovery, theming, and 390 px checks passed on Windows/Edge. |

## Limits and release controls

The OCR and CPT inference are scoped to supported document patterns. Scans can generate substantially different candidate totals, making operator verification essential. No ICD-10 is invented. Insurer API responses and financial obligations are fictional estimates. The planner has a fixed, conditional strategy vocabulary. There is no restart-safe storage, authentication, streamed status, live insurer integration or real submission. Use only the included synthetic data.

Keep the repository private and retain semantic feature-branch commits and reviewed PRs. The stable pre-polish main baseline is `d8c97a3`. The final submission requires the evaluator’s accepted access, four tracked inputs, reproducible instructions, auditable estimates and assessment outputs. The communicated deadline is December 4, 2026 at 18:00 IST. Candidate review and submission are separate actions.

[Fixture generator](../mock_data/generate_inputs.py) · [Backend tests](../backend/tests/) · [Browser tests](../frontend/tests/)

## Original assignment excerpt

The following text is preserved from the assignment transcript in the repository history.

```text
No Direct Commits to main: You must block or avoid direct pushing to the main branch. All development must happen on feature branches (e.g., feature/intake-agent, feature/cob-logic, feature/multi-modal-outputs).
Pull Request (PR) Workflow
Semantic Commits: We evaluate the commit hygiene.

1. Problem Statement & Scenario
Priya and Aarav Sen are a married couple residing in Mumbai. Both are working professionals with primary corporate health insurance policies through their respective employers. They have also cross-enrolled each other as dependents on their respective policies, creating a Dual Coverage scenario.

Plan A (Insurer1): Priya is the Primary Policyholder; Aarav is the Dependent.
Plan B (Insurer2): Aarav is the Primary Policyholder; Priya is the Dependent.
Aarav recently suffered a sports injury and requires an upcoming ACL Reconstruction Surgery (estimated cost: ₹4,50,000). At the same time, Priya has just completed a series of Physical Therapy (PT) sessions for chronic back pain and received an unpaid bill of ₹30,000 from her clinic.

Because they have dual coverage, they are eligible for Coordination of Benefits (COB) to minimize their out-of-pocket expenses. However, navigating which insurance is primary vs. secondary, applying cross-plan deductibles, verifying if the surgeon's clinical codes require pre-authorization, and generating the necessary clinical letters is incredibly complex.

Your task is to build DuCO-Agent, an Agentic, Multi-Modal AI System that will ingest their multi-modal inputs, coordinate with mock insurance APIs, reason through complex coordination rules, optimize their out-of-pocket expenses, and output actionable financial breakdowns, pre-authorization letters, and visual cost flows.

2. Multi-Modal Inputs Provided to the System
Your system must ingest and process the following 4 mock files (you should write code to parse/simulate them as inputs):

priya_pt_invoice.png (Image): A scanned, slightly crumpled invoice of Priya's Physical Therapy sessions. It contains hand-written notes by the clinic's billing administrator, dates of service, and total charges (₹30,000), but does not explicitly state the ICD-10 or CPT codes (the agent must infer or look these up, e.g., mapping "Physical Therapy Evaluation and Therapeutic Exercise" to CPT 97161 and 97110).
aarav_mri_report.pdf (Document/PDF): Aarav's knee MRI radiology report (clinical text) confirming a "complete tear of the anterior cruciate ligament (ACL)" and "medial meniscus tear."
surgeon_estimate.jpg (Image): A snapshot of the surgeon's billing sheet for Aarav's upcoming surgery. It lists codes and descriptions:
CPT 29888 (Arthroscopically aided ACL reconstruction) - ₹3,50,000
CPT 29881 (Arthroscopy, knee, surgical; with meniscectomy) - ₹1,00,000
user_query.txt (Text): A raw voice-to-text transcript from Aarav:
"Hi DuCO-Agent, I need to get my knee operated on soon, and Priya has some physical therapy bills lying around. We have Insurer1 (Plan A) and Insurer2 (Plan B). Can you help us figure out which plan pays first for my surgery and her bills? How much will we actually have to pay out of our own pocket? Also, we need the pre-auth letters generated for both insurers so we don't end up with a claim rejection. Please help!"

Assessment Rubric (How you will be graded)
Agentic Autonomy & Control Flow (40%): Does the system utilize true agentic behavior (reflection, tool-use, state transitions, validation loops) or is it a hardcoded linear chain? How robust is the COB logic?
Multi-Modal Integration (20%): How well does the system extract information from unstructured medical documents (MRI reports) and scanned images (PT bills, estimation sheets)?
Mathematical and Compliance Accuracy (20%): Are the claims payments, deductible rollovers, and coinsurance amounts calculated perfectly in INR according to insurance guidelines?
Output Aesthetics & Usability (20%): Is the generated cost flow visual clear? Are the pre-auth letters clinically sound, professional, and compliant? Is the audio briefing easy for a regular patient to understand?
```
