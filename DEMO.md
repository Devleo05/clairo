# DuCO-Agent demo

Use the synthetic assessment fixtures in `mock_data/inputs`. The dashboard and reports use fictional insurer configurations. For the step-by-step Windows walkthrough, see [TESTSTEPS.md](TESTSTEPS.md).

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
4. After completion, open **View values as a table** and download the consolidated report and both insurers' draft PDFs. A separate mock submission action changes only mock request status. Select **Generate Patient Briefing** to read the transcript or play the locally synthesized briefing.
5. To verify blocked recovery, clear the file picker, open **Demo controls** and select **Timeout** under **Simulated insurer response**, and start a new scenario. Check that blocked state hides downloads. Select **Retry insurer lookup** to retry through the normal mock policy routes.

## Browser acceptance

With both services running and real Tesseract available, run `npm run test:browser` in `frontend`. The Playwright harness uses installed Microsoft Edge by default. Set `DUCO_BROWSER_CHANNEL=chrome` for Chrome, `DUCO_BROWSER_PATH` for an alternate executable, or `DUCO_TEST_ORIGIN` for a custom dashboard URL. It saves downloaded PDFs and browser screenshots to a temporary directory and prints that location.

## Playable briefing on Windows

Set `$env:DUCO_TTS = "windows"` in the API terminal before starting the backend. Windows PowerShell and an enabled desktop English speech voice must be available to the backend process. The provider prefers Indian English, choosing a natural or neural voice if Windows exposes one through System.Speech. Check the player for the voice actually selected by the synthesis process. If no Indian English voice is available, it uses another installed English voice. It produces PCM WAV locally with no API key or network request. Voices listed only in Windows Narrator may be unavailable to System.Speech. If synthesis is disabled, missing or fails, the dashboard still shows the transcript.

Chrome and Edge play the generated WAV with standard HTML audio. Browser voice availability does not affect this setup. Playback requires a user action and an enabled audio output. Use the labelled icon controls to play, pause, replay, adjust volume, or download the WAV. The timeline supports seeking. Open **Transcript** to read the text. Authorization changes and new runs clear the previous briefing.

Run `npm run test:briefing` with speech enabled and the dashboard running. The harness verifies non-silent decoded audio in the browser plus the playback controls. Use `DUCO_BROWSER_CHANNEL=chrome` to repeat in Chrome, or `DUCO_EXPECT_AUDIO=0` against a transcript-only backend. Set `DUCO_VERIFY_WINDOWS_TTS=1` when running backend checks to exercise the real Windows voice.

For the complete four-input browser run with speech on the same reviewed case, set `$env:DUCO_VERIFY_BROWSER_AUDIO = "1"` before `npm run test:browser`. Use the separate briefing test for pause, replay and transcript fallback.

Set `DUCO_BROWSER_THEME=light` or `DUCO_BROWSER_THEME=dark` to check theme initialization, ripple origin, keyboard interaction, preference persistence and the complete workflow in that theme.

## Optional neural voice for the synthetic demo

Azure Speech REST supports Indian English `en-IN-NeerjaNeural` (preferred; uses its empathetic style) and `en-IN-PrabhatNeural`. This option requires internet access and the key and region from your own Azure Speech resource. Use the exact four tracked synthetic inputs or the built-in Sen case. Only the validated briefing text goes to Azure; uploads are never sent. Other uploads are routed to the offline fallback.

In the PowerShell terminal that starts the backend, run:

```powershell
$env:DUCO_TTS = "azure"
$env:AZURE_SPEECH_REGION = "centralindia"  # Replace with your Speech resource's region identifier
$env:DUCO_TTS_VOICE = "en-IN-NeerjaNeural" # Or en-IN-PrabhatNeural
$secret = Read-Host "Azure Speech resource key" -AsSecureString
$env:AZURE_SPEECH_KEY = [System.Net.NetworkCredential]::new("", $secret).Password
Remove-Variable secret
```

Restart the backend from that terminal, then select **Generate Patient Briefing** again. Check the **Voice** label for **Azure Speech** and the exact neural identifier. **Offline fallback** means Azure did not generate that clip; the player explains why. The fallback prefers PowerShell 7 when available, then tries Windows PowerShell 5.1. Their installed voice lists can differ. Set `DUCO_TTS=windows` to explicitly use only offline Windows audio. Without a functioning engine, open **Transcript**.

[Microsoft Speech REST API](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/rest-text-to-speech) · [Supported voices](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/language-support)
