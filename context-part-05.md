## 25. Git and Branching Constraints

**These rules are MANDATORY for every human and AI contributor.**

### 25.1 No direct commits to `main`

- **Never** develop directly on `main`.
- **Never** push directly to `main`.
- All development happens on **feature branches**.
- **Protect `main`** against direct pushes wherever repository permissions allow (branch protection: require PRs, require passing checks, require review).

> The repository is private on GitHub Free, so **server-side protection of `main` is not assumed to be active** (see §25.5). The intended initial branch is `feature/project-setup`. Initial repository setup itself must follow these rules.

The assignment's wording: "You must block or avoid direct pushing to the main branch. All development must happen on feature branches (e.g., `feature/intake-agent`, `feature/cob-logic`, `feature/multi-modal-outputs`)." Semantic commits and the Pull Request workflow are evaluated ("We evaluate the commit hygiene").

### 25.2 Suggested branches

| Branch | Scope |
|---|---|
| `feature/mock-insurance-api` | Mock Insurer1/Insurer2 APIs and fixtures |
| `feature/intake-agent` | Intake and document ingestion |
| `feature/medical-agent` | Medical understanding and code validation |
| `feature/cob-logic` | COB rule evaluator and calculation engine |
| `feature/preauth-letters` | Pre-auth agent and letter generation |
| `feature/multi-modal-outputs` | Dashboard, cost flow, audio |

Additional branches (e.g., `feature/orchestration`, `feature/validation-reflection`, `docs/...`, `chore/...`) are allowed with the same rules.

### 25.3 Pull Request workflow

Every feature MUST:

1. Be developed on a dedicated feature branch.
2. Have meaningful commits.
3. Include relevant tests.
4. Be pushed to its feature branch.
5. Be submitted through a Pull Request.
6. Be merged only after appropriate review and validation.

### 25.4 Semantic (Conventional) commits

Format: `type: short imperative description` (optional scope).

Examples:

- `feat: implement multimodal document intake`
- `feat: add COB calculation engine`
- `fix: correct secondary insurer deductible handling`
- `test: add insurance calculation unit tests`
- `refactor: separate policy logic from claim calculations`
- `docs: document mock insurance API contracts`
- `chore: configure backend dependencies`

**Never** use vague messages such as "update", "changes", or "final code".

Additional example branches: `feature/project-setup` (initial branch), `feature/mock-data`, `feature/agent-orchestration`.

### 25.5 GitHub account constraints and local safeguards

- The repository is intentionally **PRIVATE** on the **GitHub Free** plan.
- A GitHub branch ruleset for `main` was explored, but GitHub warned that rulesets are **not enforced** for private repositories on this plan. Therefore:
  - Do **not** assume server-side branch protection is active.
  - Do **not** recommend upgrading to a paid plan unnecessarily.
  - Do **not** recommend making the repository public merely to enable branch protection.
  - Rely on **local Git safeguards** and discipline: verify the active branch (`git branch --show-current`) before every commit; keep the strict feature-branch + Pull Request workflow.
- A local **pre-commit hook** that blocks commits on `main` was suggested. **Verify it is actually installed** (check `.git/hooks/pre-commit`) before describing it as active. Status: `TBD / unverified`. Note that hooks are local and not versioned by default.
- A commit is local; a push uploads commits to GitHub. They are separate operations.

### 25.6 Git action labels (use in every implementation instruction)

Whenever giving implementation instructions, state explicitly whether a Git action is needed, using these labels:

| Label | Meaning |
|---|---|
| **CONTINUE WORKING** | No Git action needed yet |
| **COMMIT NOW** | A meaningful unit of work is complete; commit locally |
| **PUSH NOW** | Committed work should be uploaded to GitHub |
| **CREATE PR** | The feature branch is ready for review; open a PR targeting `main` |

Do not recommend commits or pushes after every minor change.

---

## 26. Assessment Rubric

