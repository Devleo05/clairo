# DuCO-Agent

A local assessment demo for a dual-insurance household. The app combines synthetic clinical documents, fictional mock insurer responses, deterministic INR calculations and a human review queue. Use the tracked assets. No API key, database, real insurer account or patient data is required.

- [Demo walkthrough and browser tests](DEMO.md)
- [Architecture and control flow](EXPLANATION.md)
- [Final verification and assignment traceability](PLAN.md)
- [Known limitations](remaining-gaps.md)

## Install

Use Python 3.12 and Node.js 22.13+ on Node 22, or Node 24+. The final gate used Python 3.12.10, Node 26.13.0, npm 11.20.0 and Tesseract 5.4.0.20240606 with English data. Tesseract is an operating-system dependency. The Python package only supplies the connector.

### Windows PowerShell

Install Tesseract 5 with the English language data using the [Tesseract Windows installation instructions](https://tesseract-ocr.github.io/tessdoc/Installation.html#windows). Run from the repository root, adjusting the Tesseract directory if needed:

```powershell
py -3.12 -m venv backend/venv
& backend/venv/Scripts/python.exe -m pip install -r backend/requirements.txt
npm --prefix frontend ci
$env:Path = "C:/Program Files/Tesseract-OCR;$env:Path"
tesseract --version
tesseract --list-langs
```

Start the backend with the local English Windows speech voice enabled:

```powershell
$env:DUCO_TTS = "windows"
& backend/venv/Scripts/python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Keep the Tesseract PATH setting in the backend terminal. In a second terminal:

```powershell
npm --prefix frontend run dev -- --hostname 127.0.0.1 --port 3000
```

### Applicable Unix setup

Install Tesseract and English data with `sudo apt install tesseract-ocr tesseract-ocr-eng` on Debian/Ubuntu, or `brew install tesseract` on macOS. Confirm `eng` using `tesseract --list-langs`. [Tesseract package instructions](https://tesseract-ocr.github.io/tessdoc/Installation.html#platforms).

```bash
python3.12 -m venv backend/venv
./backend/venv/bin/python -m pip install -r backend/requirements.txt
npm --prefix frontend ci
./backend/venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

In a second terminal run `npm --prefix frontend run dev -- --hostname 127.0.0.1 --port 3000`. Unix uses the transcript fallback. The final runtime verification was on Windows.

Open [the dashboard](http://localhost:3000). The API exposes [health](http://localhost:8000/health) and [interactive endpoint docs](http://localhost:8000/docs). For custom ports, set `DUCO_DASHBOARD_ORIGINS` on the backend and `NEXT_PUBLIC_API_BASE` on the frontend before starting or building them.

## Inputs and expected results

| Tracked file in `mock_data/inputs` | Case evidence |
|---|---|
| `priya_pt_invoice.png` | ₹30,000 PT invoice with synthetic dates and simulated handwritten notes. CPT 97161 and 97110 are candidates. ICD-10 is absent. |
| `aarav_mri_report.pdf` | Complete ACL tear and medial meniscus tear. |
| `surgeon_estimate.jpg` | CPT 29888 at ₹3,50,000 and CPT 29881 at ₹1,00,000. |
| `user_query.txt` | Supplied voice-to-text request, used for intent detection. |

Under fictional policy version `mock-2026-01`, Insurer2 is Aarav's primary payer and Insurer1 secondary. Estimated payments are ₹3,52,000 and ₹68,600, with ₹29,400 patient responsibility. Priya's order is Insurer1 then Insurer2. Her payment and OOP are undetermined, as is household OOP. Total household billed is ₹4,80,000. The separate fictional ledger scenario tests deductible rollover and period resets. [Sen oracle](mock_data/expected_outputs/sen_scenario_oracle.json) · [Rollover oracle](mock_data/expected_outputs/fictional_rollover_scenario.json)

## Verify

From PowerShell in the repository root:

```powershell
$env:DUCO_VERIFY_WINDOWS_TTS = "1"
& backend/venv/Scripts/python.exe backend/run_checks.py
& backend/venv/Scripts/python.exe -m pip check
Set-Location frontend
npx tsc --noEmit
npm run test:cost-flow
npm run lint
npm run build
```

Use `./backend/venv/bin/python` on Unix. Leave `DUCO_VERIFY_WINDOWS_TTS` unset if the host has no supported voice. Tesseract probes skip when the executable is absent. The final Windows gate enabled both and required zero skips. For browser tests, start both services and follow [DEMO.md](DEMO.md).
