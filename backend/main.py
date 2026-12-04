import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.cases import router as cases_router
from backend.api.mock_insurers import router as mock_insurers_router

app = FastAPI(
    title="DuCO-Agent API",
    description="Agentic Multi-Modal Insurance Coordination System",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv(
        "DUCO_DASHBOARD_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
    ).split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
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