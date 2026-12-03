# Remaining Gaps Against Problem Statement

This document records what is currently implemented and verified versus what remains to be built for full coverage of the DuCO-Agent problem statement and assessment rubric.

## Verified and Complete

- **Agentic Autonomy & Control Flow (40%)**: Conditional `run_case_workflow` (`backend/agents/orchestrator.py`), bounded extraction retries, `EXTRACTION_VERIFY` Human-in-the-Loop checkpointing and resume, configurable COB rule evaluation (`backend/services/cob.py`), and audit trail.
- **Mathematical & Compliance Accuracy (20%)**: Deterministic integer-paise and basis-point calculation engine (`backend/services/money.py`, `backend/services/calculation.py`), `ROUND_HALF_UP`, invariant checks, and `cannot_determine` handling for Priya's PT claim.
- **Mock Insurance APIs**: `Insurer1` and `Insurer2` FastAPI endpoints (`backend/api/mock_insurers.py`) with `X-Mock-Scenario` failure toggles.
- **Dashboard & Output Foundations (20%)**: Next.js dashboard (`frontend/src/app/page.tsx`), INR cost breakdown, pre-auth letter draft viewer (`DRAFT` / `MISSING` flags), and plain-language audio briefing transcript (`backend/services/outputs.py`).
- **Tests**: 12 backend unit and E2E integration tests passing; frontend TypeScript check (`tsc --noEmit`) passing.

## Remaining Gaps

1. **Synthetic Multi-Modal Input Files (`mock_data/inputs/`)**:
   - `user_query.txt` is present.
   - `priya_pt_invoice.png`, `aarav_mri_report.pdf`, and `surgeon_estimate.jpg` are not yet generated.
2. **Live OCR & PDF Extraction (`backend/services/extraction.py`, `backend/api/cases.py`)**:
   - Magic-byte validation, document classification, and CPT reference validation are implemented.
   - Live OCR (PaddleOCR/Tesseract), PyMuPDF PDF text extraction, and `POST /api/cases/{case_id}/documents` multipart upload are not yet wired.
3. **PDF & Audio File Generation (`backend/services/outputs.py`)**:
   - Pre-auth letters are currently returned as structured text drafts rather than downloadable `.pdf` files.
   - Audio briefing is currently returned as a text transcript rather than a synthesized `.mp3`/`.wav` file via TTS.
4. **Visual Cost-Flow Diagram (`frontend/src/app/page.tsx`)**:
   - The dashboard displays the numeric INR breakdown cards; a Sankey/stepped visual cost-flow chart (e.g., Recharts) can be added for extra polish.