| Dimension | Weight | Expectations |
|---|---:|---|
| **1. Agentic Autonomy and Control Flow** | **40%** | Genuine agentic architecture; tool usage; reflection; conditional execution; state transitions; validation loops; error recovery; robust COB reasoning |
| **2. Multi-Modal Integration** | 20% | Scanned image processing; OCR; PDF extraction; medical document interpretation; structured extraction from unstructured documents; accurate handling of missing/uncertain information |
| **3. Mathematical and Compliance Accuracy** | 20% | Correct payment calculations; deductible handling; coinsurance; cross-plan coordination; policy limits; INR accuracy; no duplicate reimbursement; clear patient responsibility |
| **4. Output Aesthetics and Usability** | 20% | Clean dashboard; understandable breakdown; visual cost flows; professional clinical letters; patient-friendly audio briefing |

**Assessor wording to design against (from the assignment):** agentic behavior must be true (reflection, tool use, state transitions, validation loops), **not a hardcoded linear chain**; the COB logic must be robust; payments, **deductible rollovers**, and coinsurance must be calculated correctly in INR "according to insurance guidelines" (here: according to the configured fictional policy rules, never claimed as real guidelines); the cost-flow visual must be clear; pre-auth letters must be clinically sound, professional, and compliant; the audio briefing must be easy for a regular patient to understand.

**Git hygiene is also evaluated:** the assignment states that commit hygiene is assessed, alongside the no-direct-commits-to-`main` rule, feature branches, and the Pull Request workflow (§25). Meaningful semantic commits are part of the grade, not just good practice.

**Guidance:** prioritize the 40% agentic component (visible branching, retries, reflection, HITL, audit trail that the demo can show) **without** sacrificing calculation correctness (a wrong number undermines two dimensions).

Demo tip: include at least one deliberately induced failure per branch (low-confidence OCR, mismatched total, API timeout, COB conflict, failed validation) to *show* the conditional control flow.

---

## 27. Assumptions and Missing Information

### 27.1 Not provided by the assignment (MUST be treated as unknown unless configured/confirmed)

| Missing item | Handling |
|---|---|
| Actual Plan A deductible | Mock config only (labeled fictional) |
| Actual Plan B deductible | Mock config only |
| Coinsurance percentages | Mock config only |
| Co-payments | Mock config only |
| Policy coverage limits | Mock config only |
| Procedure-specific exclusions | Mock config only |
| PT reimbursement limits / sub-limits | Mock config only; if absent → OOP undeterminable |
| Waiting periods | Mock config only; if absent → flag |
| Actual insurer COB rules | Mock config only; never presented as real |
| Pre-authorization requirements | Mock config only |
| Hospital details | `MISSING` in letters unless human-supplied |
| Surgeon details | `MISSING` in letters unless human-supplied |
| Patient member IDs | Mock API fictional values (labeled) or `MISSING` |
| Policy numbers | Mock API fictional values (labeled) or `MISSING` |
| ICD-10 for PT invoice | `MISSING` unless documented |
| ICD-10 for MRI diagnosis | Only if documented; otherwise `MISSING` (do not guess) |
| Real input files (images/PDF) | Not in repo at time of writing; `TBD` |
| Latency/throughput targets | `TBD` |
| Authentication requirements | `TBD` |

### 27.2 Working assumptions (explicit, revisable)

| ID | Assumption | Status |
|---|---|---|
| AS-1 | Illustrative policy values are fictional and used only for development/testing; always labeled `mock_config` | Adopted |
| AS-2 | Money stored as integer paise; percentages as basis points | Proposed (OD-4) |
| AS-3 | Calculation order in §11.4 is the default, configurable per policy | Proposed (OD-1) |
| AS-4 | Scenario's initial primary/secondary relationships are hypotheses to be confirmed by COB rules | Adopted |
| AS-5 | "Pre-auth letters for both insurers" refers to Aarav's surgery | Proposed (OD-10) |
| AS-6 | Priya's PT claim OOP is "cannot be determined" without PT coverage config and diagnosis | Adopted |
| AS-7 | The reimbursement model (insurer pays/reimburses vs. cashless) is not specified; treat as reimbursement/claim-based for calculation | Proposed (OD-5) |
| AS-8 | Sample patient documents are synthetic | Adopted |

