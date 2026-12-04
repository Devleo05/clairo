# DuCO-Agent manual test guide

Use the bundled synthetic files. The insurers, clinical records and payments in this guide are fictional.

## Before you start · Fresh install

1. Install Python 3.12, Node.js LTS (22.13+ or 24+) and [Tesseract with English data](https://tesseract-ocr.github.io/tessdoc/Installation.html).
2. In a PowerShell window, run:

   ```powershell
   git clone https://github.com/Devleo05/duco-agent-ai-assessment.git
   Set-Location duco-agent-ai-assessment
   py -3.12 -m venv backend/venv
   & backend/venv/Scripts/python.exe -m pip install -r backend/requirements.txt
   npm --prefix frontend ci
   ```

3. Verify Tesseract. Adjust its directory if your installer used a different one.

   ```powershell
   $env:Path = "C:/Program Files/Tesseract-OCR;$env:Path"
   tesseract --version
   tesseract --list-langs
   ```

   The commands should return a version and list the language `eng`.

4. For the offline audio demo, use Windows with Microsoft Mark and Microsoft Heera available to Windows Speech. An unavailable voice may appear disabled. The transcript remains available.

## Required 1 · Open the application

1. Open [the dashboard](http://localhost:3017) if the demo is already running. You should see **Coverage coordination** and **Case intake**.
2. To start from a stopped app, open PowerShell at the repository root and run:

   ```powershell
   $env:Path = "C:/Program Files/Tesseract-OCR;$env:Path"
   $env:DUCO_TTS = "windows"
   $env:DUCO_DASHBOARD_ORIGINS = "http://localhost:3017"
   & backend/venv/Scripts/python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8017
   ```

   Leave it open. [API health](http://127.0.0.1:8017/health) should return `{"status":"ok"}`.

3. Open a second PowerShell window at the repository root and run:

   ```powershell
   $env:NEXT_PUBLIC_API_BASE = "http://127.0.0.1:8017"
   npm --prefix frontend run build
   npm --prefix frontend run start -- --hostname 127.0.0.1 --port 3017
   ```

   Open [the dashboard](http://localhost:3017) in Chrome or Edge. For a fresh install, see [README.md](README.md).

![Starting dashboard](docs/assets/case-intake.webp)

## Required 2 · Check light and dark mode

1. On a first visit in a fresh browser profile, the page should match the Windows light or dark preference.
2. Click the sun/moon button at the top right, labelled **Dark mode**. The theme should spread outward from the button in a short circular reveal in current Chrome and Edge.
3. Reload the page. The selected theme should remain. Do this before starting the case so your browser stays on the intake screen.
4. Press Tab until the toggle has a visible outline, then press Enter or Space. Both themes should stay readable. Leave your preferred theme on for intake.

## Required 3 · Add the four files and review them

1. In **Case intake**, click **Choose Files**. Open this folder:

   ```text
   mock_data/inputs
   ```

2. Select all four files:

   - `mock_data/inputs/priya_pt_invoice.png`
   - `mock_data/inputs/aarav_mri_report.pdf`
   - `mock_data/inputs/surgeon_estimate.jpg`
   - `mock_data/inputs/user_query.txt`

3. Check that all four names appear below the picker. **Preview** opens the selected source file in a new tab.
4. Click **Run uploaded case**. During processing you should see **Uploading and processing inputs**. Then look for **Human review required**.
5. Check each open item against the source. Use the applicable button:

   | Review item | What to check and select |
   |---|---|
   | Document extraction | Compare the evidence with its file and click **Confirm document evidence**. |
   | Surgery amount confirmation or total mismatch | The estimate has CPT 29888 at ₹3,50,000 and CPT 29881 at ₹1,00,000. Enter `450000` and click **Confirm total**. |
   | PT amount confirmation | The invoice totals ₹30,000. Enter `30000` and click **Confirm total**. |
   | Candidate codes for the surgery estimate | Verify CPT 29888 and 29881 on the source. Click **Confirm these CPT codes**. |
   | Missing PT diagnosis or coverage | Click **Acknowledge missing information** for each item. Priya’s OOP remains undetermined. |

   OCR readings can vary. Confirm only the items displayed and use the source figures if readings disagree. Financial results appear after resolution.

6. Once complete, open each filename under **Agent execution**. Expect:

   - MRI findings of complete ACL tear and medial meniscus tear.
   - Extracted estimate and invoice totals. The extraction badge keeps the original OCR result. **Human verified** appears after evidence review, and the document shows the human-confirmed total separately.
   - PT invoice CPT candidates **97161** and **97110**. These are suggestions.
   - Aarav’s supplied request under the transcript file. The case should identify surgery, physical therapy, payer order, patient cost and preauthorization.
   - Both Insurer1 and Insurer2 in **Agent Audit Trail**, with eligibility calls for surgery codes 29888 and 29881.

![Human review with an estimate checkpoint](docs/assets/human-review.webp)

## Required 4 · Check the dashboard and PDFs

1. Under **Household financial breakdown**, compare the dashboard with this table:

   | Claim | Billed | Primary payment | Secondary payment | Patient responsibility |
   |---|---:|---:|---:|---:|
   | Aarav’s surgery | ₹4,50,000 | Insurer2 · ₹3,52,000 | Insurer1 · ₹68,600 | ₹29,400 estimated |
   | Priya’s PT | ₹30,000 | Insurer1 · Undetermined | Insurer2 · Undetermined | Undetermined |
   | Household | ₹4,80,000 | Undetermined | Undetermined | Undetermined |

2. Under **Aarav Sen**, check the four-step cost flow. Use Tab to reach **View values as a table** and press Enter. The same amounts should appear. Toggle dark mode and back while reviewing results. Current figures and the case should stay in place.
3. Select **Download case report PDF**. Open the downloaded PDF and confirm the household figures, case evidence, review and audit information.
4. In **Pre-Authorization Letter Drafts**, confirm that both insurers require CPT 29888 and CPT 29881. Select **Download Insurer1 PDF** and **Download Insurer2 PDF**. Open both files and check:

   - Each names the correct insurer. Insurer2 is Aarav’s primary and Insurer1 secondary.
   - Both show the surgery CPTs, ₹4,50,000 estimate, MRI evidence, missing details and **DRAFT - NOT SUBMITTED - NOT APPROVED**.

5. In either insurer panel, click **Submit mock request**, then **Check mock status**. Expect **Mock status: pending**. The PDF remains a draft.
## Required 5 · Compare and play the voices

1. In **Patient Audio Briefing**, the male icon (**Male voice**) starts selected. This is Mark. The female icon (**Female voice**) uses Microsoft Heera for the alternate delivery of the household briefing.
2. Select **Preview voice**. Listen to the short sample. Select **Stop preview** if you want to stop it early.
3. Select **Generate Patient Briefing** and click **Play**. Listen for the payer order, three lakh fifty-two thousand rupees, sixty-eight thousand six hundred rupees, estimated out-of-pocket cost of twenty-nine thousand four hundred rupees, and the undetermined PT or household result.
4. Use the icon named **Pause** to pause and **Replay** to start from the beginning. Try the seek bar, volume and mute controls. Open **Transcript** to read the text or select **Download briefing audio** to save the WAV.

5. Select the female icon and preview it. The previous briefing player should clear. Select **Generate Patient Briefing** again. Play it and listen for a different voice with the same figures.
6. Open **Transcript** during playback. The current segment is highlighted on supported Windows voices. Close the transcript and use **Download briefing audio**. Open the saved WAV in your media player and listen.
7. The selected voice remains after reload while installed. A reload returns to case intake, so finish checking your downloads first.

![Selectable patient audio with transcript](docs/assets/audio-briefing.webp)

## Optional · Recovery and advanced checks

1. **Missing-file recovery.** Start a case with the other three files and omit the MRI. The review area should ask for an MRI and hide the financial downloads. Choose only the MRI file and click **Upload to current case**. Complete the remaining review.
2. **Wrong amount.** If the estimate has an amount review item, enter `2450000` and select **Confirm total**. Expect an error and no financial downloads. Correct it to `450000` after checking the two lines.
3. **Insurer timeout.** Clear the file picker, open **Demo controls**, and choose **Timeout** under **Simulated insurer response**. Click **Run Sen scenario**. Expect **Insurer lookup blocked** and no download buttons. Select **Retry insurer lookup**. Expect the normal Sen results.
4. **Deductible rollover.** Open another PowerShell window at the repository root and run:

   ```powershell
   & backend/venv/Scripts/python.exe -c "from backend.tests.test_claim_ledger import test_rollover_is_shared_across_members_and_resets_on_configured_boundary as check; check(); print('Deductible rollover verified')"
   ```

   Expect **Deductible rollover verified**. This separate synthetic example has two ₹100 bills in one policy period. Primary / secondary / patient payments are ₹56 / ₹14.50 / ₹29.50 for the first, then ₹80 / ₹10 / ₹10 for the second. A new policy period starts with the first split again. The Sen dashboard displays estimates.
5. **Transcript fallback.** Stop the API, run `Remove-Item Env:DUCO_TTS -ErrorAction SilentlyContinue`, then restart it without the speech flag, run the Sen scenario and select **Generate Patient Briefing**. The transcript should appear with an audio unavailable explanation. Restore `DUCO_TTS=windows` to hear the demo again.

### Optional reference · What the advanced checks prove

| Check | Expected result |
|---|---|
| Missing MRI | Review identifies the missing input and outputs stay unavailable until recovery. |
| Insurer timeout | Lookup reports a blocked state and retry completes the case without reuploading. |
| Rollover | Same-period balances carry to the second claim. The new period resets balances. |
| Speech unavailable | The briefing still has text with a clear audio unavailable message. |

## Final manual checklist

- [ ] Four source files listed and transcript request detected.
- [ ] MRI findings, surgery CPTs and PT candidates reviewed.
- [ ] Correct payer order and Aarav amounts in the table.
- [ ] Priya and household patient responsibility stay undetermined.
- [ ] Consolidated report and both separate draft PDFs opened and checked.
- [ ] Mock request status checked without implying real approval.
- [ ] Both voices previewed and generated. Pause, replay, seek, audio download and transcript checked.
- [ ] Light and dark are readable. Theme survives refresh. Keyboard focus is visible.
- [ ] Timeout recovery and separate rollover checked if demonstrating advanced behavior.
