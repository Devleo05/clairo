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

### Why image OCR may show “unavailable”

The Python `pytesseract` package is only a connector; image OCR also needs the separate Tesseract OCR program installed on the computer and available on `PATH`. In the environment checked for this demo, that program is absent, so `priya_pt_invoice.png` and `surgeon_estimate.jpg` do not get OCR text and the workflow asks for human review. The searchable text in `aarav_mri_report.pdf` is extracted separately with PyMuPDF. This is an environment dependency, not a missing fixture file.

## Normal scenario

1. Leave the optional document picker empty and select **Run Sen Scenario**. This runs the deterministic configured mock case.
2. Confirm the workflow completes, the cost flows display the backend amounts, and Priya's amount remains **Cannot be determined**.
3. Download each insurer's draft PDF and confirm the files are separately labeled draft/not submitted/not approved.
4. Select **Generate Patient Briefing**. With current configuration, the transcript is available and audio is explicitly unavailable because no TTS provider is approved/configured (OD-16 remains open).
5. Review the audit trail for the workflow events.

For the current synthetic oracle, Aarav's billed, primary, secondary, and patient-responsibility amounts are ₹4,50,000, ₹3,52,000, ₹68,600, and ₹29,400. Priya's final responsibility must not appear as ₹0.

## Document intake and human-review path

1. Select all three generated fixtures: `aarav_mri_report.pdf`, `surgeon_estimate.jpg`, and `priya_pt_invoice.png`.
2. Select **Run Sen Scenario**. The searchable MRI PDF can be parsed. If the separate Tesseract OCR program is not installed/on `PATH`, the two scanned image files will report OCR unavailable and the workflow should pause for human review rather than claim extraction succeeded. The Python package alone is not enough to run OCR.
3. Inspect the named human-review checkpoints and the source/status details. The uploaded fixture facts may proceed only after explicit review. Candidate CPT mappings and missing diagnosis/coverage remain visibly unresolved; do not confirm a field that the document did not provide.
4. If the browser asks **“Enter the human-confirmed estimate total in rupees”**, inspect `surgeon_estimate.jpg`. The synthetic estimate lists ₹3,50,000 and ₹1,00,000, totaling ₹4,50,000. If that matches the file you selected, enter `450000` (digits only; no `₹` or commas) and choose **OK**. This confirms the total only; it does not resolve the other checkpoints.
5. For **“Upload the required mri_report document”**, the screenshot shows only two selected files. Do not confirm that the MRI is present. Select all three files and click **Run Sen Scenario** again to start a fresh case with the MRI included.
6. For Priya's missing diagnosis and PT coverage, **Confirm & Resume Workflow** acknowledges that the data is missing; it does not create an ICD-10 code or coverage. Keep her result undetermined. For an extraction marked unavailable, do not confirm it unless you have inspected the source and can verify the extracted facts; the control does not provide a form to enter corrected fields.
7. Check the audit trail for intake and review events. If a required field remains unavailable, keep the workflow paused or the corresponding result undetermined.

This path demonstrates bounded extraction and the safe failure/HITL route; it does not demonstrate production OCR accuracy. In the currently verified environment, the real OCR test is skipped because the Tesseract program is not installed or on `PATH` (even though the Python connector package is installed).
