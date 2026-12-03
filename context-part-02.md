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
