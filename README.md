# <img src="frontend/src/app/icon.svg" alt="" width="32" height="32"> DuCO-Agent

DuCO-Agent helps a household understand which health plan pays first, what each plan may cover and what the patient might owe. The Prudential Health assessment demo follows Priya and Aarav Sen, a Mumbai couple with reciprocal dependent coverage. It turns their four synthetic inputs into reviewed evidence, a coordinated INR estimate, clinical draft PDFs and a patient-friendly audio briefing.

![Light dashboard showing the reconciled Aarav estimate and unknown household OOP](docs/assets/dashboard-light.webp)

[Manual test guide](TESTSTEPS.md) · [Architecture](docs/ARCHITECTURE.md) · [Implementation, policy assumptions and test evidence](docs/IMPLEMENTATION.md)

## Engineering decisions that make a difference

| Decision | What the reviewer can see |
|---|---|
| Evidence-backed OCR | Real Tesseract reads both image fixtures. Independent reads can disagree. The review shows source evidence and keeps the original extraction status after human confirmation. |
| Human validation before release | Missing documents, conflicting amounts and candidate CPTs open typed checkpoints. Correct evidence resumes the same case. Stale reviews and outputs are rejected. |
| Agentic tool use with bounded retries | Transcript intents and observed tool outcomes drive branches, targeted rechecks and terminal blockers. Both insurers expose typed mock API tools and the dashboard shows real audit events. |
| Deterministic INR coordination | Integer paise, half-up rounding and stable allocation reconcile the ₹4,50,000 surgery estimate exactly. |
| Deductible rollover with safeguards | A separate two-claim ledger demonstrates shared balances, a new policy period, atomic posting and replay safety. |
| Honest uncertainty | Priya’s missing PT terms leave her OOP and household OOP undetermined. The dashboard, PDF and narration retain that distinction. |
| Useful clinical drafts | Two insurer-specific PDFs include evidence, CPTs, payer role and missing information. The consolidated report ties figures to inputs and decisions. |
| Patient-centred selectable audio | Two offline voices narrate the current validated case, with lakh/thousand phrasing, preview, seek, download and transcript highlighting driven by speech markers. |
| Readable, reproducible demo | Keyboard-accessible cost tables, light and AMOLED themes, reduced motion and four tracked inputs support a repeatable browser rehearsal. |

## Architecture and stack

The Next.js and React dashboard calls a FastAPI backend. PyMuPDF extracts native PDF text and renders scanned pages for Tesseract. A bounded Python orchestrator uses typed insurer tools, human review and a pure integer-paise calculation layer. ReportLab builds PDFs. Windows System.Speech renders local WAV files. See the [state and tool diagrams](docs/ARCHITECTURE.md).

## Fresh clone and startup

Use Python 3.12, Node.js 22.13+ on the 22.x line or Node 24+, and npm. The release was verified with Python 3.12.10, Node 26.13.0, npm 11.20.0 and Tesseract 5.4.0.20240606. Install [Tesseract with English language data](https://tesseract-ocr.github.io/tessdoc/Installation.html) and use installed Edge or Chrome for browser checks. Windows is required for local speech.

### Windows PowerShell

Clone and install once. Authenticate with GitHub using the account invited to the private repository.

```powershell
git clone https://github.com/Devleo05/duco-agent-ai-assessment.git
Set-Location duco-agent-ai-assessment
py -3.12 -m venv backend/venv
& backend/venv/Scripts/python.exe -m pip install -r backend/requirements.txt
npm --prefix frontend ci
```

In the first terminal, from the repository root:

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

### Linux or macOS

Install Tesseract with `eng` and check `tesseract --list-langs`. On Debian/Ubuntu use `sudo apt install tesseract-ocr tesseract-ocr-eng`. On macOS with Homebrew use `brew install tesseract`. From the cloned repository root:

```bash
python3.12 -m venv backend/venv
backend/venv/bin/python -m pip install -r backend/requirements.txt
npm --prefix frontend ci
DUCO_DASHBOARD_ORIGINS=http://localhost:3017 backend/venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8017
```

In a second terminal at the root:

```bash
export NEXT_PUBLIC_API_BASE=http://127.0.0.1:8017
npm --prefix frontend run build
npm --prefix frontend run start -- --hostname 127.0.0.1 --port 3017
```

Transcript-only mode works without Windows voices or any speech account. For Windows voice requirements and optional Azure API behavior, see [Audio providers](docs/IMPLEMENTATION.md#audio-providers).

## Four bundled inputs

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

Download one consolidated case report and two insurer-specific preauthorization drafts. The mock authorization path can return pending. The drafts and figures are for the fictional assessment scenario.

![AMOLED dashboard showing the same validated results](docs/assets/dashboard-dark.webp)

## Tests and assignment coverage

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

| Rubric | Evidence |
|---|---|
| Agentic Autonomy and Control Flow · 40% | Typed tools, observed-result routing, validation loops, bounded retry and same-case human resume. Planning is scenario-scoped. |
| Multi-Modal Integration · 20% | Native and scanned PDFs, two OCR images, actual transcript intents, field evidence and genuine review gates. |
| Mathematical and Compliance Accuracy · 20% | Integer-paise reconciliation, payer rules, exclusions, limits, preauth checks and deductible rollover against fictional configs. |
| Output Aesthetics and Usability · 20% | Responsive dashboard, equivalent tabular cost flow, three PDFs, and patient-friendly voice audio with a transcript fallback. |

## Assumptions and limits

Policies, authorizations and clinical inputs are synthetic. The production-style UI demonstrates a locally scoped workflow; clinical decisions, real insurer submissions and settled payments are outside the demo. OCR can misread values or handwriting. Code mapping uses a limited reference and missing codes require human judgment. Case data and the ledger are process-local. Progress is shown from completed API responses. See [implementation details and known limits](docs/IMPLEMENTATION.md).
