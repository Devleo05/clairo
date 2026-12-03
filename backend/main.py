from fastapi import FastAPI

app = FastAPI(
    title="DuCO-Agent API",
    description="Agentic Multi-Modal Insurance Coordination System",
    version="1.0.0"
)

@app.get("/")
def root():
    return {
        "message": "DuCO-Agent backend is running",
        "status": "healthy"
    }

@app.get("/health")
def health():
    return {"status": "ok"}