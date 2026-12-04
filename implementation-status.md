# Verified implementation status

Baseline `5476a9a` contains merged milestones A–E (PRs #32–36). Milestone F is on `chore/final-readiness` for candidate review.

| Area | Observed status |
|---|---|
| Intake and human review | Real OCR on both images and scanned-PDF fallback. All four tracked inputs exercised in browser. Conflicting amounts require review. Upload replacement revokes earlier checkpoints and artifacts. |
| Agentic mock insurer workflow | Typed calls to both fictional insurers. Transient retry, blocked conflict handling, review/resume, response-backed mock pre-auth and output gating verified. |
| Calculation and rollover | The Sen financial oracle reconciles in integer paise. The separate synthetic ledger verifies period rollover, role swaps, atomic posting and duplicate protection. |
| Dashboard, letters, report and speech | Chrome and Edge verified desktop/mobile layouts, both insurer PDFs, the case report, review, non-silent WAV and playback controls. |
| Regression and setup | The baseline passed all 69 checks twice. The candidate passed all 71 checks twice with real Tesseract and Windows speech. Clean-install dependency and frontend gates are recorded in [PLAN.md](PLAN.md). |
| Submission gate | Repository privacy and PR history verified. External evaluator access remains unverified while the repository has a pending invitation. |

See [PLAN.md](PLAN.md) for final assignment traceability and [remaining-gaps.md](remaining-gaps.md) for the boundaries of the assessment demo.