### 27.3 Open decisions

| ID | Decision | Notes |
|---|---|---|
| OD-1 | Canonical order of deductible/coinsurance/copay/limits and per-policy override mechanism | Document final order here when set |
| OD-2 | Which COB contribution methods to support and their exact semantics | Fictional configurable methods only |
| OD-3 | Default precedence rule when insurer COB rules conflict (or always require human) | Must be explicit |
| OD-4 | Money/percentage representation and rounding mode (e.g., half-up vs half-even) | Document and test |
| OD-5 | Cashless vs reimbursement flow modeling | Affects claim lifecycle |
| OD-6 | Mock insurer deployment shape (one app/two apps; addressing) | |
| OD-7 | PDF generation library and letter templates | |
| OD-8 | How to present PT claim outcome when data missing (unknown vs conditional estimate) | |
| OD-9 | Source of CPT/ICD-10 reference data (licensing) | Configured table acceptable |
| OD-10 | Whether PT claim needs a pre-auth letter | Confirm with owner |
| OD-11 | Cost-flow visualization approach (Recharts Sankey vs custom SVG) | |
| OD-12 | Performance targets | |
| OD-13 | Data retention, encryption mechanism, third-party provider data terms | |
| OD-14 | Authentication/authorization approach | |
| OD-15 | Repository initialization, remote, and branch-protection setup | |
| OD-16 | Resolved for the synthetic Windows demo. Opt in with `DUCO_TTS=windows` to use local Windows PowerShell and System.Speech. Prefer an installed Indian English voice, otherwise use another installed English voice. | The API returns PCM WAV and the validated transcript. Disabled or unavailable synthesis returns the transcript. Browser playback uses HTML audio. |
| OD-17 | Final package for pure business logic under `backend/` (`services/` vs `domain/`), reconciling §18.2a and §18.2b | Record here once chosen |
| OD-18 | Order in which Aarav's and Priya's claims consume shared per-policy deductible and limits, and the exact carry-over rule | Affects rubric item on deductible rollovers |

### 27.4 Verified implementation status vs. reported setup

The project owner reports that these setup activities were **initiated or established**: GitHub repository, local clone workflow, branch strategy, feature-branch approach, directory-structure planning/setup, frontend/backend architecture planning, mock-data directory organization. **None of this was verified** by the author of this document (the inspected workspace was empty, see §27.5). Classify every item as: *confirmed completed*, *initiated but not verified*, *planned*, or *not started*. Record the verified result in `implementation-status.md`, not here.

If `context.md` already exists in the repository, **inspect and update it; do not blindly replace it.** If `implementation-status.md` or any other documentation exists, inspect it first.

### 27.5 Repository inspection result (at time of writing)

> Note: this table describes the empty cloud workspace in which this document was first drafted, **not necessarily the owner's real repository**. Re-inspect the real `duco-agent-ai-assessment` repository (current branch, repo name, directory structure, whether Next.js/FastAPI/venv/dependencies exist, config files, `.gitignore` rules, existing docs, pre-commit hook) and update this table.

| Item | Finding |
|---|---|
| Repository structure | Empty; no project files |
| Git | Working directory not a Git repository |
| Frontend/backend frameworks | None present (`TBD`; recommended stack in §18) |
| Dependencies | None present |
| Existing API endpoints / DB models | None |
| Implemented features | None |
| Existing documentation | None (this is the first document) |
| Existing architectural decisions | None; recommendations in this file are proposals |

If a future agent finds code in the repository, it MUST re-run the inspection and update this table.

---

## 28. Development Roadmap

