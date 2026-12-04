# DuCO-Agent demo

Use the synthetic assessment fixtures in `mock_data/inputs`. The dashboard and reports use fictional insurer configurations.

## Start the services

From the repository root, start the API and dashboard in separate PowerShell terminals. Make Tesseract available on the API process PATH for the image scenarios.

```powershell
& backend/venv/Scripts/python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

```powershell
Set-Location frontend
npm run dev
```

Open [the local dashboard](http://localhost:3000). For a custom dashboard origin, set `DUCO_DASHBOARD_ORIGINS` on the API process and `NEXT_PUBLIC_API_BASE` on the frontend before building or starting development mode.

## Run and review a case

1. Use **Run Sen scenario** for the built-in baseline. The report should show ₹4,80,000 household billed, ₹29,400 estimated Aarav patient responsibility, and undetermined Priya and household OOP.
2. Select the MRI PDF, surgeon estimate JPG, PT invoice PNG, and `user_query.txt`, then select **Run uploaded case**. The dashboard lists the inputs, identified request intents, and execution state.
3. Inspect the source file for each review. For a conflicting estimate total, reconcile the two procedure lines before entering `450000`. For a PT total, confirm `30000` against the invoice. Verify the extracted CPTs and acknowledge missing PT diagnosis and coverage. If a source is missing, add it with **Upload to current case**. For a replacement, use the original filename so the API can invalidate the earlier review.
4. After completion, open **View values as a table** and download the consolidated report and both insurers' draft PDFs. A separate mock submission action changes only mock request status. The briefing currently provides a transcript, with playable audio scheduled for milestone E.
5. To verify blocked recovery, clear the file picker, select **Timeout** under **Simulated insurer response**, and start a new scenario. Check that blocked state hides downloads. Select **Retry insurer lookup** to retry through the normal mock policy routes.

## Browser acceptance

With both services running and real Tesseract available, run `npm run test:browser` in `frontend`. The Playwright harness uses installed Microsoft Edge by default. Set `DUCO_BROWSER_CHANNEL=chrome` for Chrome, `DUCO_BROWSER_PATH` for an alternate executable, or `DUCO_TEST_ORIGIN` for a custom dashboard URL. It saves downloaded PDFs and browser screenshots to a temporary directory and prints that location.
