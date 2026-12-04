# duco-agent-ai-assessment

DuCO-Agent (Dual-Coverage Coordination-of-Benefits Agent) is an agentic, multi-modal AI system that helps people with dual health insurance coverage determine primary vs. secondary payer order, compute deterministic out-of-pocket costs, and generate insurer-specific pre-authorization letters.

## Repository Structure

- `context.md` - Index to the five-part project requirements and rules (`context-part-01.md` through `context-part-05.md`).
- `rules.md` - Revised work, branch/PR cadence, and test-gate rules.
- `sequence.md` - Nine ordered implementation prompts with verification steps after each prompt.
- `implementation-status.md` - Verified implementation status.
- `backend/` - Python / FastAPI backend, agent orchestration, and deterministic calculation modules.
- `frontend/` - Next.js / React / TypeScript frontend.
- `mock_data/` - Synthetic inputs, fictional insurer policy configs, and expected outputs.

## Synthetic Input Documents

Generate the assignment's multimodal demo fixtures from the repository root:

```bash
./backend/venv/bin/python mock_data/generate_inputs.py
```

The generator creates `mock_data/inputs/priya_pt_invoice.png`, `aarav_mri_report.pdf`, and `surgeon_estimate.jpg`. These are labeled synthetic demo documents, not real medical records. The invoice has no stated ICD-10 or CPT code; sample service dates printed on it are explicitly labeled synthetic. `mock_data/inputs/user_query.txt` is the supplied text input and is kept as-is. The generator uses Pillow and PyMuPDF from `backend/requirements.txt`.

The dashboard accepts optional PNG, JPEG, PDF, and text uploads before running a case. Uploaded bytes are validated and processed in memory; the case retains extracted fields and source metadata, not the file bytes. Searchable PDFs work without OCR. Image and scanned-PDF OCR require both the Python `pytesseract` connector and the separate Tesseract OCR program installed on the computer and available on `PATH`; this environment has the connector but not the program, so image OCR is explicitly marked unavailable and routed to human review. CPT candidates require explicit human confirmation before deterministic calculations use them.

Uploads are limited to 10 MB per file. There is no aggregate multipart-size limit, authentication, or persistent encrypted case store. Cases and extracted values are held in process memory and lost on restart; use synthetic inputs only. This is an assessment demo, not a service for real patient data.

Completed cases provide separate downloadable draft PDFs for Insurer1 and Insurer2. Each shows the configured primary/secondary designation, source findings and procedure amounts, missing information, and an explicit draft/not-submitted/not-approved status. These files are synthetic assessment outputs, not claim submissions or coverage decisions.

The patient briefing uses validated calculation results and mock authorization status. Set `DUCO_TTS=windows` on the local Windows API host to enable WAV synthesis with an installed English voice. The transcript remains available if synthesis is disabled or fails. See [DEMO.md](DEMO.md) for playback and verification.

## Demo walkthrough

See [DEMO.md](DEMO.md) for the normal Sen scenario, expected mock calculation values, downloadable PDF checks, transcript-only briefing, and synthetic document intake/HITL path.

## Running Locally

1. **Backend** (from the repository root):
   ```bash
   ./backend/venv/bin/uvicorn backend.main:app --reload --port 8000
   ```
2. **Frontend**:
   ```bash
   cd frontend && npm run dev
   ```
   Open `http://localhost:3000`.

The backend health endpoint is `http://localhost:8000/health`; interactive API documentation is at `http://localhost:8000/docs`.

## Verification

```bash
./backend/venv/bin/python backend/run_checks.py
cd frontend && npx tsc --noEmit
```

The optional real-image OCR integration check is skipped when the separate Tesseract OCR program is not installed or on `PATH`; the Python `pytesseract` connector alone is not the OCR engine. Check `implementation-status.md` for the latest observed results and `remaining-gaps.md` for known limitations.