| Phase | Name | Main deliverables |
|---:|---|---|
| 1 | Requirements and domain modeling | Domain model, state schema, glossary, decisions OD-1…OD-5 resolved or tracked, repo setup |
| 2 | Database schema and mock insurer APIs | Migrations, seed fixtures (fictional), Insurer1/Insurer2 APIs, scenario toggles, API docs |
| 3 | Multi-modal document intake | Upload API, classification, image preprocessing, OCR, PDF extraction, structured extraction with provenance/confidence, extraction validation |
| 4 | Medical understanding and code validation | Diagnosis/evidence extraction, candidate code mapping, code reference validator, uncertainty flags |
| 5 | Deterministic COB calculation engine | Money utilities, COB rule evaluator, claims calculation, breakdown, invariants, exhaustive unit tests |
| 6 | Agent orchestration and reflection | Graph, shared state, conditional routing, retries, HITL checkpoints, audit trail, validation agent |
| 7 | Pre-authorization document generation | Requirement checks, letter templates, PDF rendering, mock submission/polling, status tracking |
| 8 | Frontend dashboard and visual cost flows | Next.js app, upload UI, dashboard, cost flow, clarification UI |
| 9 | Audio briefing | Script generator grounded in validated state, TTS integration, transcript |
| 10 | Integration testing, security review, final demonstration | E2E tests, failure-injection demos, privacy/security review, documentation refresh, demo script |

Phases may overlap (e.g., Phase 5 can begin early since it is deterministic and independent of OCR/LLM). Branch mapping in §25.2.

---

## 29. Acceptance Criteria

### Per phase

**Phase 1** — Domain model and state schema documented and reviewed; all open decisions either resolved (and this file updated) or listed; repository initialized with branch protection (if permissions allow); no money-handling ambiguity remains for implementation start.

**Phase 2** — Both mock insurers run locally; all suggested endpoints implemented or explicitly documented as deferred; config-driven values (no business-rule constants in code); scenario toggles for timeout/exclusion/lapse/rejection; contracts documented in §20; tests for each endpoint; all values labeled fictional.

**Phase 3** — Given the four sample inputs, produces structured output with source refs and confidence; blurry-image retry and low-confidence escalation demonstrated; scanned-PDF OCR fallback works; invalid files rejected; surgeon-estimate total consistency check works (incl. a deliberately wrong total test); Indian number formats parsed to paise.

**Phase 4** — Extracts ACL/meniscus findings from the MRI; marks PT ICD-10 as missing without inventing; CPT candidates flagged as candidates; description-mismatch test passes; all provenance classes populated correctly.

**Phase 5** — All invariants hold under unit and property-based tests; documented calculation order implemented and configurable; missing data yields `cannot_determine`; secondary never pays more than remaining eligible/limits; paise rounding tested; auditable breakdown emitted; ≥ high coverage of domain module (target TBD, e.g., 95%).

**Phase 6** — Graph demonstrates ≥ 5 distinct conditional transitions; retries change strategy and are bounded; HITL suspend/resume works; calculation failure never releases results; audit trail reconstructs every decision; tool failure and API-timeout tests pass.

**Phase 7** — Two distinct insurer-specific PDF letters; all required fields present or visibly marked missing; no invented details; no approval claims from generation; submission/poll flow is separate and status changes come only from the mock API.

**Phase 8** — Dashboard shows all required fields; cost flow shows INR amounts with pending/estimated/confirmed labels; handles unknown values; responsive and accessible; clarification UI resolves checkpoints.

**Phase 9** — Audio briefing covers all required topics in plain language, consistent with the report numbers; transcript available; failure fallback works.

**Phase 10** — E2E run of the Sen scenario succeeds and demonstrates agentic behavior with injected failures; security review checklist (§23) completed; no PHI in logs verified; documentation (this file, README) current; demo script prepared.

### Cross-cutting acceptance criteria

