# DuCO-Agent Prompt Sequence

Run these **nine prompts in order, one feature at a time**. Each prompt has its own feature branch, verification gate, semantic commit, and PR. Do not execute prompts in parallel. Finish, verify, commit, push, and open the current prompt's PR before moving to the next prompt. Unless the user asks to wait for merge, stack the next feature branch on the previous feature branch and target its PR at that predecessor; record the dependency in both PR descriptions. Follow [rules.md](rules.md) and the full project requirements linked from [context.md](context.md).

The assignment screenshots are reflected in the sequence: the four named input files, Priya/Aarav scenario, exact estimate amounts, assessment rubric, feature-branch rule, semantic commits, and PR workflow. The files are synthetic fixtures; never imply they are real medical or insurance records.

## Required loop for every prompt

1. After the previous prompt's PR is open, create only the branch named for the next prompt below from the previous feature branch unless the user directs a different base.
2. Implement only that prompt's feature and add focused tests.
3. Run its verification gate. If anything fails, fix it on the same branch and rerun the gate; do not continue.
4. When all checks pass, update status documentation, create a semantic commit, push the branch, and open one PR targeting its predecessor branch in the stack with a description limited to that feature. Target `main` only if the user explicitly directs it.
5. Once the PR is open and the status log is updated, continue to the next prompt. Do not merge predecessor PRs or target `main` unless the user directs that workflow.

| Prompt | Branch |
|---:|---|
| 1 | `chore/test-runner` |
| 2 | `feature/mock-input-documents` |
| 3 | `feature/document-ocr` |
| 4 | `feature/structured-extraction` |
| 5 | `feature/intake-workflow` |
| 6 | `feature/preauth-pdfs` |
| 7 | `feature/cost-flow` |
| 8 | `feature/audio-briefing` |
| 9 | `chore/integration-demo` |

## Prompt 1 — Inspect current state and establish the check runner

**Branch:** `chore/test-runner`

### Prompt

```text
Read rules.md, context.md, context-part-01.md through context-part-05.md, implementation-status.md, README.md, remaining-gaps.md, and EXPLANATION.md. Inspect git status, the backend tests, and frontend/AGENTS.md. After the previous docs/workflow PR is merged, create branch `chore/test-runner` from the latest `main`. Preserve all existing work and change only the runner/status files in this prompt.

The backend suite currently uses plain functions named test_*. Add backend/run_checks.py as a small reusable runner that discovers every test_*.py file under backend/tests, imports it, runs every zero-argument test_* function, prints each result, and exits nonzero on failure. Do not add new project behavior in this prompt. If dependencies are missing, use backend/requirements.txt and the local ignored backend/venv; do not assume Tesseract is installed.

After creating the runner, run it and the frontend TypeScript check. Record the exact results in your response. Stop if either check fails; fix the runner or environment issue before moving on. Do not mark broader integration, OCR, or UI behavior as verified by these checks.
```

### Verification after Prompt 1

- `./backend/venv/bin/python backend/run_checks.py` — all discovered backend checks pass (baseline expected: 23 at the time this sequence was written).
- `cd frontend && npx tsc --noEmit` — exits successfully.
- Confirm `git status` shows only intended runner/status changes. Then commit, push, and open the Prompt 1 PR; wait for it to merge before Prompt 2.

## Prompt 2 — Generate the assignment's synthetic input files

**Branch:** `feature/mock-input-documents`

### Prompt

```text
Read rules.md and the input requirements in context-part-01.md §§3 and 5 plus Appendix A in context-part-05.md. After Prompt 1's PR merges, create branch `feature/mock-input-documents` from the updated `main`. Add a reproducible generator under mock_data/ and create these files under mock_data/inputs/: priya_pt_invoice.png, aarav_mri_report.pdf, and surgeon_estimate.jpg. Keep the existing user_query.txt.

Use only assignment facts. The PT image should look like a scanned, slightly crumpled invoice and include the stated ₹30,000 total and the described PT services/handwritten-note condition, but must not state an ICD-10 or confirmed CPT code. The MRI PDF must state the complete ACL tear and medial meniscus tear. The estimate image must show CPT 29888 — ₹3,50,000 and CPT 29881 — ₹1,00,000, with a ₹4,50,000 total. Mark each fixture synthetic/demo data. Do not invent real clinic, doctor, hospital, member, diagnosis, or policy details. If dates are included for OCR realism, label them visibly as synthetic fixture dates.

Add focused tests that validate the generator's outputs and key document text/values. Update README.md and remaining-gaps.md to show these fixtures now exist. After the prompt, run the tests described below and stop on failure.
```

### Verification after Prompt 2

- `./backend/venv/bin/python backend/run_checks.py` — all checks pass, including new fixture checks.
- Verify all three files exist and their magic bytes match PNG, PDF, and JPEG respectively.
- Use PyMuPDF to confirm the MRI PDF and generator output contain the specified facts; assert the PT fixture has no ICD-10 or confirmed CPT code and the estimate totals ₹4,50,000.
- Then commit, push, and open the Prompt 2 PR; wait for it to merge before Prompt 3.

