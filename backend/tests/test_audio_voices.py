"""Voice discovery, preview safety and exact-voice synthesis."""
import os
from unittest import SkipTest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.api.cases import _CASES
from backend.main import app
from backend.services.azure_speech import AzureSpeechProvider
from backend.services.local_speech import WindowsSpeechProvider, installed_windows_voices
from backend.services.outputs import SynthesizedAudio
from backend.tests.test_azure_speech import _wav


def test_catalog_and_preview_advertise_installed_and_configured_voices_only():
    windows = ({"id": "heera-unit", "name": "Heera unit", "locale": "en-IN", "gender": "Female"},)
    calls = []

    def synthesize(provider, transcript):
        calls.append((provider.voice_id, transcript))
        return SynthesizedAudio(_wav(), "audio/wav", "wav", "Windows Speech", "Heera unit", provider.voice_id)

    client = TestClient(app)
    with patch.object(app.state, "tts_provider", WindowsSpeechProvider(), create=True), \
            patch("backend.api.audio_voices.installed_windows_voices", return_value=windows), \
            patch.object(WindowsSpeechProvider, "synthesize", synthesize):
        data = client.get("/api/audio/voices").json()
        assert data["default_voice"] == "windows:heera-unit"
        assert [voice["id"] for voice in data["voices"] if voice["available"]] == ["windows:heera-unit"]
        assert "setup_required" == data["azure_status"]
        preview = client.post("/api/audio/preview", json={"voice": "windows:heera-unit", "text": "Ignored"})
        assert preview.status_code == 200 and preview.json()["audio_voice_id"] == "heera-unit"
        assert calls == [("heera-unit",
                          "Hello, Aarav and Priya. I am your healthcare assistant. "
                          "Your estimated out-of-pocket expense is twenty-nine thousand four hundred rupees.")]
        assert client.post("/api/audio/preview", json={"voice": "azure:en-IN-NeerjaNeural"}).status_code == 503

    azure = AzureSpeechProvider("centralindia", "unit-test-only")
    azure_voices = ({"id": "en-IN-PrabhatNeural", "name": "Prabhat", "locale": "en-IN", "gender": "Male"},)
    with patch.object(app.state, "tts_provider", azure, create=True), \
            patch.object(AzureSpeechProvider, "discover", return_value=azure_voices):
        data = client.get("/api/audio/voices").json()
        assert data["azure_status"] == "available"
        assert [voice["id"] for voice in data["voices"] if voice["kind"] == "neural"] == ["azure:en-IN-PrabhatNeural"]


def test_explicit_unavailable_briefing_voice_never_substitutes_another():
    client = TestClient(app)
    id = client.post("/api/cases", json={}).json()["case_id"]
    try:
        assert client.post(f"/api/cases/{id}/run").json()["status"] == "completed"
        with patch.object(app.state, "tts_fallback", WindowsSpeechProvider(), create=True), \
                patch.object(WindowsSpeechProvider, "synthesize") as offline:
            briefing = client.get(f"/api/cases/{id}/audio", params={"voice": "windows:not-installed"}).json()
        offline.assert_not_called()
        assert briefing["audio_available"] is False
        assert "selected voice is unavailable" in briefing["audio_reason"]
        assert "₹98,000" in briefing["transcript"]
        assert "₹0" in briefing["transcript"]
    finally:
        del _CASES[id]


def test_installed_indian_voices_synthesize_distinct_previews_and_briefings():
    if os.getenv("DUCO_VERIFY_WINDOWS_TTS") != "1":
        raise SkipTest("Set DUCO_VERIFY_WINDOWS_TTS=1 on a Windows host with installed voices")
    voices = [voice for voice in installed_windows_voices() if voice["locale"] == "en-IN"]
    if len(voices) < 2:
        raise SkipTest("The Windows comparison needs two installed Indian English voices")
    client = TestClient(app)
    id = client.post("/api/cases", json={}).json()["case_id"]
    try:
        assert client.post(f"/api/cases/{id}/run").json()["status"] == "completed"
        clips = []
        with patch.object(app.state, "tts_provider", WindowsSpeechProvider(), create=True):
            for voice in voices[:2]:
                key = "windows:" + voice["id"]
                preview = client.post("/api/audio/preview", json={"voice": key}).json()
                full = client.get(f"/api/cases/{id}/audio", params={"voice": key}).json()
                assert preview["audio_voice_id"] == full["audio_voice_id"] == voice["id"]
                assert full["audio_voice"] == voice["name"] and not full["audio_fallback"]
                assert preview["audio_data"] != full["audio_data"]
                assert "₹98,000" in full["transcript"]
                assert "₹0" in full["transcript"]
                clips.append((preview["audio_data"], full["audio_data"]))
        assert clips[0][0] != clips[1][0] and clips[0][1] != clips[1][1]
    finally:
        del _CASES[id]
