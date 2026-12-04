# DuCO-Agent architecture

- **Dashboard** · Next.js, React and TypeScript. Uploads the four inputs, shows extraction and checkpoint evidence, renders backend financial summaries and provides reports, letter downloads and audio controls.
- **API and state** · FastAPI and Pydantic. Validates uploads and case mutations. A new evidence snapshot invalidates prior review and outputs. The API releases the financial summary, report, letter APIs and speech only for a completed validated run.
- **Intake** · PyMuPDF reads searchable PDFs and rasterizes scanned pages. Tesseract reads images and scanned pages, with changed preprocessing on retry and multiple amount observations. Deterministic parsers extract supported clinical fields and label unknown or inferred values.
- **Orchestration** · The Sen workflow starts from a fixed domain plan. Transcript intents affect whether it drafts pre-authorizations. Extraction results route to review or replacement, transient insurer reads retry once, and conflicts or failing invariants block release. The dashboard and report expose decisions and tool outcomes.
- **Insurer tools** · Typed in-process HTTP calls exercise the two mock FastAPI insurers. Policy configuration and API responses determine payer roles, eligibility, benefits, CPT-specific pre-authorization requirements and mock statuses.
- **Financial engine** · Calculates and reconciles integer paise per payer and line. The Sen case is read-only. The separate synthetic ledger tests atomic posting, idempotency, independent policy-period balances and rollover. See [PLAN.md](PLAN.md) for the approved fictional assumptions.
- **Outputs** · ReportLab generates the case PDF and both draft letters. Windows System.Speech generates local WAV on request when enabled. Playback and the transcript depend on the same released snapshot.

Development uses sequential feature branches and reviewed PRs. See [rules.md](rules.md), [sequence.md](sequence.md) and [PLAN.md](PLAN.md).
