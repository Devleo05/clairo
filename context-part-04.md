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