- No direct commits/pushes to `main`; all work via PRs with conventional commits.
- No LLM-only financial figures anywhere.
- No assumption displayed as a confirmed fact; provenance visible for key outputs.
- No claim/pre-auth shown as approved unless the mock API returned it.
- Combined billed amount shown as ₹4,80,000 (₹4,50,000 + ₹30,000) in the Sen scenario.

---

## 30. Important Instructions for Future AI Coding Agents

Read these before changing anything.

1. **Always read `context.md` before making changes.** Treat it as the primary source of truth.
2. **Inspect the existing repository first** (structure, frameworks, dependencies, endpoints, models, docs, tests, git history) before proposing architectural changes. Update §27.5 if reality differs from this document.
3. **Do not overwrite established implementations** without understanding their purpose; preserve all existing functionality when modifying code.
4. **Follow existing naming conventions and coding standards** once they exist; where none exist, follow §18.2 and keep consistency.
5. **Do not invent business rules or insurance values.** All policy parameters come from the mock insurer configuration and are labeled fictional. Never present them as actual insurance terms or Indian regulatory rules.
6. **Do not use an LLM as the sole authority for financial calculations.** Calculations live in deterministic, tested Python (`domain/`). LLMs may explain, never compute final figures.
7. **Use integer paise** (or the documented precision strategy) for money. No floats.
8. **Keep concerns separated:** medical extraction, insurance reasoning (COB), financial calculation, orchestration, and presentation must remain in separate modules with clean interfaces.
9. **Maintain auditability and traceability:** every decision records inputs, rule/config version, rationale; extracted data keeps provenance (source ref + confidence).
10. **Never turn an assumption into a confirmed fact.** Preserve the six provenance classes (§5.2).
11. **Do not invent patient, surgeon, hospital, diagnosis, or code data.** Mark `MISSING` or request human input.
12. **Never claim a claim is approved or a pre-authorization is granted** unless the mock API explicitly returns that status. Generating a letter is not approval.
13. **Preserve the agentic design:** do not collapse the graph into a fixed linear script; keep conditional routing, reflection, bounded retries, and HITL checkpoints.
14. **Respect privacy:** no PHI in logs, commits, fixtures, or screenshots; use synthetic data.
15. **Write tests for every significant business-logic change** (see §24), including edge cases and invariants.
16. **Update `context.md` whenever an important architectural or business decision changes** (resolve ODs, record final calculation order, final API contracts, schema changes, repo layout).
17. **Git discipline:** never commit or push to `main`; use feature branches (§25.2), open Pull Requests, include tests, and use semantic commit messages. Do not use vague messages.
18. **When uncertain, mark `TBD` and ask** rather than guessing. Prefer a clearly labeled unknown over a plausible-looking fabrication.
19. **Keep the dependency footprint small;** keep OCR/LLM/TTS/DB replaceable behind interfaces.
20. **Document as you go:** add or update API contracts in §20 and decisions in §27 when you establish them.
21. **Use the exact project name `duco-agent-ai-assessment`** in paths, commands, and docs; do not rename it or create another repository.
22. **Keep `context.md` (requirements) and `implementation-status.md` (verified reality) separate.** Update the latter whenever work is completed, and never record planned work as done.
23. **Do not assume server-side protection of `main`** (private repo, GitHub Free). Check the current branch before every commit; verify whether the local pre-commit hook is installed before relying on it.
24. **Label Git guidance** with CONTINUE WORKING / COMMIT NOW / PUSH NOW / CREATE PR (§25.6); commit and push are different operations.
25. **Do not recommend paid GitHub upgrades or making the repo public** just to get branch protection.
26. **No emojis anywhere** (UI, code, docs, letters, commits). Use icons from an icon library in the UI (§17.5a) and plain-text status labels in documents.
27. **Do not create unnecessary files**, and do not modify existing application source code when the task is documentation only.

---

---

## Appendix A. Original assignment text (preserved verbatim for traceability)

> Source of truth for scenario facts and grading wording. If anything above appears to conflict with this appendix on scenario facts, this appendix wins; record the conflict in §27.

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

*End of context.md.*
