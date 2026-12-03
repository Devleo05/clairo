# duco-agent-ai-assessment

DuCO-Agent (Dual-Coverage Coordination-of-Benefits Agent) is an agentic, multi-modal AI system that helps people with dual health insurance coverage determine primary vs. secondary payer order, compute deterministic out-of-pocket costs, and generate insurer-specific pre-authorization letters.

## Repository Structure

- `context.md` - Single source of truth for requirements, architecture, and rules.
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
