# <img src="frontend/src/app/icon.svg" alt="" width="32" height="32"> DuCO-Agent

DuCO-Agent coordinates benefits for households covered by two health plans. It combines medical documents, scanned bills and a patient request into reviewed evidence, a reconciled INR estimate, insurer-specific preauthorization drafts and a spoken briefing. The bundled synthetic case follows Priya and Aarav Sen, each a policyholder on one plan and a dependent on the other.

![Light dashboard showing the reconciled household and claim cost estimates](docs/assets/dashboard-light.webp)

[Quick start](#quick-start) · [Architecture](docs/ARCHITECTURE.md) · [Demo data and results](#demo-data-and-results) · [Verification](#verification) · [Manual walkthrough](TESTSTEPS.md)

## Engineering Highlights

| Capability | Technical Approach | Impact |
|---|---|---|
| Agentic orchestration | The [bounded orchestrator](backend/agents/orchestrator.py) routes work by transcript intent, validated evidence, real low-confidence OCR retries, and typed insurer responses. An opt-in [LLM reasoning adapter](backend/services/llm_reasoner.py) (`DUCO_LLM_PROVIDER=off` by default) adds intent extraction, max-2-iteration pre-auth draft reflection, and pause/block explanations with deterministic fallback. | Missing evidence and insurer timeouts can be resolved in the same case, with an inspectable decision path and financial math isolated from any LLM. |
| Evidence-backed OCR | [PyMuPDF and Tesseract](backend/services/extraction.py) read native PDFs and scanned images. [Structured extraction](backend/services/document_structuring.py) retains source evidence, reconciles agreed `high_contrast`/`currency_crop` totals against Tesseract 5.5 `₹` glyph misreads, and emits inferred ICD-10 candidates (`S83.51-`, `S83.2-`, `M54.50`, `G89.29`) without auto-confirming. | Users can check totals and clinical fields against the source before confirming them; human review is never bypassed. |
| Safe review and release | [Case routes](backend/api/cases.py) enforce validation checkpoints (including `DIAGNOSIS_MISSING` and optional ICD-10 confirmation) and invalidate stale reviews and artifacts when evidence changes. | Invalid evidence cannot release an estimate. Claims fail closed as `cannot_determine` whenever a policy omits coverage. |
| Deterministic finance | The [COB engine](backend/services/cob.py) and [calculation engine](backend/services/calculation.py) use integer paise, half-up rounding, largest-remainder allocations, and standard lesser-of secondary COB (`min(own_benefit, remaining_after_primary)`). A [claim ledger](backend/services/claim_ledger.py) supports policy-period rollover, idempotent posting, and opt-in illustrative PT rollover scenarios (`per_member` vs. `family_shared`, both `₹0` household OOP under lesser-of COB). | Payer contributions reconcile to the paise across the ₹4,80,000 household total, repeat posting cannot consume the same benefit twice, and illustrative assumptions stay clearly separated from strict defaults. |
| Clinical drafts and reporting | [Output generation](backend/services/outputs.py) and the [case report](backend/services/case_report.py) use validated payer roles, CPTs, MRI-to-CPT medical-necessity summaries, candidate/confirmed ICD-10 blocks, secondary primary-EOB prerequisites, and clinician sign-off checklists. | Each insurer gets a distinct, compliant draft. The household gets one report with figures and open items. |
| Patient-centred briefings | [Windows speech](backend/services/local_speech.py) (`DUCO_TTS=windows`) and [macOS speech](backend/services/macos_speech.py) (`DUCO_TTS=macos`, via `say` + `afconvert`) read the validated case with lakh/thousand phrasing. | Patients on Windows and macOS can preview, listen, seek, download WAVs, or follow the transcript offline, with automatic transcript fallback on Linux. |
| Accessible cost breakdown | Proportional SVG Sankey cost flow diagrams (household and per-claim, with hover and keyboard focus states) sit alongside stage cards, keyboard-accessible tables, and an opt-in (default OFF) PT & rollover scenario comparison table. The dashboard supports light, AMOLED and reduced-motion settings. | Patients can inspect proportional cost flows, strict defaults, and rollover comparisons in their preferred format. |

## Architecture and stack

The Next.js and React dashboard calls a FastAPI backend. PyMuPDF extracts native PDF text and renders scanned pages for Tesseract. A bounded Python orchestrator uses typed insurer tools, human review and a pure integer-paise calculation layer. ReportLab builds PDFs. Windows Speech renders local WAV files with installed voices. See the [state and tool diagrams](docs/ARCHITECTURE.md).

## Quick start

Use Python 3.12, Node.js 22.13+ on the 22.x line or Node 24+, and npm. The release was verified with Python 3.12.10, Node 26.13.0, npm 11.20.0 and Tesseract 5.4.0.20240606. Install [Tesseract with English language data](https://tesseract-ocr.github.io/tessdoc/Installation.html) and use installed Edge or Chrome for browser checks. Windows is required for local speech.

### One-time setup

Clone using a GitHub account with repository access and install the dependencies.

**Windows PowerShell**

```powershell
git clone https://github.com/Devleo05/duco-agent-ai-assessment.git
Set-Location duco-agent-ai-assessment
py -3.12 -m venv backend/venv
& backend/venv/Scripts/python.exe -m pip install -r backend/requirements.txt
npm --prefix frontend ci
```

**Linux or macOS**

Install Tesseract with English data. On Debian/Ubuntu use `sudo apt install tesseract-ocr tesseract-ocr-eng`. On macOS with Homebrew use `brew install tesseract`. Clone the same repository, then run from its root:

```bash
python3.12 -m venv backend/venv
backend/venv/bin/python -m pip install -r backend/requirements.txt
npm --prefix frontend ci
```

### Run locally

From the repository root:

```sh
npm start
```

Wait for **DuCO-Agent ready**, then open the [dashboard](http://localhost:3017). The [API health endpoint](http://127.0.0.1:8017/health) returns `{"status":"ok"}`. Keep the terminal open and press Ctrl+C to stop both services.

If Windows asks whether to terminate the npm batch job after Ctrl+C, type `Y` and press Enter.

The launcher uses the existing virtual environment and Next.js dev server. It checks Tesseract and `eng`, configures browser-to-API access and checks common Windows Tesseract locations when the executable is missing from PATH. For a custom installation, add its directory to PATH. Windows (`DUCO_TTS=windows`) and macOS (`DUCO_TTS=macos` when `/usr/bin/say` and `/usr/bin/afconvert` exist) enable offline speech automatically; Linux uses transcript-only mode. No cloud credentials are required. See [audio providers](docs/IMPLEMENTATION.md#audio-providers).

If a port is in use, stop the service that owns it or set `BACKEND_PORT` and `FRONTEND_PORT` before running `npm start`. Use the URLs printed by the launcher.

### Manual startup fallback

On Windows, open PowerShell at the repository root:

```powershell
$env:Path = "C:/Program Files/Tesseract-OCR;$env:Path"
tesseract --version
tesseract --list-langs
$env:DUCO_TTS = "windows"
$env:DUCO_DASHBOARD_ORIGINS = "http://localhost:3017"
& backend/venv/Scripts/python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8017
```

Adjust the Tesseract directory if installed elsewhere. The language list must include `eng`. The [health endpoint](http://127.0.0.1:8017/health) returns `{"status":"ok"}`.

In a second terminal, from the repository root:

```powershell
$env:NEXT_PUBLIC_API_BASE = "http://127.0.0.1:8017"
npm --prefix frontend run build
npm --prefix frontend run start -- --hostname 127.0.0.1 --port 3017
```

Open [DuCO-Agent](http://localhost:3017) and follow [TESTSTEPS](TESTSTEPS.md).

On Linux or macOS, run the API from the repository root:

```bash
DUCO_DASHBOARD_ORIGINS=http://localhost:3017 backend/venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8017
```

In a second terminal at the root:

```bash
export NEXT_PUBLIC_API_BASE=http://127.0.0.1:8017
npm --prefix frontend run build
npm --prefix frontend run start -- --hostname 127.0.0.1 --port 3017
```

Transcript-only mode works without Windows voices or any speech account. For Windows voice requirements and optional Azure API behavior, see [Audio providers](docs/IMPLEMENTATION.md#audio-providers).

## Demo data and results

| File | Source evidence |
|---|---|
| [PT invoice PNG](mock_data/inputs/priya_pt_invoice.png) | ₹30,000, service dates and simulated notes. CPT 97161 and 97110 are candidates. |
| [Knee MRI PDF](mock_data/inputs/aarav_mri_report.pdf) | Complete ACL tear and medial meniscus tear. |
| [Surgery estimate JPG](mock_data/inputs/surgeon_estimate.jpg) | CPT 29888 at ₹3,50,000 and CPT 29881 at ₹1,00,000. |
| [Request transcript TXT](mock_data/inputs/user_query.txt) | Aarav asks about surgery, PT, payer order, patient cost and preauthorization. |

| Estimate | Billed | Primary | Secondary | Estimated patient OOP |
|---|---:|---|---|---:|
| Aarav | ₹4,50,000 | Insurer2 · ₹3,52,000 | Insurer1 · ₹98,000 | ₹0 |
| Priya | ₹30,000 | Insurer1 · ₹21,000 | Insurer2 · ₹9,000 | ₹0 |
| Household | ₹4,80,000 | ₹3,73,000 | ₹1,07,000 | ₹0 |

The dashboard provides a consolidated case report and two insurer-specific preauthorization drafts. The mock authorization path can return pending. The drafts and estimates use the bundled fictional policies.

![AMOLED dashboard showing the same validated results](docs/assets/dashboard-dark.webp)

## Verification

Run from the root on Windows after Tesseract is on PATH. Run the browser checks against the running app with Edge installed.

```powershell
$env:Path = "C:/Program Files/Tesseract-OCR;$env:Path"
$env:DUCO_VERIFY_WINDOWS_TTS = "1"
& backend/venv/Scripts/python.exe backend/run_checks.py
& backend/venv/Scripts/python.exe -m pip check
Push-Location frontend
npx tsc --noEmit
npm run lint
npm run test:cost-flow
$env:NEXT_PUBLIC_API_BASE = "http://127.0.0.1:8017"
npm run build
Pop-Location
$env:DUCO_TEST_ORIGIN = "http://localhost:3017"
$env:DUCO_BROWSER_THEME = "light"
$env:DUCO_VERIFY_BROWSER_AUDIO = "1"
npm --prefix frontend run test:browser
npm --prefix frontend run test:voices
```

On Unix use `backend/venv/bin/python` for the Python checks and omit the Windows speech flag. Cost-flow, TypeScript and lint commands are platform-independent.

**Release verification (upgraded cross-OS suite on macOS):** **91 passed, 3 skipped (2 Windows TTS + 1 opt-in live macOS TTS), 0 failed (94 total)** via `backend/run_checks.py`, plus live `DUCO_VERIFY_MACOS_TTS=1` synthesis (**PASS** with Rishi `en-IN`). `pip check` reported no broken requirements. Frontend `test:cost-flow`, `tsc --noEmit`, `eslint`, and the Next.js 16.5.0 Turbopack production build all passed. Previous Windows release verification (78 checks + Edge workflow and voice-switch tests) and traceability are recorded in [IMPLEMENTATION.md](docs/IMPLEMENTATION.md#release-verification).

**Launcher verification:** A fresh Windows console discovered Tesseract without a PATH entry, waited for API and dashboard readiness, and served the four-input Edge workflow with real OCR and both offline voices. Ctrl+C released both launcher ports. An occupied-port run left the existing service running. Linux and macOS launcher behavior has yet to be tested.

[Requirement-to-test traceability](docs/IMPLEMENTATION.md#requirement-traceability) maps control flow, multimodal intake, financial accuracy and output usability to implementation and regression evidence.

## Assumptions and limits

Policies, authorizations and clinical inputs are synthetic. The local workflow produces estimates and drafts. Clinical decisions, insurer submissions and final settlements are outside its scope. OCR can misread values or handwriting. Code mapping uses a limited reference and missing codes require human judgment. Case data and the ledger are process-local. Progress is shown from completed API responses. See [implementation details and known limits](docs/IMPLEMENTATION.md).