## Prompt 3 — Add robust document text extraction and OCR preprocessing

**Branch:** `feature/document-ocr`

### Prompt

```text
After Prompt 2's PR merges, create branch `feature/document-ocr` from the updated `main`. Inspect the current extraction service and fixtures before editing. Extend extraction to preprocess PNG/JPEG scans (orientation, contrast, denoise/deskew where practical), extract searchable PDF text with PyMuPDF, and OCR image/scanned-PDF pages with Tesseract. Preserve page/source references and OCR confidence where the engine provides it. Keep retries bounded and do not make a failed OCR attempt look successful.

Return an explicit unavailable/error state if the Tesseract executable or Python dependency is absent. Do not change case calculation behavior in this prompt. Add focused tests for searchable PDF extraction, image preprocessing/OCR success where Tesseract is available, invalid files, low-confidence results, scanned-PDF fallback, and missing-Tesseract behavior. Tests must skip only the real OCR integration when the executable is unavailable; the unavailable-path test must always run.

Run the full backend check runner after the change. Report whether real Tesseract OCR actually ran in this environment. Stop on failing checks.
```

### Verification after Prompt 3

- `./backend/venv/bin/python backend/run_checks.py` — all checks pass.
- If Tesseract is installed: verify OCR of both generated images returns the expected key text. If not installed: verify the explicit unavailable response and report OCR as unverified.
- Verify a scanned PDF takes the OCR fallback path or returns an explicit unsupported state; it must not return an empty successful extraction.
- Then commit, push, and open the Prompt 3 PR; wait for it to merge before Prompt 4.

## Prompt 4 — Structure extracted fields with provenance and validation

**Branch:** `feature/structured-extraction`

### Prompt

```text
After Prompt 3's PR merges, create branch `feature/structured-extraction` from the updated `main`. Using only the generated fixtures and extracted text, add typed structured extraction records for patient, document type, diagnoses/findings, line items, amounts, stated total, candidate codes, provenance, source filename/page, and confidence. Preserve uncertainty instead of fabricating values.

For Aarav, extract the two stated CPT/amount pairs and MRI findings. Recompute the estimate total and flag a mismatch. For Priya, preserve the ₹30,000 invoice total and service wording; any CPT mapping remains inferred/candidate and ICD-10 remains missing. Never promote an OCR guess or code candidate to confirmed without human confirmation. Add tests for expected extraction, arithmetic mismatch, uncertain OCR, missing ICD-10, and provenance on every extracted field.

Run the full backend check runner and stop on any failure. Update status documentation only with test output from this run.
```

### Verification after Prompt 4

- `./backend/venv/bin/python backend/run_checks.py` — all checks pass.
- Assert extracted estimate lines sum to ₹4,50,000 and a deliberately altered stated total raises a validation flag/HITL state.
- Assert Priya's diagnosis is `missing` and candidate CPTs are labeled `inferred`/candidate, never confirmed.
- Then commit, push, and open the Prompt 4 PR; wait for it to merge before Prompt 5.

## Prompt 5 — Connect uploaded documents to the case workflow

**Branch:** `feature/intake-workflow`

### Prompt

```text
After Prompt 4's PR merges, create branch `feature/intake-workflow` from the updated `main`. Integrate validated document extraction records into case state and orchestration. Uploaded documents should inform claims only after classification and extraction validation; missing, conflicting, low-confidence, or mismatched data must route to a resumable human checkpoint. Preserve the current fixed Sen scenario as a fallback/demo path only when no documents were uploaded.

Use configured mock policy rules and existing deterministic calculations. Do not let the LLM or raw OCR compute payments. Priya's final OOP must remain cannot_determine while required coverage/diagnosis data is missing. Record sources, validation results, routing, and human actions in the audit trail. Add end-to-end tests for the generated three documents, total mismatch, low confidence/HITL resume, and missing PT coverage.

Run the full backend check runner after this prompt and stop if any test fails.
```

### Verification after Prompt 5

- `./backend/venv/bin/python backend/run_checks.py` — all checks pass.
- E2E case shows Aarav's primary/secondary rules from mock config and the oracle arithmetic; Priya remains explicitly undetermined.
- E2E mismatch/low-confidence cases pause for human review and resume without losing provenance/audit history.
- Then commit, push, and open the Prompt 5 PR; wait for it to merge before Prompt 6.

## Prompt 6 — Generate insurer-specific pre-authorization PDFs

**Branch:** `feature/preauth-pdfs`

### Prompt

```text
After Prompt 5's PR merges, create branch `feature/preauth-pdfs` from the updated `main`. Read pre-authorization requirements in context-part-03.md §16 and output requirements in §17. Add downloadable PDF rendering for the two Aarav surgery pre-authorization drafts, reusing the current letter content and mock policy configuration. Keep Insurer1 and Insurer2 letters separate and identify primary/secondary designation only as a fictional mock-config result.

Include the available MRI findings, CPT/amounts, estimate total, and every missing field. Do not invent ICD-10, surgeon, hospital, or provider details. A generated draft must never say submitted or approved. Keep submission/status transitions separate and based only on explicit mock API responses. Add tests that inspect the generated PDF text and response headers.

Run the full backend check runner and stop on failure.
```

