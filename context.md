# DuCO-Agent — Project Context & Handover Document

> **Official project / repository name: `duco-agent-ai-assessment`.** Use this exact name in local paths, GitHub references, terminal commands, documentation, and configuration. Do **not** rename the project or create another repository unless explicitly instructed. The product is called "DuCO-Agent"; the repository is `duco-agent-ai-assessment`.
> **Repository visibility:** PRIVATE (GitHub Free plan). See §25.5 for the consequences for branch protection.
> **Two-document rule:** `context.md` (this file) defines what the project *is supposed to do* (requirements, constraints, architecture, rules). `implementation-status.md` defines what has *actually been built and verified*. Never confuse planned with completed work (§27.4).

> **Status of this document:** Single source of truth for the DuCO-Agent project.
> **Repository state when this document was written:** Empty. No source code, no `package.json` / `pyproject.toml`, no database models, no API endpoints, no existing documentation, and the working directory was **not** a Git repository (no `.git`). Everything below describing architecture, APIs, schemas, and features is a **specification / recommendation, not a description of existing code**. Nothing is implemented yet.
> **Convention used in this file:** `MUST` / `MUST NOT` = mandatory requirement from the project specification. `SHOULD` / `RECOMMENDED` = recommendation that may be replaced with justification. `TBD` = unknown / undecided. `OD-n` = open decision (see §27).

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Problem Statement](#2-problem-statement)
3. [Business Scenario](#3-business-scenario)
4. [Stakeholders and User Roles](#4-stakeholders-and-user-roles)
5. [Input Documents and Data Sources](#5-input-documents-and-data-sources)
6. [Functional Requirements](#6-functional-requirements)
7. [Non-Functional Requirements](#7-non-functional-requirements)
8. [Insurance Domain Concepts](#8-insurance-domain-concepts)
9. [Coordination of Benefits Logic](#9-coordination-of-benefits-logic)
10. [Mock Insurance API Requirements](#10-mock-insurance-api-requirements)
11. [Claims Calculation Requirements](#11-claims-calculation-requirements)
12. [Multi-Agent Architecture](#12-multi-agent-architecture)
13. [Agent State and Workflow](#13-agent-state-and-workflow)
14. [Tool Calling and Integration Requirements](#14-tool-calling-and-integration-requirements)
15. [Medical Data Extraction](#15-medical-data-extraction)
16. [Pre-Authorization Requirements](#16-pre-authorization-requirements)
17. [Output Requirements](#17-output-requirements)
18. [Technical Architecture](#18-technical-architecture)
19. [Database and Data Models](#19-database-and-data-models)
20. [API Contracts](#20-api-contracts)
21. [Error Handling and Recovery](#21-error-handling-and-recovery)
22. [Validation and Reflection](#22-validation-and-reflection)
23. [Security and Privacy](#23-security-and-privacy)
24. [Testing Strategy](#24-testing-strategy)
25. [Git and Branching Constraints](#25-git-and-branching-constraints)
26. [Assessment Rubric](#26-assessment-rubric)
27. [Assumptions and Missing Information](#27-assumptions-and-missing-information)
28. [Development Roadmap](#28-development-roadmap)
29. [Acceptance Criteria](#29-acceptance-criteria)
30. [Important Instructions for Future AI Coding Agents](#30-important-instructions-for-future-ai-coding-agents)

---

## 1. Project Overview

**Project name:** DuCO-Agent (Dual-Coverage Coordination-of-Benefits Agent)

**One-line description:** An agentic, multi-modal AI system that helps people with two health insurance policies work out which insurer pays first, how much each insurer pays, how much the patient pays out of pocket (OOP), and produces insurer-specific pre-authorization letters.

**What the system does end to end:**

1. Ingests unstructured medical/financial documents (scanned image, PDF, photo, plain-text voice transcript).
2. Interprets clinical information (diagnoses, procedures, candidate CPT/ICD-10 codes).
3. Calls mock insurance APIs (Insurer1, Insurer2) for policy, eligibility, benefits, and COB rules.
4. Decides primary vs. secondary coverage **from configured rules**, never from hardcoded assumptions.
5. Computes reimbursements with a **deterministic** calculation engine (integer paise, unit-tested).
6. Validates and reflects on its own work; retries, escalates to a human, or refuses to emit unsupported results.
7. Generates two pre-authorization letters (one per insurer), a financial dashboard, a visual cost flow, and a patient-friendly audio briefing.

**Why "agentic" matters (this is the largest scoring dimension, 40%):** The system MUST NOT be a linear pipeline or a chatbot. It must plan, choose tools, branch conditionally on shared state, reflect on results, recover from failure, and pause for human input. See §12–§13 and §22.

**Capabilities the project must demonstrate:**

- Multi-modal document understanding
- Autonomous task planning
- Tool calling and API orchestration
- State management and conditional execution
- Insurance-policy reasoning
- Deterministic financial calculations
- Reflection and validation loops
- Error handling and human-in-the-loop intervention
- Multi-modal output generation

---

## 2. Problem Statement

People covered by two health insurance policies (for example, a married couple who each hold an employer policy and have enrolled each other as dependents) face several difficulties:

- It is unclear which insurer should be billed first (primary) and which second (secondary).
- The secondary insurer does **not** automatically pay the entire remaining balance; its liability depends on its own deductible, coinsurance, co-payment, limits, exclusions, and COB clauses.
- Pre-authorization requirements differ per insurer; missing or inconsistent paperwork leads to claim rejection.
- Source documents (invoices, estimates, imaging reports) are unstructured, may lack medical codes, and may contain arithmetic or data inconsistencies.
- Patients cannot easily see the total they will really pay.

**DuCO-Agent's job:** turn those messy inputs into a defensible, auditable, explainable answer — *which plan pays first, what each pays, what the patient pays, and what paperwork is needed* — while being honest about anything unknown.

**Jurisdiction constraint (MANDATORY):** The scenario is set in **India (Mumbai)**. The system MUST NOT blindly apply United States COB conventions (e.g., the NAIC "birthday rule" or US-specific primary/secondary ordering) or assume every dual-coverage scenario follows one universal rule. Payment order, contribution rules, reimbursement restrictions and policy interactions MUST be represented as **configurable, fictional policy rules supplied by the mock insurer APIs**. Invented parameters MUST NOT be presented as real insurance terms, and nothing in this project is legal or regulatory advice.

---

## 3. Business Scenario

### 3.1 People

Priya Sen and Aarav Sen are a married couple living in Mumbai, India. Both are working professionals with corporate health insurance through their respective employers. They cross-enrolled each other as dependents, creating **dual coverage**.

### 3.2 Policies

| Plan | Insurer | Primary policyholder | Dependent |
|---|---|---|---|
| **Plan A** | Insurer1 | Priya | Aarav |
| **Plan B** | Insurer2 | Aarav | Priya |

### 3.3 Initial coverage relationships (scenario-stated hypothesis)

| Patient | Plan where patient is the policyholder (initial hypothesis for primary) | Plan where patient is a dependent (initial hypothesis for secondary) |
|---|---|---|
| Aarav | Plan B (Insurer2) | Plan A (Insurer1) |
| Priya | Plan A (Insurer1) | Plan B (Insurer2) |

> **Important:** These are the scenario's *initial stated relationships*. They MUST NOT be treated as universally sufficient proof of payment priority. The COB Decision Agent must confirm or override them using COB rules retrieved from the mock insurer APIs (§9).

### 3.4 Claims

**Aarav — planned ACL reconstruction surgery**

- Sports-related knee injury.
- MRI report confirms a **complete ACL tear** and a **medial meniscus tear**.
- Surgeon's estimate:

| CPT code | Procedure | Amount (INR) |
|---|---|---:|
| 29888 | Arthroscopically aided ACL reconstruction | ₹3,50,000 |
| 29881 | Arthroscopy, knee, surgical; with meniscectomy | ₹1,00,000 |
| | **Total** | **₹4,50,000** |

(Descriptions are exactly as stated on the surgeon's billing sheet in the assignment. A shorter paraphrase also appears in the brief: "Knee arthroscopy with meniscectomy". Both refer to the same codes. Descriptions MUST be validated against a configured or authoritative code reference at implementation time; see §15. The official CPT descriptors may be worded differently, and the document wording is what gets extracted.)

**Priya — physical therapy (PT) invoice**

- Recently completed a series of PT sessions for chronic back pain.
- Unpaid clinic invoice, **total ₹30,000**.
- The invoice does **not** explicitly contain ICD-10 or CPT codes.
- Candidate CPT mappings mentioned by the assignment (candidates only, **not** confirmed billable services):
  - **97161** — Physical therapy evaluation, low complexity (only where supported by the document)
  - **97110** — Therapeutic exercise
- ICD-10 diagnosis MUST come from actual documentation or be flagged as **missing**. The system MUST NOT invent a diagnosis.

**Combined medical expenses: ₹4,80,000** (₹4,50,000 + ₹30,000). Amounts in paise: 45,000,000 + 3,000,000 = 48,000,000.

### 3.5 Questions the user wants answered

1. Which plan pays first for Aarav's surgery, and for Priya's PT bills?
2. How much will the couple actually pay out of pocket?
3. Generate pre-authorization letters for both insurers to avoid claim rejection.

### 3.6 Expected user query (voice-to-text transcript)

> "Hi DuCO-Agent, I need to get my knee operated on soon, and Priya has some physical therapy bills lying around. We have Insurer1 (Plan A) and Insurer2 (Plan B). Can you help us figure out which plan pays first for my surgery and her bills? How much will we actually have to pay out of our own pocket? Also, we need the pre-auth letters generated for both insurers so we don't end up with a claim rejection. Please help!"

The Intake Agent MUST identify: Aarav's surgery claim; Priya's PT reimbursement claim; both policies; the primary/secondary question; the OOP requirement; the pre-authorization letter requirement.

---

## 4. Stakeholders and User Roles

| Role | Description | Key needs |
|---|---|---|
| **Patient / policyholder (end user)** — e.g., Aarav, Priya | Uploads documents, asks questions, confirms or corrects extracted data | Plain-language answers, accurate OOP, letters ready to submit |
| **Couple / household (case owner)** | Both spouses may co-own one case with two patients | Combined view of both claims |
| **Human reviewer (human-in-the-loop)** | Usually the user; resolves low-confidence extraction, policy conflicts, missing data | Clear, minimal clarification prompts with evidence |
| **Insurer1 / Insurer2 (simulated)** | Mock API providers | Receive pre-auth/claim requests, return fictional statuses |
| **Treating surgeon / hospital (external)** | Source of estimate and clinical justification; details not provided in the assignment | Letters reference them only where data exists |
| **Evaluators / assessors** | Grade against the rubric (§26) | Demonstrable agentic behavior, accurate math, polish |
| **Developers / future AI coding agents** | Build and maintain the system | This document |

User roles in the application (RECOMMENDED, TBD whether authentication is in scope): `patient`, `reviewer`, `admin/dev`.

---

## 5. Input Documents and Data Sources

The system MUST process four inputs.

| # | File | Type | Contains | Processing |
|---|---|---|---|---|
| 1 | `priya_pt_invoice.png` | Scanned image, slightly crumpled, with hand-written notes by the clinic's billing administrator | Priya's PT clinic invoice, ₹30,000, no ICD-10/CPT | Preprocess (deskew, denoise, contrast), OCR, handwriting recognition where supported, extract patient/clinic/date(s) of service/treatments/amounts/total, propose **candidate** CPT codes, flag missing clinical info |
| 2 | `aarav_mri_report.pdf` | PDF | MRI: complete ACL tear + medial meniscus tear | Native text extraction (PyMuPDF), OCR fallback if scanned, extract patient identity, findings, diagnosis, anatomy, evidence |
| 3 | `surgeon_estimate.jpg` | Image | CPT 29888 ₹3,50,000; CPT 29881 ₹1,00,000; total ₹4,50,000 | OCR + image understanding, extract codes/descriptions/amounts, recompute total, validate consistency |
| 4 | `user_query.txt` | Plain text | Voice-to-text transcript (§3.6) | Intent and entity extraction |

### 5.0 Assignment wording for the inputs (preserved)

- `priya_pt_invoice.png`: a scanned, **slightly crumpled** invoice of Priya's PT sessions. It contains **hand-written notes by the clinic's billing administrator**, dates of service, and total charges (₹30,000), but does **not** explicitly state ICD-10 or CPT codes. The agent must **infer or look up** candidate codes (e.g., mapping "Physical Therapy Evaluation and Therapeutic Exercise" to CPT 97161 and 97110). Per §15 these remain candidates, never confirmed billable services.
- `aarav_mri_report.pdf`: knee MRI radiology report (clinical text) confirming a "complete tear of the anterior cruciate ligament (ACL)" and "medial meniscus tear."
- `surgeon_estimate.jpg`: a snapshot of the surgeon's billing sheet listing CPT 29888 (₹3,50,000) and CPT 29881 (₹1,00,000).
- `user_query.txt`: raw voice-to-text transcript from **Aarav**.
- The assignment states: "you should write code to parse/simulate them as inputs." The four files are therefore mock/synthetic inputs created by the project team, designed to reproduce these conditions (crumpled scan, handwriting, no codes on the invoice). Image distortion (crease, skew, shadow) MUST be part of the synthetic invoice so that preprocessing and retry logic are genuinely exercised.

### 5.1 Expected values (for tests and sanity checks)

- Surgeon estimate: 29888 → ₹3,50,000; 29881 → ₹1,00,000; stated total ₹4,50,000. The system MUST recompute the sum of line items and **detect any discrepancy** between line items and the stated total.
- MRI: complete ACL tear; medial meniscus tear.
- PT invoice: total ₹30,000.

> The actual binary input files are **not** part of the repository at the time of writing. Their presence, exact layout, and OCR quality are `TBD`. Do not assume the extracted text equals the "expected values" — expected values are test oracles, not extraction results.

### 5.2 Data provenance classes (MANDATORY)

Every datum in the system MUST carry one of these classes and never be silently promoted to a stronger class:

| Class | Meaning | Example |
|---|---|---|
| `assignment_fact` | Supplied by the project specification | Priya and Aarav are married; Plan A/Plan B structure |
| `extracted` | Read from an uploaded document (with source reference + confidence) | "29888 — ₹3,50,000" from `surgeon_estimate.jpg` |
| `inferred` | Derived by reasoning (LLM or rules) and not stated in a document | Candidate CPT 97110 for PT sessions |
| `mock_config` | Fictional value from the mock insurer configuration | Deductible, coinsurance, limits |
| `missing` | Required but not available | Priya's ICD-10 code |
| `human_confirmed` | Explicitly confirmed/entered by a user | Reviewer confirms OCR-corrected amount |

---

## 6. Functional Requirements

Priority: **M** = mandatory (from spec), **R** = recommended.

| ID | Requirement | Pri |
|---|---|---|
| FR-01 | Accept user query + up to four input files via UI and API | M |
| FR-02 | Classify each uploaded document (PT invoice, MRI report, surgeon estimate, user query) and reject/flag unsupported formats | M |
| FR-03 | Create an execution plan from the user's request and the documents available; track missing inputs | M |
| FR-04 | Extract structured data from images (OCR) with preprocessing and retry | M |
| FR-05 | Extract text from PDFs, with OCR fallback for scanned PDFs | M |
| FR-06 | Retain source reference (document, page, region/bbox where possible) and confidence for every extracted field | M |
| FR-07 | Detect discrepancies (e.g., line-item sum ≠ stated total) | M |
| FR-08 | Extract diagnoses and clinical evidence; map **candidate** CPT/ICD-10 codes; flag uncertainty; never invent diagnoses | M |
| FR-09 | Validate code–description consistency against an authoritative or configured reference | M |
| FR-10 | Query Insurer1 and Insurer2 mock APIs: policy, member, eligibility, coverage, benefits, COB rules | M |
| FR-11 | Determine primary/secondary insurer per patient/claim using configurable rules; record rationale | M |
| FR-12 | Compute eligible expense, deductible, coinsurance, co-payment, limits, sub-limits, exclusions, primary and secondary payments, OOP — deterministically | M |
| FR-13 | Produce an auditable per-claim financial breakdown | M |
| FR-14 | Refuse to state a final OOP when required policy data is missing; state precisely what is missing | M |
| FR-15 | Validation/reflection loop over extraction, math, eligibility, code consistency, completeness | M |
| FR-16 | Conditional routing: retry, escalate to human, branch on policy conflict, block unsupported outputs | M |
| FR-17 | Human-in-the-loop checkpoints with resumable state | M |
| FR-18 | Check pre-authorization requirements per insurer and procedure, including verifying whether the surgeon's clinical codes (CPT 29888, 29881) require pre-authorization | M |
| FR-18a | Apply **cross-plan deductibles** and handle **deductible rollover/carry-over** (deductible consumed by the primary claim reducing what remains for later claims in the same policy period, and amounts carried across claims or periods only as the configured policy rules say) | M |
| FR-19 | Generate two separate insurer-specific pre-authorization letters (PDF) | M |
| FR-20 | Track pre-auth status per insurer: `not_started`, `draft`, `submitted`, `pending`, `approved`, `rejected`, `clarification_required` — set only by explicit mock API responses | M |
| FR-21 | Financial dashboard | M |
| FR-22 | Visual cost flow (Total → Primary → Secondary → Patient) distinguishing pending / estimated / confirmed amounts | M |
| FR-23 | Patient-friendly audio briefing (TTS) | M |
| FR-24 | Final case report | M |
| FR-25 | Full audit trail of agent decisions, tool calls, state transitions, and human actions | M |
| FR-26 | Mock claim submission and status polling (`POST/GET /insurance/claims`) | R (listed as suggested endpoint) |
| FR-27 | Multi-case support / case persistence and resume | R |
| FR-28 | Streaming progress updates to the UI | R |

---

## 7. Non-Functional Requirements

| Area | Requirement |
|---|---|
| **Modularity** | Clear separation of frontend, backend API, agent orchestration, and business logic (insurance rules, calculation engine). Replaceable OCR, LLM, TTS, and database layers behind interfaces. |
| **Maintainability** | Typed code, consistent naming, small modules, docs updated with decisions (this file). |
| **Scalability** | Stateless API workers; case state persisted in DB so any worker can resume a case; async job execution for OCR/LLM/TTS. |
| **Reliability** | Timeouts and bounded retries on every external call (LLM, OCR, TTS, mock APIs); idempotent tool calls; graceful degradation. |
| **Observability** | Structured logs with correlation (`case_id`, `run_id`, `step_id`); metrics for node latency, retries, validation failures; tracing of agent graph. **No raw PHI in logs.** |
| **Error handling** | Typed errors, retry policies, fallbacks, human escalation (§21). |
| **Auditability** | Every decision records inputs, rule/version used, rationale, and timestamp (append-only audit log). |
| **Type safety** | Pydantic models in Python; TypeScript strict mode in the frontend; shared API schemas (e.g., generated from OpenAPI). |
| **Input validation** | Validate file type (magic bytes, not just extension), size, page count, and content; validate all API payloads. |
| **Secure document handling** | Encrypted-at-rest storage, access control, retention/deletion policy (§23). |
| **Privacy** | Minimize PHI exposure in logs, prompts, and third-party calls; redact where feasible. |
| **Timeouts/retries** | Configurable per tool; exponential backoff with jitter; circuit-breaker for repeated failures. |
| **Reproducibility** | Deterministic financial calculations; same inputs + same policy config version ⇒ same output. |
| **Testability** | Business logic is pure and unit-testable; LLM/OCR/TTS mockable; fixtures for the Sen scenario. |
| **Performance (TBD)** | No numeric latency targets were specified; define targets in a later decision (OD-12). |
| **Accessibility (R)** | Dashboard usable with keyboard/screen reader; audio briefing has a text transcript. |

---

## 8. Insurance Domain Concepts

> These are general definitions to align terminology. **Specific numerical behavior in this project comes only from configured mock policy data** and is fictional.

| Term | Meaning in this project |
|---|---|
| **Dual coverage** | A person is covered under two policies (e.g., as policyholder on one and dependent on another). |
| **Policyholder / primary member** | The person who holds/owns the policy (here: employee under a corporate policy). |
| **Dependent** | A person covered under someone else's policy (here: spouse). |
| **Coordination of Benefits (COB)** | The process of determining how two or more policies share payment for the same claim so total reimbursement does not exceed the expense. |
| **Primary insurer** | The insurer determined (by configured rules) to be billed first for a claim. |
| **Secondary insurer** | The insurer billed after the primary has processed; its liability is computed per its own rules, not automatically "the rest." |
| **Billed charges** | Amount the provider charges (e.g., ₹4,50,000 estimate; ₹30,000 invoice). |
| **Eligible expense** | The portion of billed charges recognized as potentially payable after removing exclusions/non-covered items and applying any per-item caps. |
| **Approved amount** | Amount an insurer approves (e.g., via pre-auth or claim adjudication); only set from explicit insurer responses. |
| **Insurer payment** | Amount an insurer actually pays/will pay. |
| **Patient responsibility / OOP** | Amount the patient pays after insurer payments. |
| **Deductible** | Amount the member bears before the insurer begins paying (per policy rules). |
| **Remaining deductible** | Deductible not yet met in the current policy period. |
| **Coinsurance** | Percentage split of eligible expense (after deductible) between insurer and member. |
| **Co-payment (copay)** | Fixed amount (or fixed rule) borne by the member per claim/service. |
| **Annual coverage limit / remaining limit** | Maximum the insurer pays in the policy period; the remaining part after prior claims. |
| **Sub-limit** | A cap for a specific treatment/category/procedure (e.g., PT sub-limit). |
| **Exclusion** | Treatment/condition/item not covered. |
| **Waiting period** | Time after policy start before certain conditions are covered. |
| **Pre-authorization (pre-auth)** | Request for insurer approval before a planned procedure. |
| **CPT code** | Procedure code (e.g., 29888). |
| **ICD-10 code** | Diagnosis code (e.g., for ACL tear / back pain — specific codes to be validated against a reference, never guessed). |
| **INR / paise** | Currency; 1 INR = 100 paise. All internal money uses integer paise. |

---

## 9. Coordination of Benefits Logic

### 9.1 Principles (MANDATORY)

1. **Configurable, not hardcoded.** COB ordering and contribution rules are returned by `GET /insurance/cob-rules/{member_id}` from each mock insurer and interpreted by the COB Decision Agent / rule engine.
2. **India context; no US-law assumptions.** Do not implement or assert US COB conventions as defaults. Do not claim any rule reflects actual Indian regulation or actual insurer terms.
3. **Initial relationships are hypotheses.** The table in §3.3 is the starting point only.
4. **Never assume the secondary pays the full remainder.**
5. **No unsupported guess on conflict.** If the two insurers' rules conflict or are incomplete: flag the conflict; either ask a human, or apply an **explicitly defined and documented precedence rule** (OD-3); record the rationale.
6. **Never silently convert assumptions to facts.**

### 9.2 Determinations the system MUST produce (per patient, per claim)

1. Which insurer is primary
2. Which insurer is secondary
3. Whether the treatment is covered (each insurer)
4. Whether the procedure requires pre-authorization (each insurer)
5. Applicable deductible
6. Remaining deductible
7. Coinsurance percentage
8. Co-payment
9. Coverage limits (annual, remaining, sub-limits)
10. Exclusions
11. Secondary claim eligibility
12. Maximum payable amounts (each insurer)
13. Final patient responsibility

### 9.3 Proposed COB decision procedure (RECOMMENDED design; rule content comes from mock config)

```mermaid
flowchart TD
    A["Start: claim for patient P with plans A and B"] --> B["Fetch eligibility and COB rules for P from both insurers"]
    B --> C{"Both policies active and P covered?"}
    C -- "No" --> C1["Single-policy path or non-covered path"]
    C -- "Yes" --> D{"Rules complete and consistent?"}
    D -- "No" --> E{"Explicit precedence rule configured?"}
    E -- "Yes" --> F["Apply precedence rule and record rationale"]
    E -- "No" --> G["Raise human checkpoint: COB_CONFLICT"]
    G --> H["Human clarification"]
    H --> F
    D -- "Yes" --> I["Evaluate configured ordering rule, e.g. patient is policyholder on plan X"]
    I --> J["Compare with initial hypothesis from scenario"]
    J --> K{"Matches hypothesis?"}
    K -- "Yes" --> L["Record decision with source: mock_config"]
    K -- "No" --> M["Record override and rationale; flag for validation"]
    F --> L
    M --> L
    L --> N["Output: primary, secondary, rationale, confidence, missing data"]
```

### 9.4 COB rule schema (proposed; fictional rule content)

COB rules are data. A rule entry might look like this (**all values illustrative; not actual insurer terms**):

```json
{
  "cob_rules_version": "mock-2026-01",
  "member_id": "MOCK-MEM-B-AARAV",
  "ordering_rules": [
    {
      "rule_id": "ORD-1",
      "description": "Plan in which the patient is the policyholder is primary (FICTIONAL mock rule)",
      "condition": { "patient_role_in_plan": "policyholder" },
      "result": "this_plan_is_primary",
      "priority": 1
    }
  ],
  "secondary_contribution": {
    "method": "standard_on_remaining_balance",
    "applies_own_deductible": true,
    "applies_own_coinsurance": true,
    "applies_own_copay": true,
    "cap": "min(own_benefit, remaining_eligible_after_primary)"
  },
  "restrictions": {
    "secondary_requires_primary_eob": true,
    "secondary_excludes_copay_already_paid_by_member": false
  },
  "disclaimer": "FICTIONAL mock configuration for development and testing"
}
```

Supported `secondary_contribution.method` values are an open design item (OD-2). Candidate methods to support as *configurable options* (none asserted as real regulation): `standard_on_remaining_balance`, `capped_at_remaining_balance`, `non_duplication`, `no_secondary_benefit`. Each MUST be unit-tested and documented when implemented.

### 9.5 Decision output

```json
{
  "patient": "Aarav Sen",
  "claim_id": "CLM-AARAV-ACL",
  "primary": { "insurer": "Insurer2", "plan": "B", "basis": "mock_config", "rule_id": "ORD-1" },
  "secondary": { "insurer": "Insurer1", "plan": "A", "basis": "mock_config", "rule_id": "ORD-1" },
  "matches_initial_hypothesis": true,
  "rationale": "Configured rule ORD-1 (fictional): policyholder plan is primary.",
  "conflicts": [],
  "missing_data": [],
  "status": "determined",
  "requires_human_review": false
}
```

---

## 10. Mock Insurance API Requirements

### 10.1 Overview

The system MUST simulate two insurers: **Insurer1** (Plan A) and **Insurer2** (Plan B). Each exposes mock endpoints returning realistic but **fictional** data.

- Implementation RECOMMENDED as FastAPI services (either one app with two mounted routers/prefixes or two apps) — OD-6.
- Policy values MUST be configurable via data files or database seeds (e.g., JSON/YAML/SQL fixtures), **not** hardcoded in business logic.
- All monetary values use INR; wire format RECOMMENDED as integer paise (`*_paise`) to avoid floats (OD-4).
- API final contracts MUST be documented in §20 once established. The endpoint list below is from the specification as **suggestions**.

### 10.2 Suggested endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/insurance/policies/{policy_id}` | Policy details (status, period, limits, deductible, etc.) |
| GET | `/insurance/members/{member_id}` | Member details and role (policyholder/dependent) |
| GET | `/insurance/coverage/{member_id}` | Treatment-specific coverage for the member |
| GET | `/insurance/eligibility/{member_id}` | Eligibility/active status for a date or service |
| GET | `/insurance/benefits/{member_id}` | Deductible, remaining deductible, coinsurance, copay, limits, remaining limits |
| GET | `/insurance/cob-rules/{member_id}` | COB rules applicable to the member |
| POST | `/insurance/preauthorization` | Submit a pre-authorization request |
| GET | `/insurance/preauthorization/{request_id}` | Poll pre-auth status |
| POST | `/insurance/claims` | Submit a claim |
| GET | `/insurance/claims/{claim_id}` | Poll claim status |

Routing between the two insurers (path prefix `/insurer1/...` vs `/insurer2/...`, separate ports, or an `X-Insurer` header) is TBD (OD-6).

### 10.3 Required mock policy configuration fields

| Field | Notes |
|---|---|
| Policy identifier | Fictional |
| Insurer name | Insurer1 / Insurer2 |
| Primary policyholder | Priya (Plan A) / Aarav (Plan B) |
| Dependent members | Aarav (Plan A) / Priya (Plan B) |
| Policy status | active/lapsed/etc. |
| Coverage period | start/end dates |
| Annual coverage limit | paise |
| Remaining coverage limit | paise |
| Deductible | paise |
| Remaining deductible | paise |
| Coinsurance | insurer share % and member share % |
| Co-payment | fixed paise or rule |
| Treatment-specific coverage | per CPT/category, incl. PT |
| Exclusions | per CPT/category/condition |
| Pre-authorization requirements | per CPT/category, thresholds |
| COB rules | see §9.4 |
| Claim submission rules | documents required, time limits, EOB requirements |

### 10.4 Example mock policy record (ALL VALUES ARE FICTIONAL EXAMPLES)

```json
{
  "_disclaimer": "FICTIONAL example for development/testing. Not real insurance data.",
  "policy_id": "MOCK-POL-B-0001",
  "insurer": "Insurer2",
  "plan": "B",
  "status": "active",
  "coverage_period": { "start": "2026-04-01", "end": "2027-03-31" },
  "primary_policyholder": { "name": "Aarav Sen", "member_id": "MOCK-MEM-B-AARAV" },
  "dependents": [{ "name": "Priya Sen", "member_id": "MOCK-MEM-B-PRIYA" }],
  "money_unit": "paise",
  "annual_limit_paise": 50000000,
  "remaining_limit_paise": 50000000,
  "deductible_paise": 1000000,
  "remaining_deductible_paise": 1000000,
  "coinsurance": { "insurer_pct_bp": 8000, "member_pct_bp": 2000 },
  "copay_paise": 0,
  "calculation_order": ["exclusions", "sublimits", "deductible", "coinsurance", "copay", "limits"],
  "treatment_coverage": {
    "29888": { "covered": true, "preauth_required": true },
    "29881": { "covered": true, "preauth_required": true },
    "97110": { "covered": null, "note": "TBD in config - PT coverage not provided by assignment" }
  },
  "exclusions": [],
  "claim_submission_rules": { "documents_required": ["bill", "discharge_summary"], "time_limit_days": 30 }
}
```

(Percentages use basis points, e.g., 8000 bp = 80.00%, to avoid floats.)

### 10.5 Mock behavior requirements

- Deterministic by default; scenario-switchable (e.g., header or config flag) to simulate: timeout, 5xx, member not found, policy lapsed, exclusion, pre-auth rejection, clarification-required, partial data.
- Pre-auth and claim statuses progress only through the mock API (simulating insurer decisions). **Generating a letter never changes a status to approved.**
- Document every final endpoint, schema, error code, and scenario toggle in §20 when built.

---

## 11. Claims Calculation Requirements

### 11.1 Core rules (MANDATORY)

1. Calculations are implemented in **deterministic, testable Python modules**. An LLM MUST NOT be the sole authority for any financial figure. An LLM may *explain* results; it may not *produce* them.
2. Monetary arithmetic uses **integer paise** (documented precision strategy). No binary floating point for money. Percentages as integer basis points or `Decimal`/`Fraction`, with an explicit rounding mode (OD-4).
3. Calculations MUST be reproducible and unit-testable, with the policy-config version recorded in the output.
4. Keep a clear distinction among: **billed charges**, **eligible expenses**, **approved amounts**, **insurer payments**, **patient responsibility**.
5. Never reimburse more than the eligible expense; never exceed applicable policy limits; avoid duplicate reimbursement (total insurer payments ≤ eligible expense ≤ billed charges).
6. The secondary insurer never automatically pays the entire unpaid balance.
7a. Support **deductible rollover** (the assignment's rubric calls out "deductible rollovers"): remaining deductible is updated after each claim processed under a policy within the same period (e.g., Aarav's surgery consuming Plan B's deductible before a later claim), and any carry-over between claims or periods follows only the configured policy rule. Cross-plan deductibles are tracked separately per policy; one plan's deductible never reduces the other's unless a configured rule says so. Processing order of multiple claims against one policy MUST be defined and documented (OD-18).
7. Define and document the **exact order** of deductible, coinsurance, co-payment, and limits (below), and document insurer-rule ambiguities.
8. If required policy data is missing, return `status: "cannot_determine"` with the list of missing fields — **never invent a figure**.

### 11.2 Supported capabilities

Eligible expenses · deductibles · remaining deductibles · coinsurance · co-payments · annual limits · sub-limits · exclusions · primary insurer payments · secondary insurer payments · COB restrictions · coordination adjustments · patient out-of-pocket expenses.

### 11.3 Reporting structure (MANDATORY shape)

```
Total submitted expense (billed)
  → Eligible expense
    → Primary insurer liability
      → Primary insurer payment
        → Remaining eligible expense
          → Secondary insurer liability
            → Secondary insurer payment
              → Final patient responsibility
```

Identity checks that MUST hold: `primary_payment + secondary_payment + patient_responsibility_on_eligible + non_eligible_amount = billed`, and `primary_payment + secondary_payment ≤ eligible_expense`.

### 11.4 Proposed per-insurer calculation order (RECOMMENDED; **configurable per policy**, OD-1)

For one insurer processing one claim (all integer paise):

1. **Eligible expense**: `billed − excluded/non-covered − amounts above per-item caps`.
2. **Sub-limit cap**: apply procedure/category sub-limits to the eligible amount (if configured).
3. **Deductible**: `ded_applied = min(remaining_deductible, eligible)`; `post_ded = eligible − ded_applied`.
4. **Coinsurance**: `insurer_share = round(post_ded × insurer_pct_bp / 10000)` using the documented rounding mode; `member_coins = post_ded − insurer_share`.
5. **Co-payment**: apply per policy config (fixed deduction from insurer share, or before coinsurance — configurable `copay_order`).
6. **Limit cap**: `payment = min(insurer_share_after_copay, remaining_annual_limit, applicable_sublimit_remaining)`.
7. **Liability vs payment**: *liability* = benefit computed before caps from limits; *payment* = after caps. Keep both in the breakdown.

### 11.5 Secondary processing (proposed; depends on configured COB method, OD-2)

1. `remaining_eligible = eligible_expense − primary_payment`  (never negative).
2. Secondary computes its liability per its configured `secondary_contribution.method` using **its own** deductible, coinsurance, copay, limits, and exclusions (e.g., `standard_on_remaining_balance` applies its normal benefit logic to `remaining_eligible`).
3. `secondary_payment = min(secondary_liability, remaining_eligible, secondary_remaining_limit)`.
4. `patient_responsibility = billed − primary_payment − secondary_payment` (including non-eligible amounts, itemized separately).
5. Enforce no-duplicate-reimbursement invariant and clamp at zero.

### 11.6 Illustrative worked example (FICTIONAL numbers — NOT real policy data)

Assume (example only): Plan B (primary for Aarav) has remaining deductible ₹10,000, insurer coinsurance 80%, no copay, remaining limit ₹5,00,000. Plan A (secondary) has remaining deductible ₹0, insurer coinsurance 70%, no copay, large remaining limit. Method `standard_on_remaining_balance`. Surgery billed = eligible = ₹4,50,000.

| Step | Amount |
|---|---:|
| Eligible expense | ₹4,50,000 |
| Primary deductible applied | ₹10,000 |
| Post-deductible amount | ₹4,40,000 |
| Primary liability (80%) | ₹3,52,000 |
| Primary payment (≤ remaining limit ₹5,00,000) | ₹3,52,000 |
| Remaining eligible | ₹98,000 |
| Secondary liability (70% × ₹98,000) | ₹68,600 |
| Secondary payment | ₹68,600 |
| **Patient responsibility** | **₹29,400** |

Check: ₹3,52,000 + ₹68,600 = ₹4,20,600 ≤ ₹4,50,000 (check passed). This example only demonstrates mechanics; real figures MUST come from configured mock data, and the app MUST label any such figures as *estimated/mock*.

### 11.7 Priya's PT claim

Coverage of PT, referral/diagnosis requirements, sub-limits, and visit caps are **unknown** (not in the assignment). Until mock configuration and a documented ICD-10/medical-necessity basis exist, the system MUST report that the final OOP for the ₹30,000 invoice **cannot yet be determined** or give a clearly labeled conditional/estimated result (OD-8).

### 11.8 Auditable breakdown (example structure)

```json
{
  "claim_id": "CLM-AARAV-ACL",
  "currency": "INR",
  "money_unit": "paise",
  "policy_config_versions": { "primary": "mock-2026-01", "secondary": "mock-2026-01" },
  "rounding_mode": "ROUND_HALF_UP",
  "billed_paise": 45000000,
  "excluded_paise": 0,
  "eligible_paise": 45000000,
  "primary": {
    "insurer": "Insurer2",
    "deductible_applied_paise": 1000000,
    "coinsurance_insurer_paise": 35200000,
    "copay_paise": 0,
    "liability_paise": 35200000,
    "payment_paise": 35200000,
    "limit_remaining_after_paise": 14800000
  },
  "remaining_eligible_after_primary_paise": 9800000,
  "secondary": {
    "insurer": "Insurer1",
    "method": "standard_on_remaining_balance",
    "liability_paise": 6860000,
    "payment_paise": 6860000
  },
  "patient_responsibility_paise": 2940000,
  "status": "estimated",
  "invariants_passed": true,
  "steps": ["... ordered list of every computation with inputs/outputs ..."],
  "_note": "ILLUSTRATIVE numbers only"
}
```

---

## 12. Multi-Agent Architecture

### 12.1 Design principles

- **Specialized agents + deterministic tools + shared state.** Agents decide *what to do next* and interpret; tools do verifiable work (OCR, API calls, calculations, PDF generation).
- **Conditional graph, not a fixed chain.** Every edge is guarded by state (confidence, completeness, validation results, conflicts).
- **Deterministic core.** Financial calculation and invariant checks are code, not LLM.
- **Reflection.** A separate Validation & Reflection Agent audits outputs before release.
- **Human-in-the-loop.** The graph can suspend and resume at defined checkpoints.

### 12.2 Agent catalog

| Agent | Responsibilities | Key tools | Reads from state | Writes to state |
|---|---|---|---|---|
| **A. Intake Agent** | Understand request; identify and classify uploaded docs; create execution plan; track missing inputs | `classify_document`, `parse_user_intent` | `inputs`, `user_query` | `plan`, `claims_requested`, `missing_inputs` |
| **B. Document Extraction Agent** | Image preprocessing, OCR, PDF text extraction, structuring, source refs & confidence | `preprocess_image`, `ocr_image`, `extract_pdf_text`, `ocr_pdf_pages`, `structure_fields` | `documents` | `extractions[]` (with provenance, confidence) |
| **C. Medical Understanding Agent** | Extract diagnoses/evidence; propose candidate CPT/ICD-10; validate code–description; flag uncertainty | `lookup_code_reference`, `validate_code_description` | `extractions` | `medical` (diagnoses, evidence, code candidates, flags) |
| **D. Insurance Policy Agent** | Query both mock insurers: eligibility, policy, benefits, coverage, COB rules; detect missing policy info | `insurer_api.*` | `patients`, `plans` | `policies`, `eligibility`, `benefits`, `cob_rules`, `policy_gaps` |
| **E. COB Decision Agent** | Decide primary/secondary using configured rules; resolve conflicts/incompleteness; record rationale | `evaluate_cob_rules` (deterministic rule engine) | `policies`, `cob_rules` | `cob_decisions[]` |
| **F. Claims Calculation Engine** *(deterministic software, not an LLM agent)* | Compute primary/secondary liability & payments, deductible, coinsurance, copay, remaining eligible, OOP | `calculate_claim` (pure functions) | `cob_decisions`, `benefits`, `claims` | `calculations[]` |
| **G. Validation & Reflection Agent** | Check extraction consistency, math, eligibility, code consistency, completeness; trigger retries; request human clarification; block unsupported outputs | `validate_*` checks, `recompute_and_compare` | whole state | `validations[]`, routing decision |
| **H. Pre-Authorization Agent** | Check pre-auth requirements; assemble clinical evidence; generate insurer-specific letters; keep two separate requests; track statuses | `check_preauth_requirements`, `generate_preauth_letter`, `submit_preauth` (mock), `poll_preauth` | `medical`, `policies`, `cob_decisions`, `calculations` | `preauth[]` |
| **I. Output Generation Agent** | Financial report, cost-flow visualization data, PDF letters, patient summary, audio briefing | `build_report`, `render_pdf`, `tts_synthesize` | validated state | `outputs[]` |

### 12.3 Architecture diagram

```mermaid
flowchart LR
    subgraph FE["Frontend: Next.js / React / TypeScript"]
        UI["Upload + Chat + Dashboard"]
        VIZ["Cost flow + Recharts"]
        HITL["Human clarification panel"]
    end

    subgraph BE["Backend: FastAPI"]
        API["Case API"]
        ORCH["Orchestrator: LangGraph or equivalent"]
        subgraph AG["Agents"]
            INT["Intake"]
            EXT["Document Extraction"]
            MED["Medical Understanding"]
            POL["Insurance Policy"]
            COB["COB Decision"]
            VAL["Validation and Reflection"]
            PRE["Pre-Authorization"]
            OUT["Output Generation"]
        end
        subgraph DET["Deterministic core"]
            CALC["Claims Calculation Engine"]
            RULES["COB rule evaluator"]
            CODES["Code reference validator"]
        end
    end

    subgraph EXTSVC["External or simulated services"]
        LLM["LLM API"]
        OCR["OCR: PaddleOCR or Tesseract"]
        PDFX["PyMuPDF"]
        TTS["TTS API"]
        INS1["Mock Insurer1 API"]
        INS2["Mock Insurer2 API"]
    end

    DB[("PostgreSQL: case state, audit log, mock policy data")]
    FS[("Encrypted file storage")]

    UI --> API
    HITL --> API
    VIZ --> API
    API --> ORCH
    ORCH --> AG
    AG --> DET
    EXT --> OCR
    EXT --> PDFX
    AG --> LLM
    POL --> INS1
    POL --> INS2
    PRE --> INS1
    PRE --> INS2
    OUT --> TTS
    ORCH --> DB
    API --> FS
    INS1 --> DB
    INS2 --> DB
```

---

## 13. Agent State and Workflow

### 13.1 Suggested orchestration (from the specification)

1. Receive user query and files
2. Initialize case state
3. Classify documents
4. Extract information
5. Validate extraction
6. Interpret medical information
7. Query mock insurance APIs
8. Determine coverage priority
9. Execute COB calculations
10. Validate calculations
11. Trigger correction or clarification if required
12. Check pre-authorization requirements
13. Generate pre-authorization letters
14. Generate financial breakdown
15. Generate visual and audio outputs
16. Produce final case report

### 13.2 Workflow graph with conditional transitions

```mermaid
stateDiagram-v2
    [*] --> Intake
    Intake --> Extraction: documents classified
    Intake --> AwaitHuman: required input missing
    Extraction --> ValidateExtraction
    ValidateExtraction --> Medical: confidence OK and consistent
    ValidateExtraction --> Extraction: low confidence, retry with new preprocessing
    ValidateExtraction --> AwaitHuman: retries exhausted
    Medical --> PolicyLookup
    Medical --> AwaitHuman: diagnosis missing or conflicting evidence
    PolicyLookup --> PolicyLookup: API timeout, retry with backoff
    PolicyLookup --> CobDecision: policy data retrieved
    PolicyLookup --> AwaitHuman: persistent failure or critical data missing
    CobDecision --> Calculation: primary and secondary determined
    CobDecision --> AwaitHuman: rule conflict without precedence rule
    Calculation --> ValidateCalc
    Calculation --> Blocked: required policy data missing, OOP cannot be determined
    ValidateCalc --> PreAuth: invariants pass
    ValidateCalc --> Calculation: mismatch, re-execute and log discrepancy
    ValidateCalc --> AwaitHuman: repeated mismatch
    PreAuth --> Outputs: letters drafted, missing fields flagged
    PreAuth --> AwaitHuman: info needed for letters
    Outputs --> FinalReport
    Blocked --> Outputs: partial report with explicit unknowns
    AwaitHuman --> Extraction: human corrected data
    AwaitHuman --> CobDecision: human resolved COB question
    AwaitHuman --> PolicyLookup: human supplied policy data
    FinalReport --> [*]
```

(Transitions illustrate the required conditional behavior; node names are indicative.)

### 13.3 Mandatory conditional behaviors

| Trigger | Required behavior |
|---|---|
| Low extraction confidence | Retry OCR/image processing (different preprocessing, alternate OCR engine); if still unresolved → human verification |
| Policy rules conflict | Do **not** guess. Flag, then ask for clarification or apply an explicitly defined precedence rule; record it |
| Calculation fails validation | Re-execute deterministic calculation, record the discrepancy, **do not release** an incorrect result |
| Pre-auth info missing | Generate draft with clearly marked missing fields **or** request more info; **never claim approval** |
| Required policy data missing | Final OOP = "cannot yet be determined" with list of missing fields |
| Tool/API failure | Bounded retries with backoff; fallback; human escalation (see §21) |

### 13.4 Shared state schema (proposed; Pydantic-typed)

```json
{
  "case_id": "uuid",
  "run_id": "uuid",
  "status": "running | awaiting_human | blocked | completed | failed",
  "current_node": "string",
  "plan": [{ "step": "string", "status": "pending|done|skipped|failed", "reason": "string" }],
  "inputs": [{
    "doc_id": "uuid",
    "filename": "priya_pt_invoice.png",
    "mime": "image/png",
    "doc_type": "pt_invoice | mri_report | surgeon_estimate | user_query | unknown",
    "sha256": "string",
    "storage_ref": "string",
    "classification_confidence": 0.0
  }],
  "patients": [{ "patient_id": "string", "name": "string", "provenance": "assignment_fact|extracted|human_confirmed" }],
  "claims": [{
    "claim_id": "string",
    "patient_id": "string",
    "kind": "surgery | physical_therapy",
    "line_items": [{
      "cpt": "string|null", "cpt_provenance": "extracted|inferred|missing",
      "description": "string", "amount_paise": 0,
      "source": { "doc_id": "uuid", "page": 1, "bbox": [0,0,0,0] },
      "confidence": 0.0
    }],
    "stated_total_paise": 0,
    "computed_total_paise": 0,
    "total_consistent": true
  }],
  "extractions": [{
    "field": "string", "value": "any", "provenance": "extracted",
    "source": { "doc_id": "uuid", "page": 1, "bbox": [0,0,0,0] },
    "confidence": 0.0, "engine": "paddleocr|tesseract|pymupdf|llm_vision",
    "attempt": 1, "flags": []
  }],
  "medical": {
    "diagnoses": [{ "text": "string", "icd10": "string|null", "icd10_provenance": "extracted|inferred|missing", "source": {}, "confidence": 0.0 }],
    "evidence": [{ "finding": "string", "source": {}, "confidence": 0.0 }],
    "code_candidates": [{ "cpt": "string", "description": "string", "basis": "string", "status": "candidate|validated|rejected", "confidence": 0.0 }],
    "uncertainties": ["string"]
  },
  "policies": { "insurer1": {}, "insurer2": {} },
  "cob_decisions": [],
  "calculations": [],
  "validations": [{
    "validation_id": "uuid", "check": "extraction|math|eligibility|code_consistency|completeness",
    "result": "pass|fail|warn", "details": "string", "triggered_action": "none|retry|human|block"
  }],
  "preauth": [{
    "insurer": "Insurer1|Insurer2",
    "request_id": "string|null",
    "status": "not_started|draft|submitted|pending|approved|rejected|clarification_required",
    "status_source": "mock_api|none",
    "missing_fields": ["string"],
    "letter_ref": "string|null"
  }],
  "missing_info": [{ "item": "string", "blocking": true, "needed_for": ["string"] }],
  "human_checkpoints": [{
    "checkpoint_id": "uuid", "type": "EXTRACTION_VERIFY|COB_CONFLICT|POLICY_DATA|PREAUTH_FIELDS",
    "question": "string", "evidence": [], "status": "open|resolved", "resolution": {}
  }],
  "outputs": [],
  "retry_counters": { "node_name": 0 },
  "audit": []
}
```

### 13.5 Retry policy defaults (RECOMMENDED; configurable)

| Operation | Max attempts | Backoff | After exhaustion |
|---|---:|---|---|
| OCR with alternate preprocessing | 3 (e.g., default → enhanced → alternate engine) | none/short | Human verification |
| LLM call (transient error) | 3 | exponential + jitter | Fail node, escalate |
| Mock insurer API call | 3 | exponential + jitter, timeout per call | `policy_gaps`, human or blocked |
| Calculation re-execution after invariant failure | 2 | none | Human/blocked; never release |
| TTS | 2 | exponential | Provide text transcript, mark audio unavailable |

### 13.6 Human-in-the-loop checkpoints

| Checkpoint | When |
|---|---|
| `EXTRACTION_VERIFY` | Confidence below threshold after retries; total mismatch; ambiguous handwriting |
| `DIAGNOSIS_MISSING` | No ICD-10/diagnosis available for a claim (e.g., PT invoice) |
| `COB_CONFLICT` | Conflicting/incomplete COB rules with no precedence rule |
| `POLICY_DATA_MISSING` | Required policy values absent |
| `PREAUTH_FIELDS` | Required letter fields (member ID, surgeon, hospital…) unavailable |
| `FINAL_RELEASE` (optional) | Review before releasing outputs |

Graph state MUST be persisted at each checkpoint so the case can resume after the human responds.

### 13.7 Audit trail

Append-only `audit_events`: timestamp, `case_id`, `run_id`, node/agent, event type (`tool_call`, `decision`, `validation`, `retry`, `human_action`, `state_transition`), inputs (references/redacted), outputs, rule/config versions, model name/version & prompt id (not PHI-laden prompt text in plain logs), and rationale.

---

## 14. Tool Calling and Integration Requirements

### 14.1 Tool catalog (proposed)

| Tool | Type | Purpose | Failure modes |
|---|---|---|---|
| `classify_document` | LLM + heuristics | Determine document type | Unknown type → human |
| `preprocess_image` | Deterministic (image processing) | Deskew, denoise, contrast, resize | Corrupt image |
| `ocr_image` | OCR engine | Text + bboxes + confidences | Low confidence |
| `extract_pdf_text` | PyMuPDF | Native text extraction | Empty text → OCR fallback |
| `ocr_pdf_pages` | OCR | Scanned PDF fallback | Same as OCR |
| `structure_fields` | LLM (JSON-schema constrained) | Convert text to typed structured data | Schema violation → retry |
| `lookup_code_reference` | Deterministic | Query configured/authoritative CPT/ICD-10 reference | Code not found |
| `validate_code_description` | Deterministic + LLM assist | Check description matches code | Mismatch → flag |
| `insurer_api.*` | HTTP client | Eligibility, policy, benefits, COB rules (both insurers) | Timeout, 4xx/5xx, missing member |
| `evaluate_cob_rules` | Deterministic | Apply configured ordering rules | Conflict/incomplete |
| `calculate_claim` | Deterministic | Financial computations | Missing data → `cannot_determine` |
| `recompute_and_compare` | Deterministic | Independent re-computation for validation | Mismatch |
| `check_preauth_requirements` | Deterministic | Per insurer/CPT requirement lookup | Missing config |
| `generate_preauth_letter` | Templating + LLM for narrative only | Insurer-specific letter (PDF) | Missing fields → draft |
| `submit_preauth` / `poll_preauth` | HTTP (mock) | Simulate submission/approval | Timeout |
| `build_report` / `build_cost_flow` | Deterministic | Dashboard data | — |
| `tts_synthesize` | TTS API | Audio briefing | API failure → transcript only |

### 14.2 Integration requirements

- Each tool has a typed input/output schema (Pydantic), timeout, retry policy, idempotency key where applicable, and structured error type.
- LLM calls use structured outputs (JSON schema) and low temperature for extraction; prompts versioned.
- All tools emit audit events; none log raw PHI.
- Tools are mockable for tests (e.g., fake OCR returning fixture text, fake insurer client).
- The LLM provider is behind an interface (RECOMMENDED: OpenAI API per spec, but replaceable).

---

## 15. Medical Data Extraction

### 15.1 Rules (MANDATORY)

- **Do not invent** diagnoses, patient details, surgeon details, or findings.
- Distinguish `extracted` vs `inferred` for every medical datum.
- Candidate CPT mappings are **candidates**, not confirmed billable services.
- ICD-10 must come from documents or be flagged `missing`.
- Validate code–description consistency against an authoritative or configured reference (e.g., a locally configured code table; licensing of CPT content (AMA) and ICD-10 data sources is `TBD` — OD-9).
- Retain source references and confidence for every field.
- Flag uncertainty explicitly.

### 15.2 Per-document extraction targets

**PT invoice (`priya_pt_invoice.png`)** — patient name; clinic name/address; invoice number/date; date(s) of service; treatments/services described; per-line amounts (if any); total (₹30,000); any codes present; handwriting (if supported); missing: ICD-10, referring physician, medical-necessity statement. Candidate codes: 97161 (only if an evaluation is evidenced), 97110 (therapeutic exercise) — `status: candidate`.

**MRI report (`aarav_mri_report.pdf`)** — patient identity; study date/modality/body part; findings (complete ACL tear; medial meniscus tear); impression/diagnosis; anatomical details; radiologist/facility (if present); evidence suitable for pre-auth justification.

**Surgeon estimate (`surgeon_estimate.jpg`)** — surgeon/hospital identifiers if present; CPT codes; descriptions; line amounts; stated total; recomputed total; consistency flag.

**User query (`user_query.txt`)** — intents (OOP question, primary/secondary question, pre-auth letters), entities (Aarav, Priya, Insurer1/Plan A, Insurer2/Plan B).

### 15.3 Extraction record example

```json
{
  "field": "line_items[0].amount_paise",
  "value": 35000000,
  "provenance": "extracted",
  "source": { "doc_id": "doc-estimate-1", "page": 1, "bbox": [412, 233, 560, 262] },
  "confidence": 0.93,
  "engine": "paddleocr",
  "attempt": 1,
  "flags": []
}
```

### 15.4 Candidate code mapping example

```json
{
  "claim_id": "CLM-PRIYA-PT",
  "cpt": "97110",
  "description": "Therapeutic exercise",
  "status": "candidate",
  "provenance": "inferred",
  "basis": "Invoice text mentions exercise sessions (TO BE CONFIRMED against the actual extraction)",
  "confidence": 0.55,
  "requires_confirmation": true
}
```

### 15.5 Indian-format amount parsing

Amounts such as `₹4,50,000` use the Indian digit grouping (lakh/crore). The parser MUST handle both `4,50,000` and `450,000` and `450000`, `Rs.`, `INR`, `₹`, and convert to integer paise. Add tests for these formats.

---

## 16. Pre-Authorization Requirements

### 16.1 What to generate

Two **separate** letters:

1. To **Insurer1 / Plan A**
2. To **Insurer2 / Plan B**

Insurer-specific, professional, clinically relevant.

### 16.2 Required letter contents

| Section | Source / rule |
|---|---|
| Patient name | extracted / human_confirmed |
| Policyholder details | mock policy data |
| Member ID | mock API (fictional) or **MISSING** |
| Policy number | mock API (fictional) or **MISSING** |
| Insurer name | known |
| Primary / secondary designation | from COB decision (state its basis, e.g., "per configured mock rule") |
| Diagnosis | extracted from MRI report; ICD-10 only if documented, else "MISSING" |
| Supporting MRI findings | extracted, with study reference |
| Requested procedures + CPT codes | extracted from estimate; validated |
| Estimated costs | extracted amounts (INR), distinguishing estimate vs approved |
| Medical justification | grounded strictly in extracted findings; LLM may phrase, not add facts |
| Treating surgeon information | only if available, else "MISSING" |
| Hospital information | only if available, else "MISSING" |
| Relevant attachments | MRI report, surgeon estimate (list) |
| Date of request | generation date |
| Missing-information indicators | explicit list, visually obvious |

### 16.3 Compliance rules (MANDATORY)

- Do not invent patient, surgeon, or hospital details, or medical findings.
- Clearly label extracted vs inferred content; identify all missing data.
- A generated letter ≠ approved authorization. **Never** state or imply approval from generation alone.
- Authorization **submission and approval simulation are separate from document generation** (separate tools/steps).
- Statuses tracked per insurer: `not_started`, `draft`, `submitted`, `pending`, `approved`, `rejected`, `clarification_required`. `approved` is set **only** when the mock API explicitly returns it.
- If required info is missing: generate a draft with missing fields marked, or request additional info.

### 16.4 Pre-auth request payload (proposed)

```json
{
  "insurer": "Insurer1",
  "member_id": "MOCK-MEM-A-AARAV",
  "policy_id": "MOCK-POL-A-0001",
  "coverage_designation": "secondary",
  "patient": { "name": "Aarav Sen" },
  "diagnosis": [{ "text": "Complete ACL tear; medial meniscus tear", "icd10": null, "icd10_status": "missing" }],
  "procedures": [
    { "cpt": "29888", "description": "Arthroscopically aided ACL reconstruction", "estimated_amount_paise": 35000000 },
    { "cpt": "29881", "description": "Knee arthroscopy with meniscectomy", "estimated_amount_paise": 10000000 }
  ],
  "estimated_total_paise": 45000000,
  "clinical_evidence": [{ "type": "MRI", "doc_id": "doc-mri-1", "findings": ["complete ACL tear", "medial meniscus tear"] }],
  "surgeon": null,
  "hospital": null,
  "missing_fields": ["icd10", "surgeon", "hospital"],
  "requested_on": "2026-12-03"
}
```

### 16.4.1 Scope note

Whether Priya's PT claim needs a pre-authorization letter is not stated; the spec's letters concern Aarav's surgery (MRI evidence, procedures). Confirm with the user/product owner (OD-10). The user's request says "pre-auth letters for both insurers", which this document interprets as the two insurer letters for Aarav's surgery.

---

## 17. Output Requirements

### 17.1 A. Financial dashboard

Shows: patient information; insurance plans; primary and secondary insurers; total medical expenses; eligible expenses; primary insurer payment; secondary insurer payment; patient OOP; claim status; pre-authorization status. Must show per-claim and combined views (₹4,50,000 + ₹30,000 = ₹4,80,000 billed), and clearly mark `cannot be determined` where applicable.

### 17.2 B. Visual cost flow

A Sankey-like or stepped flow: **Total expense → Primary insurer → Secondary insurer → Patient responsibility.** Amounts in INR; each segment labeled **pending / estimated / confirmed**. (Recharts has no native Sankey for all needs beyond its `Sankey` component; library choice is OD-11.) Provide an accessible table alternative.

### 17.3 C. Pre-authorization documents

Two downloadable, professional PDF letters (§16). Missing information visibly flagged.

### 17.4 D. Audio briefing

Patient-friendly spoken explanation (plain language) covering: which policy is primary; which is secondary; expected insurer contributions; expected patient contribution; missing information; pre-authorization status; recommended next actions. Must avoid jargon, must state when numbers are estimates, must not claim approval, and must offer a transcript.

### 17.5 E. Final case report

Consolidated, auditable report: inputs, extractions, decisions with rationale, calculations, validations, open items, pre-auth statuses, outputs.

### 17.5a UI iconography rule (MANDATORY)

No emojis anywhere in the project: not in the UI, code, comments, logs, documents, letters, audio scripts, commit messages, or Markdown files. The UI MUST use proper icons from an icon library (RECOMMENDED: `lucide-react`, or another single consistent set) with accessible labels (`aria-label` / visible text). Status is never conveyed by color or icon alone; always pair with text. Use plain-text labels in documentation (for example VERIFIED, UNVERIFIED, PLANNED, NOT STARTED, BLOCKED).

### 17.6 Status labels for amounts

| Label | Meaning |
|---|---|
| `confirmed` | Returned/approved explicitly by insurer mock API |
| `estimated` | Computed by the engine from configured mock policy data |
| `pending` | Awaiting insurer response or human input |
| `unknown` | Missing data; cannot be determined |

---

## 18. Technical Architecture

### 18.1 Recommended stack (recommendation, **not** mandatory; keep modular, avoid unnecessary dependencies)

| Layer | Recommendation |
|---|---|
| Frontend | Next.js, React, TypeScript, Tailwind CSS, Recharts |
| Backend | Python, FastAPI |
| Agent orchestration | LangGraph (or another stateful agent framework) |
| LLM | OpenAI API (behind an interface) |
| OCR | PaddleOCR or Tesseract |
| PDF | PyMuPDF |
| Image processing | OpenCV / Pillow (suitable tools) |
| Validation | Pydantic; deterministic Python calc modules |
| Database | PostgreSQL |
| Mock insurers | FastAPI endpoints |
| PDF generation | TBD (e.g., ReportLab/WeasyPrint) — OD-7 |
| Audio | Text-to-speech API (provider TBD) |
| Testing | pytest, Vitest/Jest, Playwright (E2E) — TBD |

### 18.2a Intended initial structure (from the project-setup stage)

The project owner has established this as the **intended** initial organization of `duco-agent-ai-assessment`. It is a plan, **not proof** that every file or directory exists. Inspect the real repository before stating what exists.

```text
duco-agent-ai-assessment/
│
├── context.md
├── implementation-status.md
├── README.md
├── .gitignore
├── .env.example
│
├── mock_data/
│   ├── inputs/              # the four sample input files (synthetic)
│   ├── policies/            # fictional Insurer1 / Insurer2 policy configs
│   └── expected_outputs/    # test oracles
│
├── backend/
│   ├── agents/
│   ├── api/
│   ├── services/
│   ├── models/
│   ├── tests/
│   ├── main.py
│   └── requirements.txt
│
└── frontend/
    └── Next.js application
```

Where §18.2b below differs (e.g., `domain/` vs `services/`), the established structure above wins; place the pure business-logic modules (money, COB, calculation) in a clearly separated package under `backend/` (e.g., `backend/services/` or a dedicated `backend/domain/`) and record the final choice here (OD-17). Do not claim Next.js, FastAPI, virtual environments, dependencies, endpoints, or features are initialized unless verified to exist.

### 18.2b Proposed detailed backend layout (long-term suggestion, not yet created)

```
/
├── context.md
├── README.md                     (TBD)
├── backend/
│   ├── app/
│   │   ├── api/                  # FastAPI routers (cases, documents, outputs)
│   │   ├── agents/               # intake, extraction, medical, policy, cob, validation, preauth, output
│   │   ├── graph/                # orchestration, state schema, routing
│   │   ├── tools/                # OCR, PDF, code lookup, insurer client, TTS, PDF render
│   │   ├── domain/               # pure business logic (NO LLM)
│   │   │   ├── money.py          # integer paise utilities
│   │   │   ├── cob.py            # rule evaluator
│   │   │   └── calculation.py    # claims engine
│   │   ├── models/               # Pydantic + ORM models
│   │   ├── db/                   # migrations, session
│   │   └── core/                 # config, logging (PHI-safe), security
│   ├── mock_insurers/            # insurer1, insurer2, fixtures
│   └── tests/
├── frontend/                     # Next.js app
├── fixtures/                     # sample inputs (synthetic), mock policy JSON
└── docs/                         # (optional) diagrams
```

### 18.3 Layer separation rules

- `domain/` imports nothing from agents, LLM, or web layers.
- Agents call domain functions through tools; they never reimplement calculations.
- Frontend only consumes the backend API (typed client).
- Presentation (letters, charts, audio text) consumes validated state and never recomputes money.

### 18.4 Sequence: happy path

```mermaid
sequenceDiagram
    participant U as User
    participant FE as Frontend
    participant API as FastAPI
    participant G as Orchestrator
    participant EX as Extraction
    participant MD as Medical
    participant PO as Policy Agent
    participant CB as COB Agent
    participant CE as Calc Engine
    participant VA as Validation
    participant PA as PreAuth
    participant OG as Output
    U->>FE: Upload 4 inputs
    FE->>API: Create case and upload
    API->>G: Start run
    G->>EX: Extract documents
    EX-->>G: Structured fields with confidence
    G->>VA: Validate extraction
    VA-->>G: Pass
    G->>MD: Interpret medical info
    MD-->>G: Diagnoses, evidence, candidate codes
    G->>PO: Query both insurers
    PO-->>G: Policies, benefits, COB rules
    G->>CB: Decide primary and secondary
    CB-->>G: Decisions with rationale
    G->>CE: Calculate
    CE-->>G: Breakdown
    G->>VA: Validate calculations
    VA-->>G: Pass
    G->>PA: Check requirements and draft letters
    PA-->>G: Two drafts, missing fields flagged
    G->>OG: Generate dashboard data, PDFs, audio
    OG-->>G: Outputs
    G-->>API: Completed
    API-->>FE: Results
    FE-->>U: Dashboard, letters, audio
```

---

## 19. Database and Data Models

> Proposed schema (PostgreSQL). Nothing exists yet. Money columns are `BIGINT` paise. Provenance columns use an enum of the six classes in §5.2.

### 19.1 Entity-relationship diagram

```mermaid
erDiagram
    CASES ||--o{ DOCUMENTS : has
    CASES ||--o{ PATIENTS : involves
    CASES ||--o{ CLAIMS : contains
    CASES ||--o{ AUDIT_EVENTS : logs
    CASES ||--o{ HUMAN_CHECKPOINTS : raises
    DOCUMENTS ||--o{ EXTRACTIONS : yields
    CLAIMS ||--o{ CLAIM_LINE_ITEMS : includes
    CLAIMS ||--o{ COB_DECISIONS : decided_by
    CLAIMS ||--o{ CALCULATIONS : computed_in
    CLAIMS ||--o{ PREAUTH_REQUESTS : requires
    CLAIMS ||--o{ VALIDATIONS : checked_by
    CASES ||--o{ OUTPUTS : produces
    INSURERS ||--o{ POLICIES : issues
    POLICIES ||--o{ POLICY_MEMBERS : covers
    POLICIES ||--o{ BENEFIT_RULES : defines
    POLICIES ||--o{ COB_RULE_SETS : defines
    PATIENTS ||--o{ POLICY_MEMBERS : enrolled_as
```

### 19.2 Table overview

| Table | Key columns (indicative) |
|---|---|
| `cases` | id, status, current_node, created_at, owner_ref, state_snapshot (JSONB) |
| `documents` | id, case_id, filename, mime, sha256, storage_ref, doc_type, classification_confidence |
| `extractions` | id, document_id, field, value (JSONB), provenance, page, bbox, confidence, engine, attempt, flags |
| `patients` | id, case_id, name, provenance |
| `claims` | id, case_id, patient_id, kind, billed_paise, stated_total_paise, computed_total_paise |
| `claim_line_items` | id, claim_id, cpt, cpt_provenance, description, amount_paise, source_ref, confidence |
| `diagnoses` | id, claim_id/patient_id, text, icd10, icd10_provenance, source_ref, confidence |
| `insurers` | id, name (Insurer1/Insurer2) |
| `policies` | id, insurer_id, policy_number (mock), status, period_start, period_end, annual_limit_paise, remaining_limit_paise, deductible_paise, remaining_deductible_paise, coinsurance_bp, copay_paise, config_version |
| `policy_members` | id, policy_id, member_id (mock), patient_id, role (policyholder/dependent) |
| `benefit_rules` | id, policy_id, cpt_or_category, covered, sublimit_paise, preauth_required, exclusion_flag, notes |
| `cob_rule_sets` | id, policy_id, version, rules (JSONB) |
| `cob_decisions` | id, claim_id, primary_policy_id, secondary_policy_id, rule_id, rationale, status, requires_human |
| `calculations` | id, claim_id, config_versions, rounding_mode, breakdown (JSONB), status, invariants_passed |
| `validations` | id, claim_id/case_id, check, result, details, triggered_action |
| `preauth_requests` | id, claim_id, insurer_id, request_id (mock), status, status_source, missing_fields (JSONB), letter_ref |
| `mock_claims` | id, claim_id, insurer_id, mock_claim_id, status |
| `human_checkpoints` | id, case_id, type, question, evidence (JSONB), status, resolution (JSONB), resolved_at |
| `outputs` | id, case_id, kind (dashboard/letter/audio/report), storage_ref, generated_at |
| `audit_events` | id, case_id, run_id, ts, actor, event_type, payload (JSONB, redacted), versions |

Retention and encryption of PHI-bearing fields: see §23 (OD-13).

---

## 20. API Contracts

> **Status: PROPOSED.** Update this section with the real contracts when endpoints are implemented. All money in paise unless a `_inr` field says otherwise.

### 20.1 Mock insurer APIs (from §10.2)

Insurer addressing is TBD (OD-6); examples below assume path prefix `/insurer1` and `/insurer2` (illustrative).

**GET `/insurance/benefits/{member_id}`** → 200

```json
{
  "member_id": "MOCK-MEM-B-AARAV",
  "policy_id": "MOCK-POL-B-0001",
  "currency": "INR",
  "money_unit": "paise",
  "deductible_paise": 1000000,
  "remaining_deductible_paise": 1000000,
  "coinsurance": { "insurer_pct_bp": 8000, "member_pct_bp": 2000 },
  "copay_paise": 0,
  "annual_limit_paise": 50000000,
  "remaining_limit_paise": 50000000,
  "sublimits": [],
  "calculation_order": ["exclusions", "sublimits", "deductible", "coinsurance", "copay", "limits"],
  "config_version": "mock-2026-01",
  "_disclaimer": "FICTIONAL"
}
```

**GET `/insurance/eligibility/{member_id}?service_date=YYYY-MM-DD&cpt=29888`** → 200

```json
{ "member_id": "MOCK-MEM-B-AARAV", "active": true, "role": "policyholder",
  "service_covered": true, "preauth_required": true, "exclusion_reason": null, "waiting_period_satisfied": null }
```

**GET `/insurance/cob-rules/{member_id}`** → 200: see §9.4.

**POST `/insurance/preauthorization`** → 202

Request: §16.4 payload. Response:

```json
{ "request_id": "PA-MOCK-0001", "status": "pending", "received_at": "2026-12-03T06:30:00Z" }
```

**GET `/insurance/preauthorization/{request_id}`** → 200

```json
{ "request_id": "PA-MOCK-0001", "status": "approved | rejected | pending | clarification_required",
  "approved_amount_paise": null, "reason": null, "clarification_requested": [] }
```

**POST `/insurance/claims`** → 202; **GET `/insurance/claims/{claim_id}`** → 200 (shape TBD; MUST include `status`, `approved_amount_paise`, `payment_paise`, `eob_ref`).

**Error model (proposed):**

```json
{ "error": { "code": "MEMBER_NOT_FOUND | POLICY_LAPSED | TIMEOUT_SIMULATED | VALIDATION_ERROR", "message": "string", "retryable": false } }
```

### 20.2 Application (backend) API — proposed

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/cases` | Create a case (user query text + optional files) |
| POST | `/api/cases/{case_id}/documents` | Upload a document (multipart); validates type/size |
| POST | `/api/cases/{case_id}/run` | Start/resume the agent run |
| GET | `/api/cases/{case_id}` | Case summary + current status |
| GET | `/api/cases/{case_id}/state` | Redacted state snapshot |
| GET | `/api/cases/{case_id}/events` | SSE/stream of progress events |
| GET | `/api/cases/{case_id}/checkpoints` | Open human checkpoints |
| POST | `/api/cases/{case_id}/checkpoints/{id}/resolve` | Submit human clarification (stored as `human_confirmed`) |
| GET | `/api/cases/{case_id}/dashboard` | Dashboard data |
| GET | `/api/cases/{case_id}/cost-flow` | Cost-flow data with status labels |
| GET | `/api/cases/{case_id}/letters/{insurer}` | Download PDF letter |
| POST | `/api/cases/{case_id}/preauth/{insurer}/submit` | Submit pre-auth to mock insurer (separate from generation) |
| GET | `/api/cases/{case_id}/audio` | Audio briefing (+ transcript) |
| GET | `/api/cases/{case_id}/report` | Final case report |
| GET | `/api/health` | Health check |

Example `GET /api/cases/{id}/dashboard` (illustrative values):

```json
{
  "patients": ["Aarav Sen", "Priya Sen"],
  "plans": [{ "plan": "A", "insurer": "Insurer1" }, { "plan": "B", "insurer": "Insurer2" }],
  "claims": [
    {
      "claim_id": "CLM-AARAV-ACL",
      "primary": "Insurer2", "secondary": "Insurer1",
      "billed_paise": 45000000,
      "eligible_paise": 45000000,
      "primary_payment": { "paise": 35200000, "label": "estimated" },
      "secondary_payment": { "paise": 6860000, "label": "estimated" },
      "patient_responsibility": { "paise": 2940000, "label": "estimated" },
      "claim_status": "not_submitted",
      "preauth": { "insurer1": "draft", "insurer2": "draft" }
    },
    {
      "claim_id": "CLM-PRIYA-PT",
      "billed_paise": 3000000,
      "patient_responsibility": { "paise": null, "label": "unknown", "reason": "PT coverage and diagnosis missing" }
    }
  ],
  "_note": "Numbers illustrate structure only; real values derive from configured mock data."
}
```

---

## 21. Error Handling and Recovery

| Failure | Detection | Recovery | Escalation |
|---|---|---|---|
| Invalid file format / corrupt file | Magic-byte/type check at upload | Reject with actionable message | User re-uploads |
| Blurry/low-res image | OCR confidence below threshold | Retry with enhanced preprocessing → alternate OCR/vision model | `EXTRACTION_VERIFY` |
| Handwriting not recognized | Low confidence on region | Alternate engine/vision LLM; mark uncertain | Human verification |
| Missing fields | Schema completeness check | Targeted re-extraction; mark `missing` | Human or proceed with flags |
| Line items ≠ stated total | Math validator | Re-extract amounts; surface discrepancy | Human decides which figure is authoritative |
| Scanned PDF without text layer | Empty/near-empty text | OCR fallback | Human if still poor |
| LLM timeout/rate limit/invalid JSON | Exception / schema validation | Retry with backoff; repair prompt | Fail node → human |
| Insurer API timeout/5xx | Client timeout/status | Retry with backoff; circuit breaker | `policy_gaps` → human/blocked |
| Member/policy not found | 404 from mock | No retry; flag | Human supplies data |
| Conflicting COB rules | COB evaluator | Apply documented precedence rule if one exists | `COB_CONFLICT` |
| Calculation invariant failure | Validator | Re-execute; log discrepancy | Human/blocked; **never release** |
| Missing policy data | Calc input check | Return `cannot_determine` | Human supplies data |
| Pre-auth missing fields | Letter field check | Draft with markers | `PREAUTH_FIELDS` |
| Pre-auth rejected/clarification required | Mock status | Update status; propose corrective actions | Human |
| TTS failure | Exception | Retry; transcript fallback | Mark audio unavailable |
| Worker crash | Heartbeat/timeouts | Resume from persisted state/checkpoint | Alert |

Principles: fail closed on financial outputs; fail open (with clear labels) on presentation outputs; never swallow errors silently; record every failure in the audit trail.

---

## 22. Validation and Reflection

The Validation & Reflection Agent (plus deterministic validators) runs at defined gates and may trigger retries, human clarification, or blocking.

| Check | Gate | Examples | Outcome |
|---|---|---|---|
| Extraction consistency | After extraction | Patient name matches across docs; amounts parse; dates plausible; line sum = stated total | pass / retry / human |
| Code–description consistency | After medical step | CPT 29888 description matches reference; candidate PT codes consistent with invoice text | flag / reject candidate |
| Missing information | Multiple gates | ICD-10 absent; member ID absent; surgeon absent | mark `missing`, block or draft |
| Policy eligibility | After policy lookup | Policy active on service date; member covered; waiting periods; exclusions | pass / block / human |
| COB consistency | After COB decision | One primary, one secondary; decision consistent with configured rules; conflicts recorded | pass / human |
| Mathematical correctness | After calculation | Independent re-computation equals original; invariants hold (sum of payments ≤ eligible ≤ billed; no negative amounts; limits respected; secondary ≠ whole remainder unless rules say so) | pass / re-run / block |
| Output grounding | Before output | Every number in letters/report/audio traces to validated state; no "approved" claims without mock status | pass / regenerate / block |

**Reflection loop:** after each major step, the agent reviews the produced result against the plan and constraints, records findings in `validations`, and chooses the next edge (continue / retry-with-change / ask human / stop). A retry MUST change something (different preprocessing, different prompt, etc.), not just repeat identically. Maximum retries are bounded (§13.5).

**Output firewall:** the final-report and audio nodes may only read from state fields marked `validated`; unsupported claims are removed or replaced by explicit "unknown / needs confirmation" statements.

---

## 23. Security and Privacy

The data are personal and medical (health information). Treat as sensitive.

| Concern | Requirement |
|---|---|
| Data classification | All uploaded documents and extracted fields are sensitive PHI/PII |
| Logging | MUST NOT log raw document text, names, diagnoses, member IDs, or amounts at INFO or above; log IDs/hashes; redact by default |
| Storage | Encrypt documents and DB fields at rest (TBD mechanism); restrict file permissions; no PHI in repo or fixtures — use **synthetic** fixtures only |
| Transit | TLS for all external calls and frontend↔backend |
| Third-party processing | LLM/OCR/TTS providers receive PHI; minimize and redact where possible; document provider data-handling terms; consider providers with no-training/zero-retention options (OD-13) |
| Access control | Case-scoped authorization; authentication approach TBD (OD-14) |
| Upload safety | Verify MIME by content; size/page limits; strip metadata; scan/sandbox if feasible; never execute uploaded content; safe filenames |
| Prompt injection | Treat document text as untrusted data; instructions found in documents MUST NOT alter agent behavior or tool use |
| Secrets | API keys via environment/secret manager; never committed |
| Retention | Define retention and deletion (OD-13); provide delete-case capability |
| Audit | Immutable audit log, with PHI redaction |
| Compliance | The system is a prototype/demo using fictional insurers; do not claim regulatory compliance (e.g., Indian data-protection law, healthcare regulations); legal review `TBD` |
| Disclaimer | Outputs are informational estimates, not insurance, medical, or legal advice |

---

## 24. Testing Strategy

General: pytest for backend/domain/agents; frontend unit + E2E; fixtures with synthetic data; LLM/OCR/TTS mocked in unit tests with a smaller set of live/recorded integration tests; deterministic seeds; golden files for letters/reports.

### 24.1 Document extraction

| Scenario | Expectation |
|---|---|
| Clear image | High-confidence extraction of all fields |
| Blurry image | Low confidence → retry with new preprocessing → human if unresolved |
| Handwritten text | Marked uncertain where recognition is weak |
| Missing fields | Fields marked `missing`, not fabricated |
| Incorrect totals | Discrepancy detected and flagged |
| Scanned PDF | OCR fallback used |
| Invalid file format | Rejected with clear error |
| Indian number formats (`4,50,000`) | Correct paise parsing |

### 24.2 Medical understanding

| Scenario | Expectation |
|---|---|
| Correct diagnosis extraction (complete ACL tear, medial meniscus tear) | Extracted with source refs |
| Missing diagnosis (PT invoice) | `missing`, human checkpoint/flag, no invention |
| Incorrect CPT description | Mismatch flagged |
| Uncertain code mapping (97161 / 97110) | Remains `candidate` with confidence/flags |
| Conflicting clinical evidence | Flagged for human review |

### 24.3 Insurance logic

Single-policy coverage · dual coverage · dependent coverage · primary insurer rejection · secondary insurer rejection · exhausted deductible · partial deductible · coverage limit reached · excluded procedures · missing policy data · conflicting COB rules · policy lapsed on service date.

### 24.4 Financial calculations

| Test | Notes |
|---|---|
| Deductible application | Full, partial, zero remaining |
| Deductible rollover | Remaining deductible updated after claim 1 and used for claim 2 on the same policy; cross-plan deductibles stay independent; claim processing order |
| Coinsurance | Rounding at basis-point boundaries |
| Co-payment | Both configured orderings |
| Secondary reimbursement | Each supported COB method |
| Maximum benefit / limit caps | Limit exactly reached; exceeded |
| Rounding | Paise-level edge cases (e.g., odd amounts × 7000 bp) |
| Duplicate reimbursement prevention | Payments never exceed eligible/billed |
| Property-based tests | e.g., Hypothesis: invariants hold for random valid inputs |
| Missing data | `cannot_determine`, no number invented |
| Regression for the Sen scenario | With a *versioned fictional* config fixture |

### 24.5 Agentic workflows

Tool failure · API timeout · invalid extraction · retry behavior (bounded, state-changing retries) · conditional routing (each branch in §13.2 covered) · human clarification (suspend/resume) · failed validation (no release) · resume after crash · prompt-injection resistance (malicious text in a document).

### 24.6 Outputs

| Output | Checks |
|---|---|
| Pre-auth letters | Required fields present; missing data marked; no invented details; insurer-specific; not stating approval; correct CPT/amounts |
| Financial reports | Match calculation state to the paisa; INR formatting (Indian grouping) |
| Cost-flow visualization | Segment values sum correctly; labels pending/estimated/confirmed; accessible fallback |
| Audio briefing | Mentions all required items; plain language; numbers match report; transcript present |
| Dashboard | Renders all required fields; handles `unknown` values |

### 24.7 Non-functional tests

Log-redaction test (no PHI in logs), security tests for uploads, load/timeouts (targets TBD), accessibility checks.

---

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
| OD-16 | TTS provider and voice/language (English only? Hindi?) | |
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