# DuCO-Agent — Project Context & Handover Document (Part 1 of 5)

> **Official project / repository name: `duco-agent-ai-assessment`.** Use this exact name in local paths, GitHub references, terminal commands, documentation, and configuration. Do **not** rename the project or create another repository unless explicitly instructed. The product is called "DuCO-Agent"; the repository is `duco-agent-ai-assessment`.
> **Repository visibility:** PRIVATE (GitHub Free plan). See §25.5 for the consequences for branch protection.
> **Two-document rule:** `context-part-01.md` through `context-part-05.md` define what the project *is supposed to do* (requirements, constraints, architecture, rules). `context.md` is the index. `implementation-status.md` defines what has *actually been built and verified*. Never confuse planned with completed work (§27.4).

> **Status of this part:** Contains §§1–9 of the complete project requirements. Read all five context parts for the full source of truth.
> **Repository state when this document was written:** Empty. No source code, no `package.json` / `pyproject.toml`, no database models, no API endpoints, no existing documentation, and the working directory was **not** a Git repository (no `.git`). Everything below describing architecture, APIs, schemas, and features is a **specification / recommendation, not a description of existing code**. Nothing is implemented yet.
> **Convention used in the context parts:** `MUST` / `MUST NOT` = mandatory requirement from the project specification. `SHOULD` / `RECOMMENDED` = recommendation that may be replaced with justification. `TBD` = unknown / undecided. `OD-n` = open decision (see §27).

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
10. [Mock Insurance API Requirements](context-part-02.md#10-mock-insurance-api-requirements)
11. [Claims Calculation Requirements](context-part-02.md#11-claims-calculation-requirements)
12. [Multi-Agent Architecture](context-part-02.md#12-multi-agent-architecture)
13. [Agent State and Workflow](context-part-03.md#13-agent-state-and-workflow)
14. [Tool Calling and Integration Requirements](context-part-03.md#14-tool-calling-and-integration-requirements)
15. [Medical Data Extraction](context-part-03.md#15-medical-data-extraction)
16. [Pre-Authorization Requirements](context-part-03.md#16-pre-authorization-requirements)
17. [Output Requirements](context-part-03.md#17-output-requirements)
18. [Technical Architecture](context-part-04.md#18-technical-architecture)
19. [Database and Data Models](context-part-04.md#19-database-and-data-models)
20. [API Contracts](context-part-04.md#20-api-contracts)
21. [Error Handling and Recovery](context-part-04.md#21-error-handling-and-recovery)
22. [Validation and Reflection](context-part-04.md#22-validation-and-reflection)
23. [Security and Privacy](context-part-04.md#23-security-and-privacy)
24. [Testing Strategy](context-part-04.md#24-testing-strategy)
25. [Git and Branching Constraints](context-part-05.md#25-git-and-branching-constraints)
26. [Assessment Rubric](context-part-05.md#26-assessment-rubric)
27. [Assumptions and Missing Information](context-part-05.md#27-assumptions-and-missing-information)
28. [Development Roadmap](context-part-05.md#28-development-roadmap)
29. [Acceptance Criteria](context-part-05.md#29-acceptance-criteria)
30. [Important Instructions for Future AI Coding Agents](context-part-05.md#30-important-instructions-for-future-ai-coding-agents)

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

