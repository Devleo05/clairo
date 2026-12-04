# DuCO-Agent demo walkthrough

All documents in this walkthrough are synthetic assessment fixtures. Do not upload real medical or insurance records.

## Start the demo

From the repository root, generate the input files if they are missing:

```bash
./backend/venv/bin/python mock_data/generate_inputs.py
```

Start the API and dashboard in separate terminals:

```bash
./backend/venv/bin/uvicorn backend.main:app --reload --port 8000
```

```bash
cd frontend && npm run dev
```

Open `http://localhost:3000`.

## Normal scenario

1. Leave the optional document picker empty and select **Run Sen Scenario**. This runs the deterministic configured mock case.
2. Confirm the workflow completes, the cost flows display the backend amounts, and Priya's amount remains **Cannot be determined**.
3. Download each insurer's draft PDF and confirm the files are separately labeled draft/not submitted/not approved.
4. Select **Generate Patient Briefing**. With current configuration, the transcript is available and audio is explicitly unavailable because no TTS provider is approved/configured (OD-16 remains open).
5. Review the audit trail for the workflow events.

For the current synthetic oracle, Aarav's billed, primary, secondary, and patient-responsibility amounts are ₹4,50,000, ₹3,52,000, ₹68,600, and ₹29,400. Priya's final responsibility must not appear as ₹0.

## Document intake and human-review path

1. Select all three generated fixtures: `aarav_mri_report.pdf`, `surgeon_estimate.jpg`, and `priya_pt_invoice.png`.
2. Select **Run Sen Scenario**. The searchable MRI PDF can be parsed. If Tesseract is unavailable, the scanned image files will report OCR unavailable and the workflow should pause for human review rather than claim extraction succeeded.
3. Inspect the named human-review checkpoints and the source/status details. The uploaded fixture facts may proceed only after explicit review. Candidate CPT mappings and missing diagnosis/coverage remain visibly unresolved; do not confirm a field that the document did not provide.
4. Check the audit trail for intake and review events. If a required field remains unavailable, keep the workflow paused or the corresponding result undetermined.

This path demonstrates bounded extraction and the safe failure/HITL route; it does not demonstrate production OCR accuracy. In the currently verified environment, the real Tesseract test is skipped because the system executable is absent.
