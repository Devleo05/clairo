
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

