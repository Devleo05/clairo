# DuCO-Agent — Verified Handover

**Repository:** `duco-agent-ai-assessment`
**Last checked:** 2026-12-04
**Purpose:** help the next contributor continue from the actual code and test state without repeating setup.

## Project and assignment scenario

DuCO-Agent is a synthetic demonstration of coordinating fictional dual health plans for Priya and Aarav Sen. Aarav's estimate lists CPT 29888 (₹3,50,000) and CPT 29881 (₹1,00,000). Priya's physical-therapy invoice is ₹30,000, but her diagnosis and PT coverage remain missing. The policy JSON files define fictional mock behavior; the outputs are not real insurance guidance or coverage decisions.

The expected mock calculation for Aarav is ₹4,50,000 billed, ₹3,52,000 primary, ₹68,600 secondary, and ₹29,400 patient responsibility. Priya's final responsibility remains `cannot_determine`. The workflow preserves missing values and routes uncertain uploaded facts through human review.

## Architecture and repository map

- `backend/main.py` creates the FastAPI app and health endpoint.
- `backend/api/cases.py` handles case creation, file upload, workflow execution, checkpoint resolution, draft letters/PDFs, and the audio briefing endpoint.
- `backend/api/mock_insurers.py` exposes fictional insurer endpoints and scenario controls.
- `backend/agents/orchestrator.py` performs conditional workflow steps, validation, calculation, retry/HITL routing, and audit recording.
- `backend/models/` contains case state, document provenance, checkpoints, and audit types.
- `backend/services/` contains bounded OCR and text extraction, fixture-specific structuring, intake mapping, COB rules, integer-paise calculations, and outputs.
- `backend/tests/` plus `backend/run_checks.py` contain the direct-call backend test suite.
- `frontend/src/app/page.tsx` is the dashboard for uploads, review checkpoints, claim cost flows, PDF drafts, transcript/audio state, and audit history.
- `frontend/src/app/costFlow.ts` maps server calculation values to accessible flow stages; it does not recalculate them.
- `mock_data/generate_inputs.py` reproducibly creates the synthetic PT invoice PNG, MRI PDF, and surgeon estimate JPEG. `mock_data/inputs/user_query.txt` is the scenario text.
- `mock_data/policies/` contains fictional insurer terms; `mock_data/expected_outputs/` contains the calculation oracle.
- `context-part-01.md` through `context-part-05.md` are the detailed requirements; `context.md` is their index. `rules.md` and `sequence.md` describe the feature-by-feature stacked PR workflow.

## Implemented behavior

1. The user may upload PNG, JPEG, PDF, and TXT files. The API reads at most 10 MB plus one byte per file and rejects a file larger than 10 MB; it validates supported image/PDF signatures (TXT is accepted by extension). Extraction and structuring run in memory. Case state keeps structured values, provenance and SHA-256 metadata rather than original file bytes.
2. Searchable PDFs use PyMuPDF. Image and scanned-PDF OCR use Tesseract when installed, with bounded retries and explicit unavailable/review states. The Python `pytesseract` connector is installed here, but the separate Tesseract OCR program is not installed or on `PATH`, so live image OCR was not verified.
3. The parser is deliberately limited to the supplied synthetic fixtures. It records source/page/evidence/confidence, flags mismatched totals and low-confidence fields, leaves Priya's diagnosis absent, and treats suggested PT codes as candidates.
4. The workflow supports validation, human checkpoints and resume, then calculates using integer paise and fictional policy configuration. The main orchestrator reads policy JSON directly; the separately implemented mock insurer HTTP endpoints are tested independently and are not called by the case workflow. The case store is process-local memory.
5. Two separate insurer-specific pre-authorization PDFs can be downloaded. They remain drafts and are never represented as submitted or approved.
6. The dashboard presents billed → primary → secondary → patient values for both cases, including explicit unknowns and a semantic table alternative.
7. The patient briefing transcript uses calculated values. A TTS provider protocol may be injected for tests/integration, but no provider, voice or language is approved/configured. OD-16 stays open; by default the API reports transcript available and audio unavailable. The frontend renders an audio player only when audio data and MIME metadata exist.

## Security and scope review

- No production application logger currently records uploaded text or patient facts; the workflow audit records event details. The test runner prints test names/results only.
- Upload size is limited per file, not across the complete multipart request or number of files. There is no authentication, authorization, rate limiting, or persistent encrypted case store. Case and extracted values remain in process memory and disappear on restart.
- Upload validation checks allowed signatures for PDF/PNG/JPEG and accepts TXT based on its suffix; it is not malware scanning or a full content-safety boundary. Do not use real medical records.
- API routes return case state and documents without user authentication. This is a local assessment demo, not a deployable patient-data service.
- Image OCR requires both the Python `pytesseract` connector and the separate Tesseract OCR program. The latter is unavailable here. General clinical extraction, live insurer integration, real coverage interpretation, claim submission, approval, production TTS, and durable storage are not implemented.
- Mock policy values and insurer responses are fictional. Priya's result remains unknown until required data exists; no missing value should be converted to zero.
- Deductible state is not rolled forward across Aarav's and Priya's claims; OD-18 remains open. The frontend uses a built-in scenario query; it does not automatically read `mock_data/inputs/user_query.txt`.

## Local setup and checks

From the repository root:

```bash
./backend/venv/bin/python backend/run_checks.py
cd frontend && npx tsc --noEmit
```

Run the backend and frontend in separate terminals:

```bash
./backend/venv/bin/uvicorn backend.main:app --reload --port 8000
```

```bash
cd frontend && npm run dev
```

Open `http://localhost:3000`; API docs are at `http://localhost:8000/docs` and health is at `/health`.

## Demo walkthrough

See [`DEMO.md`](DEMO.md) for a normal synthetic scenario and a document-review/HITL scenario. Start from the generated files; do not create real patient facts.

## Git workflow and continuation

Use the branch names in `sequence.md`. Complete and verify one feature, commit semantically, push it, and open its PR before starting the next feature. Per the current user direction, continue immediately on the next named branch stacked from the previous feature branch; target each PR at its predecessor and record the dependency. Never push to `main`. PR #22 is open for `feature/audio-briefing`, and PR #24 is open for `chore/integration-demo`, stacked on #22.

Check `implementation-status.md` and `remaining-gaps.md` for the latest verification evidence and outstanding limitations. Treat the current checkout and fresh command output as authoritative if any dated documentation differs.
