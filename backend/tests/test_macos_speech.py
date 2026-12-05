"""Unit tests for the offline macOS speech provider (`DUCO_TTS=macos`)."""

from __future__ import annotations

from io import BytesIO
import os
from pathlib import Path
import subprocess
import sys
from unittest import SkipTest
from unittest.mock import patch
import wave

from fastapi.testclient import TestClient

from backend.main import app
from backend.services.macos_speech import MacOSSpeechProvider, installed_macos_voices
from backend.services.outputs import SpeechUnavailable, build_audio_briefing_response


_SAMPLE_SAY_OUTPUT = (
    "Albert              en_US    # Hello! My name is Albert.\n"
    "Daniel              en_GB    # Hi my name is Daniel\n"
    "Rishi               en_IN    # Hi my name is Rishi\n"
    "Samantha            en_US    # Hi my name is Samantha\n"
    "Veena               en_IN    # Hello! My name is Veena.\n"
    "Amelie              fr_CA    # Bonjour\n"
)


def _wav_bytes() -> bytes:
    buf = BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setparams((1, 2, 22050, 0, "NONE", "not compressed"))
        wav.writeframes(b"\x10\x02\xf0\xfd" * 4000)
    return buf.getvalue()


def test_macos_voice_discovery_prefers_indian_english_and_filters_non_english():
    completed = subprocess.CompletedProcess(["say", "-v", "?"], 0, stdout=_SAMPLE_SAY_OUTPUT, stderr="")
    with patch.object(sys, "platform", "darwin"), \
         patch("backend.services.macos_speech.shutil.which", side_effect=lambda name: f"/usr/bin/{name}"), \
         patch("backend.services.macos_speech.subprocess.run", return_value=completed):
        voices = installed_macos_voices()

    ids = [voice["id"] for voice in voices]
    assert ids[:2] == ["Rishi", "Veena"]
    assert "Daniel" in ids and "Samantha" in ids
    assert "Amelie" not in ids
    assert voices[0]["locale"] == "en-IN" and voices[0]["gender"] == "Male"
    assert voices[1]["locale"] == "en-IN" and voices[1]["gender"] == "Female"


def test_macos_speech_synthesizes_pcm_wav_and_cleans_up_temp_files():
    wav_payload = _wav_bytes()
    created_dirs: list[Path] = []

    def fake_run(args, **kwargs):
        assert kwargs.get("shell") in (None, False)
        if args[0].endswith("say") and args[1] == "-v" and args[2] == "?":
            return subprocess.CompletedProcess(args, 0, stdout=_SAMPLE_SAY_OUTPUT, stderr="")
        if args[0].endswith("say"):
            aiff_path = Path(args[args.index("-o") + 1])
            created_dirs.append(aiff_path.parent)
            aiff_path.write_bytes(b"FORMfakeaiff")
            assert "four lakh fifty thousand rupees" in args[-1]
            return subprocess.CompletedProcess(args, 0, stdout=b"", stderr=b"")
        if args[0].endswith("afconvert"):
            wav_path = Path(args[-1])
            wav_path.write_bytes(wav_payload)
            return subprocess.CompletedProcess(args, 0, stdout=b"", stderr=b"")
        raise AssertionError(f"Unexpected command: {args}")

    with patch.object(sys, "platform", "darwin"), \
         patch("backend.services.macos_speech.shutil.which", side_effect=lambda name: f"/usr/bin/{name}"), \
         patch("backend.services.macos_speech.subprocess.run", side_effect=fake_run):
        audio = MacOSSpeechProvider("Rishi").synthesize("Aarav's surgery bill is ₹4,50,000.")

    assert audio.provider == "macOS Speech"
    assert audio.voice == "Rishi" and audio.voice_id == "Rishi"
    assert audio.mime_type == "audio/wav" and audio.file_extension == "wav"
    assert audio.content == wav_payload
    assert created_dirs and not created_dirs[0].exists()


def test_macos_speech_timeout_and_unavailable_voice_keep_transcript_without_substitution():
    completed = subprocess.CompletedProcess(["say", "-v", "?"], 0, stdout=_SAMPLE_SAY_OUTPUT, stderr="")

    with patch.object(sys, "platform", "darwin"), \
         patch("backend.services.macos_speech.shutil.which", side_effect=lambda name: f"/usr/bin/{name}"), \
         patch("backend.services.macos_speech.subprocess.run", return_value=completed):
        try:
            MacOSSpeechProvider("NonExistentVoice").synthesize("Hello Aarav.")
        except SpeechUnavailable as exc:
            assert "unavailable" in str(exc).lower()
        else:
            raise AssertionError("Expected SpeechUnavailable for unknown voice")

    def timeout_on_say(args, **kwargs):
        if args[1] == "-v" and args[2] == "?":
            return completed
        raise subprocess.TimeoutExpired(args, timeout=20)

    with patch.object(sys, "platform", "darwin"), \
         patch("backend.services.macos_speech.shutil.which", side_effect=lambda name: f"/usr/bin/{name}"), \
         patch("backend.services.macos_speech.subprocess.run", side_effect=timeout_on_say):
        res = build_audio_briefing_response(
            {"status": "estimated", "billed_paise": 45000000, "patient_responsibility_paise": 2940000},
            {"status": "cannot_determine", "billed_paise": 3000000, "missing_fields": ["icd10"]},
            provider=MacOSSpeechProvider("Rishi"),
        )
    assert res["audio_available"] is False
    assert res["transcript_available"] is True
    assert "transcript is available" in res["audio_reason"].lower()


def test_audio_voices_endpoint_advertises_macos_voices_and_rejects_unavailable():
    completed = subprocess.CompletedProcess(["say", "-v", "?"], 0, stdout=_SAMPLE_SAY_OUTPUT, stderr="")
    client = TestClient(app)
    with patch.object(app.state, "tts_provider", MacOSSpeechProvider(), create=True), \
         patch.object(sys, "platform", "darwin"), \
         patch("backend.services.macos_speech.shutil.which", side_effect=lambda name: f"/usr/bin/{name}"), \
         patch("backend.services.macos_speech.subprocess.run", return_value=completed):
        catalog = client.get("/api/audio/voices").json()
        assert catalog["default_voice"] == "macos:Rishi"
        assert any(v["id"] == "macos:Veena" and v["available"] is True for v in catalog["voices"])
        bad = client.post("/api/audio/preview", json={"voice": "macos:NotInstalled"})
        assert bad.status_code == 503


def test_real_macos_speech_returns_non_silent_pcm_wav_when_enabled():
    if os.environ.get("DUCO_VERIFY_MACOS_TTS") != "1" or sys.platform != "darwin":
        raise SkipTest("Set DUCO_VERIFY_MACOS_TTS=1 on a macOS host with `say` and `afconvert`")
    voices = installed_macos_voices()
    assert voices, "Expected at least one supported macOS English voice"
    audio = MacOSSpeechProvider(voices[0]["id"]).synthesize(
        "Hello Aarav and Priya. Your estimated out-of-pocket cost is ₹29,400."
    )
    assert audio.mime_type == "audio/wav"
    assert audio.content.startswith(b"RIFF") and audio.content[8:12] == b"WAVE"
    with wave.open(BytesIO(audio.content), "rb") as pcm:
        assert pcm.getsampwidth() == 2 and pcm.getnframes() > 0
