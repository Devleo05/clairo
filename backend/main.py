import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.audio_voices import router as audio_router
from backend.api.cases import router as cases_router
from backend.api.mock_insurers import router as mock_insurers_router
from backend.services.azure_speech import AzureSpeechProvider, DEFAULT_VOICE
from backend.services.local_speech import WindowsSpeechProvider
from backend.services.macos_speech import MacOSSpeechProvider

app = FastAPI(
    title="DuCO-Agent API",
    description="Agentic Multi-Modal Insurance Coordination System",
    version="1.0.0"
)

speech_mode = os.getenv("DUCO_TTS")
if speech_mode == "windows":
    app.state.tts_provider = WindowsSpeechProvider()
elif speech_mode == "macos":
    app.state.tts_provider = MacOSSpeechProvider()
elif speech_mode == "azure":
    app.state.tts_provider = AzureSpeechProvider(
        region=os.getenv("AZURE_SPEECH_REGION", ""),
        key=os.getenv("AZURE_SPEECH_KEY", ""),
        voice=os.getenv("DUCO_TTS_VOICE", DEFAULT_VOICE),
    )
    app.state.tts_fallback = WindowsSpeechProvider()

cors_origins = [
    origin.strip().rstrip("/")
    for origin in os.getenv(
        "DUCO_DASHBOARD_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
    ).split(",")
    if origin.strip()
]
cors_origin_regex = os.getenv("DUCO_DASHBOARD_ORIGIN_REGEX", "").strip() or None

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_origin_regex=cors_origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(mock_insurers_router)
app.include_router(cases_router)
app.include_router(audio_router)

@app.get("/")
def root():
    return {
        "message": "DuCO-Agent backend is running",
        "status": "healthy"
    }

@app.get("/health")
def health():
    return {"status": "ok"}