### Verification after Prompt 6

- `./backend/venv/bin/python backend/run_checks.py` — all checks pass.
- Open each generated PDF with PyMuPDF and assert insurer name, patient, procedures, costs, draft label, and missing fields are present.
- Assert neither draft claims approval or submission.
- Then commit, push, and open the Prompt 6 PR; wait for it to merge before Prompt 7.

## Prompt 7 — Add the visual cost-flow dashboard

**Branch:** `feature/cost-flow`

### Prompt

```text
After Prompt 6's PR merges, create branch `feature/cost-flow` from the updated `main`. Read context-part-03.md §17 and the existing frontend/AGENTS.md and installed Next.js docs before editing the UI. Add an accessible visual flow for billed amount → primary payment → secondary payment → patient responsibility. Make estimated, pending, confirmed, and cannot-determine states visually distinct; never draw an unknown amount as zero. Use the existing INR values and calculation response, and avoid adding a visualization dependency unless the current stack cannot meet the requirement.

Add or update a small test for any pure flow-data mapping introduced. Keep the existing upload control and dashboard behavior. Run frontend type checking and the full backend check runner after the prompt. Stop if either fails.
```

### Verification after Prompt 7

- `cd frontend && npx tsc --noEmit` — exits successfully.
- `./backend/venv/bin/python backend/run_checks.py` — all checks pass.
- Confirm Priya's unknown amount is represented as unknown/pending, not ₹0; confirm the diagram uses the calculation values without recomputing them in the UI.
- Then commit, push, and open the Prompt 7 PR; continue to Prompt 8 on a stacked branch unless the user asks to wait for merge.

## Prompt 8 — Resolve the audio output decision and add a safe TTS path

**Branch:** `feature/audio-briefing`

### Prompt

```text
After Prompt 7's PR is open, create branch `feature/audio-briefing` from `feature/cost-flow`. Read context-part-03.md §17.4 and context-part-05.md §27.3 (especially OD-16). Do not silently choose a paid provider, voice, language, or send case data to a third party. Implement a provider interface with a transcript-only fallback when no approved TTS configuration is present. If an approved provider/configuration is already present in the repository, implement it behind that interface; otherwise record OD-16 as open and leave synthesis disabled by default.

Add tests for transcript consistency with validated calculation values, missing-provider fallback, and audio response metadata when a mock provider is injected. Never announce an audio file exists when only a transcript is returned. Run the full backend check runner and frontend type check; stop on failure.
```

### Verification after Prompt 8

- `./backend/venv/bin/python backend/run_checks.py` — all checks pass.
- `cd frontend && npx tsc --noEmit` — exits successfully.
- Without a configured provider, response clearly reports transcript available and audio unavailable. With an injected mock, verify a valid audio payload and MIME type without external calls.
- Then commit, push, and open the Prompt 8 PR; continue to Prompt 9 on a stacked branch unless the user asks to wait for merge.

## Prompt 9 — Final integration, security review, and demo readiness

**Branch:** `chore/integration-demo`

### Prompt

```text
After Prompt 8's PR is open, create branch `chore/integration-demo` from `feature/audio-briefing`. Review all changes from Prompts 1–8 against the assessment rubric in context-part-05.md §26 and acceptance criteria in §29. Fix integration gaps without redoing completed setup. Add a concise demo walkthrough that uses the synthetic files and demonstrates a normal path plus one failure/HITL path. Review upload size/type handling, sensitive-data logging, in-memory retention, missing values, mock labels, and status provenance; document limitations rather than claiming unimplemented security controls.

Run the full backend check runner, frontend type check, and a backend smoke check for /health and /docs. Verify the generated fixtures, PDFs, cost flow, transcript/audio fallback, and audit trail. Update README.md, implementation-status.md, remaining-gaps.md, and EXPLANATION.md with only observed results. After all checks pass, commit, push, and open the Prompt 9 PR targeting `feature/audio-briefing`.
```

### Verification after Prompt 9

- `./backend/venv/bin/python backend/run_checks.py` — all checks pass.
- `cd frontend && npx tsc --noEmit` — exits successfully.
- Start the backend and verify `/health` and `/docs` respond; perform the documented browser demo only if the browser environment is available.
- Confirm docs distinguish implemented, tested, and still-open work. Then commit, push, and open the Prompt 9 PR targeting `feature/audio-briefing`; stop after reporting the PR link.

## Approved continuation

Milestones A–F, their acceptance criteria, and the current progress tracker are in [PLAN.md](PLAN.md). Use one named feature branch and PR per milestone. Branch from updated main only after the preceding PR has received human review, merge approval, and has merged. Do not merge or submit unattended.
