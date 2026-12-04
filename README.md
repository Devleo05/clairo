# <img src="frontend/src/app/icon.svg" alt="" width="32" height="32"> DuCO-Agent

DuCO-Agent coordinates benefits for households covered by two health plans. It combines medical documents, scanned bills and a patient request into reviewed evidence, a reconciled INR estimate, insurer-specific preauthorization drafts and a spoken briefing. The bundled synthetic case follows Priya and Aarav Sen, each a policyholder on one plan and a dependent on the other.

![Light dashboard showing the reconciled Aarav estimate and unknown household OOP](docs/assets/dashboard-light.webp)

[Quick start](#quick-start) · [Architecture](docs/ARCHITECTURE.md) · [Demo data and results](#demo-data-and-results) · [Verification](#verification) · [Manual walkthrough](TESTSTEPS.md)

## Engineering Highlights

| Capability | Technical Approach | Impact |
|---|---|---|
| Agentic orchestration | The [bounded orchestrator](backend/agents/orchestrator.py) routes work by transcript intent, validated evidence and typed insurer responses. Transient insurer reads retry once, and tool outcomes enter the case audit. | Missing evidence and insurer timeouts can be resolved in the same case, with an inspectable decision path. |
| Evidence-backed OCR | [PyMuPDF and Tesseract](backend/services/extraction.py) read native PDFs and scanned images. [Structured extraction](backend/services/document_structuring.py) retains source evidence and conflicting candidates. | Users can check totals and clinical fields against the source before confirming them. |
| Safe review and release | [Case routes](backend/api/cases.py) enforce validation checkpoints and invalidate stale reviews and artifacts when evidence changes. | Invalid evidence cannot release an estimate. Missing PT terms remain undetermined across outputs. |
| Deterministic finance | The [COB engine](backend/services/cob.py) uses integer paise, half-up rounding and stable allocations. A [separate ledger](backend/services/claim_ledger.py) tests policy-period rollover and idempotent posting. | Payer contributions reconcile to the paise and repeat posting cannot consume the same benefit twice. |
| Clinical drafts and reporting | [Output generation](backend/services/outputs.py) and the [case report](backend/services/case_report.py) use validated payer roles, CPTs and clinical evidence. | Each insurer gets a distinct draft. The household gets one report with figures and open items. |
| Patient-centred briefings | [Windows speech](backend/services/local_speech.py) reads the validated case with lakh/thousand phrasing. Mark is the default voice. Microsoft Heera is the Indian English option for briefings that include Priya’s case. | Patients can preview, listen, seek, download or follow a synchronized transcript, including explanations of undetermined costs. |
| Accessible cost breakdown | Visual cost flows have keyboard-accessible tables. The dashboard supports light, AMOLED and reduced-motion settings. | Patients can check the same figures in their preferred format. |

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

The launcher uses the existing virtual environment and Next.js dev server. It checks Tesseract and `eng`, configures browser-to-API access and checks common Windows Tesseract locations when the executable is missing from PATH. For a custom installation, add its directory to PATH. Windows enables offline speech when a supported voice is installed. Linux and macOS use transcript-only mode. No cloud credentials are required. See [audio providers](docs/IMPLEMENTATION.md#audio-providers).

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
| Aarav | ₹4,50,000 | Insurer2 · ₹3,52,000 | Insurer1 · ₹68,600 | ₹29,400 |
| Priya | ₹30,000 | Insurer1 · undetermined | Insurer2 · undetermined | Undetermined |
| Household | ₹4,80,000 | Undetermined | Undetermined | Undetermined |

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

**Release verification:** 78 backend checks passed, with zero failures or skips. Dependency consistency, TypeScript, full lint, cost-flow regression and the production build passed. The final Edge workflow and voice-switch tests passed. See the [observed results and traceability](docs/IMPLEMENTATION.md#release-verification).

**Launcher verification:** A fresh Windows console discovered Tesseract without a PATH entry, waited for API and dashboard readiness, and served the four-input Edge workflow with real OCR and both offline voices. Ctrl+C released both launcher ports. An occupied-port run left the existing service running. Linux and macOS launcher behavior has yet to be tested.

[Requirement-to-test traceability](docs/IMPLEMENTATION.md#requirement-traceability) maps control flow, multimodal intake, financial accuracy and output usability to implementation and regression evidence.

## Assumptions and limits

Policies, authorizations and clinical inputs are synthetic. The local workflow produces estimates and drafts. Clinical decisions, insurer submissions and final settlements are outside its scope. OCR can misread values or handwriting. Code mapping uses a limited reference and missing codes require human judgment. Case data and the ledger are process-local. Progress is shown from completed API responses. See [implementation details and known limits](docs/IMPLEMENTATION.md).
