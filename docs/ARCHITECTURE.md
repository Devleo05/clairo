# Architecture

DuCO-Agent is a case-oriented application for the Prudential Health synthetic assessment. Priya holds Plan A with Insurer1 and covers Aarav as a dependent. Aarav holds Plan B with Insurer2 and covers Priya as a dependent. The request combines surgery and PT, payer order, estimated patient costs and preauthorization drafts.

## Components

```mermaid
flowchart LR
    UI["Next.js dashboard<br/>Upload, review, costs, downloads and audio"] --> API["FastAPI case routes<br/>In-process state by case ID"]
    API --> Agent["Python orchestrator<br/>Bounded, typed state transitions"]
    Agent --> Intake["File checks, transcript intents and evidence"]
    Intake --> OCR["PyMuPDF and Tesseract<br/>Native PDF, rendered pages, scanned images"]
    Agent --> Tools["Insurer tool adapters<br/>Mock FastAPI endpoints"]
    Tools --> Policies["Fictional Plan A / Plan B JSON"]
    Agent --> COB["Integer-paise COB engine"]
    Ledger["Separate claim posting and policy-period ledger"] --> COB
    API --> Artifacts["Case report, two clinical drafts and speech transcript"]
    Artifacts --> Speech["Windows Speech / macOS say+afconvert<br/>WAV and transcript"]
```

## Agent control flow

```mermaid
stateDiagram-v2
    [*] --> Intake
    Intake --> Extract: Validate uploads and detect request intents
    Extract --> Extract: Bounded OCR preprocessing retry
    Extract --> Review: Missing file, evidence, amount or CPT checkpoint
    Review --> Review: Reject invalid or stale response
    Review --> Extract: Upload missing or replacement evidence
    Review --> Lookup: Corrected or acknowledged checkpoints
    Extract --> Lookup: Required inputs and validations satisfied
    Lookup --> Lookup: Retry transient timeout or 5xx once
    Lookup --> Blocked: Exhausted retries or conflicting payer rules
    Blocked --> Lookup: Retry insurer lookup
    Lookup --> Calculate: Typed member, eligibility, coverage, benefits and COB results
    Calculate --> Blocked: Invalid or unreconciled result
    Calculate --> Available: Reconciled supported claim and explicit unknowns
    Available --> Extract: Evidence change invalidates downstream artifacts
    Available --> Available: Drafts, report, mock authorization status and briefing
```

These nodes describe the workflow, with review and error detail visible through the API and the audit trail. CPT requirements are checked independently for both policies. The transcript controls supported intent branches and the tool outcomes determine subsequent actions. There is no open-ended model planner. Read retries and OCR retries have explicit limits. Outputs are scoped to the validated case state.

## Module map

| Path | Responsibility |
|---|---|
| `frontend/src/app/` | Case intake, checkpoints, cost flow and table, downloads, theme, and media controls |
| `backend/agents/orchestrator.py`, `backend/services/llm_reasoner.py` | Scenario orchestration, conditional tool use, review gates, and opt-in LLM reasoning/reflection (`DUCO_LLM_PROVIDER=off` by default) |
| `backend/api/cases.py` | Multipart intake, revision, opt-in assumption scenarios, and artifact boundaries |
| `backend/api/mock_insurers.py`, `backend/services/insurers.py` | Fictional endpoints and typed insurer calls with audit outcomes |
| `backend/services/intake.py`, `extraction.py`, `document_structuring.py` | Transcript, document extraction, cross-OS OCR reconciliation, provenance, and ICD-10/CPT candidates |
| `backend/services/calculation.py`, `cob.py`, `money.py` | Financial validation, coverage math and integer currency (isolated from LLM) |
| `backend/services/claim_ledger.py` | Repricing, atomic in-memory posting, and opt-in illustrative PT rollover scenarios |
| `backend/services/outputs.py`, `case_report.py` | Compliant clinical drafts (ICD-10, medical necessity, secondary EOB, sign-off), consolidated PDF and patient narration |
| `backend/api/audio_voices.py`, `backend/services/local_speech.py`, `macos_speech.py`, `azure_speech.py` | Voice discovery, short preview, Windows & macOS offline speech, and optional Azure adapter |
| `mock_data/`, `backend/tests/`, `frontend/tests/` | Synthetic fixtures and oracles, negative cases and browser rehearsals |

[Financial rules and traceability](IMPLEMENTATION.md) · [Manual workflow](../TESTSTEPS.md)
