"""Voice choices and fixed-sample previews for patient briefings."""
from base64 import b64encode
from dataclasses import replace

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from backend.services.azure_speech import AzureSpeechProvider, DEFAULT_VOICE
from backend.services.local_speech import WindowsSpeechProvider, installed_windows_voices
from backend.services.macos_speech import MacOSSpeechProvider, installed_macos_voices
from backend.services.outputs import SpeechUnavailable, TextToSpeechProvider


router = APIRouter(prefix="/api/audio", tags=["audio"])
_PREVIEW_TEXT = (
    "Hello, Aarav and Priya. I am your healthcare assistant. "
    "Your estimated out-of-pocket expense is twenty-nine thousand four hundred rupees."
)
# These are advertised as unavailable until the configured Azure resource confirms them.
_NEURAL_SETUP = (
    {"id": DEFAULT_VOICE, "name": "Neerja Neural", "locale": "en-IN", "gender": "Female"},
    {"id": "en-IN-PrabhatNeural", "name": "Prabhat Neural", "locale": "en-IN", "gender": "Male"},
)


class PreviewRequest(BaseModel):
    voice: str = Field(min_length=1, max_length=150)


def _offline_voices(request: Request) -> tuple[dict, ...]:
    if any(isinstance(getattr(request.app.state, key, None), WindowsSpeechProvider)
           for key in ("tts_provider", "tts_fallback")):
        return installed_windows_voices()
    return ()


def _macos_voices(request: Request) -> tuple[dict, ...]:
    if any(isinstance(getattr(request.app.state, key, None), MacOSSpeechProvider)
           for key in ("tts_provider", "tts_fallback")):
        return installed_macos_voices()
    return ()


def selected_voice(request: Request, selection: str) -> TextToSpeechProvider:
    kind, _, voice_id = selection.partition(":")
    primary = getattr(request.app.state, "tts_provider", None)
    if kind == "windows" and any(voice["id"] == voice_id for voice in _offline_voices(request)):
        return WindowsSpeechProvider(voice_id)
    if kind == "macos" and any(voice["id"] == voice_id for voice in _macos_voices(request)):
        return MacOSSpeechProvider(voice_id)
    if kind == "azure" and isinstance(primary, AzureSpeechProvider):
        if any(voice["id"] == voice_id for voice in primary.discover()):
            return replace(primary, voice=voice_id)
    raise SpeechUnavailable("The selected voice is unavailable. Choose another voice to generate audio.")


@router.get("/voices")
def voices(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    windows = [{**voice, "id": f'windows:{voice["id"]}', "kind": "offline", "available": True}
               for voice in _offline_voices(request)]
    macos = [{**voice, "id": f'macos:{voice["id"]}', "kind": "offline", "available": True}
             for voice in _macos_voices(request)]
    offline = windows + macos
    primary = getattr(request.app.state, "tts_provider", None)
    azure = []
    azure_status = "setup_required"
    if isinstance(primary, AzureSpeechProvider) and primary.configured:
        try:
            azure = [{**voice, "id": f'azure:{voice["id"]}', "kind": "neural", "available": True}
                     for voice in primary.discover()]
            azure_status = "available" if azure else "unavailable"
        except SpeechUnavailable:
            azure_status = "unavailable"
    if not azure:
        azure = [{**voice, "id": f'azure:{voice["id"]}', "kind": "neural", "available": False}
                 for voice in _NEURAL_SETUP]
    default_id = offline[0]["id"] if offline else (azure[0]["id"] if azure_status == "available" else None)
    if not offline and azure_status == "available" and isinstance(primary, AzureSpeechProvider):
        configured_id = f"azure:{primary.voice}"
        if any(voice["id"] == configured_id for voice in azure):
            default_id = configured_id
    return {"voices": offline + azure, "default_voice": default_id, "azure_status": azure_status}


@router.post("/preview")
def preview(payload: PreviewRequest, request: Request, response: Response):
    try:
        audio = selected_voice(request, payload.voice).synthesize(_PREVIEW_TEXT)
    except SpeechUnavailable as exc:
        # Provider settings and credentials belong in documentation, not the primary UI.
        raise HTTPException(status_code=503, detail="Could not preview that voice. Choose another available voice.") from exc
    response.headers["Cache-Control"] = "no-store"
    return {
        "audio_data": b64encode(audio.content).decode("ascii"), "audio_mime_type": audio.mime_type,
        "audio_provider": audio.provider, "audio_voice": audio.voice, "audio_voice_id": audio.voice_id,
    }
