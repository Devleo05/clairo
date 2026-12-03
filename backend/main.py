from fastapi import FastAPI

from backend.api.cases import router as cases_router
from backend.api.mock_insurers import router as mock_insurers_router

app = FastAPI(
    title="DuCO-Agent API",
    description="Agentic Multi-Modal Insurance Coordination System",
    version="1.0.0"
)

app.include_router(mock_insurers_router)
app.include_router(cases_router)

@app.get("/")
def root():
    return {
        "message": "DuCO-Agent backend is running",
        "status": "healthy"
    }

@app.get("/health")
def health():
    return {"status": "ok"}