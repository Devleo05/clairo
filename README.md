# duco-agent-ai-assessment

DuCO-Agent (Dual-Coverage Coordination-of-Benefits Agent) is an agentic, multi-modal AI system that helps people with dual health insurance coverage determine primary vs. secondary payer order, compute deterministic out-of-pocket costs, and generate insurer-specific pre-authorization letters.

## Repository Structure

- `context.md` - Index to the five-part project requirements and rules (`context-part-01.md` through `context-part-05.md`).
- `rules.md` - Revised work, branch/PR cadence, and test-gate rules.
- `sequence.md` - Nine ordered implementation prompts with verification steps after each prompt.
- `implementation-status.md` - Verified implementation status.
- `backend/` - Python / FastAPI backend, agent orchestration, and deterministic calculation modules.
- `frontend/` - Next.js / React / TypeScript frontend.
- `mock_data/` - Synthetic inputs, fictional insurer policy configs, and expected outputs.

## Running Locally

1. **Backend** (from the repository root):
   ```bash
   ./backend/venv/bin/uvicorn backend.main:app --reload --port 8000
   ```
2. **Frontend**:
   ```bash
   cd frontend && npm run dev
   ```
   Open `http://localhost:3000`.
