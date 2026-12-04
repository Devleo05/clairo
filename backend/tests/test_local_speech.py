"""Briefing speech conversion, provider fallback and snapshot safety."""
from array import array
from io import BytesIO
import os
from unittest import SkipTest
from unittest.mock import patch
import wave

from fastapi.testclient import TestClient

from backend.api.cases import _CASES
from backend.main import app
from backend.services.local_speech import WindowsSpeechProvider, speech_sections, spoken_text
from backend.services.outputs import SynthesizedAudio, build_audio_briefing_response


def test_spoken_inr_uses_indian_units_paise_and_insurer_names():
    assert spoken_text("Insurer2 pays ₹3,52,000. Insurer1 pays ₹68,600. ₹1.01 remains.") == (
        "Insurer Two pays three lakh fifty two thousand rupees. Insurer One pays sixty eight "
        "thousand six hundred rupees. one rupee and one paisa remains."
    )
    assert spoken_text("₹0, ₹1,00,00,000.05 and ICD-10") == (
        "zero rupees, one crore rupees and five paise and I C D ten"
    )


def test_spoken_briefing_uses_topic_pauses_without_splitting_amounts():
    spoken = speech_sections(
        "Hello. Aarav's surgery bill is ₹4,50,000. For Priya, the bill is ₹1.05. "
        "Household billed expenses total ₹4,50,001.05. Next, review the report."
    )
    assert spoken.splitlines() == [
        "Hello.",
        "Aarav's surgery bill is four lakh fifty thousand rupees.",
        "For Priya, the bill is one rupee and five paise.",
        "Household billed expenses total four lakh fifty thousand one rupees and five paise.",
        "Next, review the report.",
    ]


def test_local_speech_timeout_and_invalid_output_keep_transcript():
    class BrokenProvider:
        def synthesize(self, transcript):
            raise TimeoutError("test-only engine trace")

    class InvalidProvider:
        def synthesize(self, transcript):
            return SynthesizedAudio(b"", "audio/wav", "wav")

    for provider in (BrokenProvider(), InvalidProvider()):
        result = build_audio_briefing_response({"status": "cannot_determine"}, {}, provider)
        assert result["transcript_available"] and "cannot be determined" in result["transcript"]
        assert result["audio_available"] is False and result["audio_data"] is None
        assert "test-only engine trace" not in result["audio_reason"]


def test_audio_gate_rejects_unreleased_and_mid_synthesis_case_changes():
    client = TestClient(app)
    case_id = client.post("/api/cases", json={}).json()["case_id"]
    url = f"/api/cases/{case_id}"

    class UpdatingProvider:
        calls = 0

        def synthesize(self, transcript):
            self.calls += 1
            updated = client.post(f"{url}/documents", files={"files": ("user_query.txt", b"Which plan pays first?")})
            assert updated.status_code == 201
            return SynthesizedAudio(b"test only", "audio/wav", "wav")

    provider = UpdatingProvider()
    try:
        with patch.object(app.state, "tts_provider", provider, create=True):
            assert client.get(f"{url}/audio").status_code == 400
            assert client.post(f"{url}/run?insurer_scenario=timeout").json()["status"] == "blocked"
            assert client.get(f"{url}/audio").status_code == 400
            assert provider.calls == 0
            assert client.post(f"{url}/run").json()["status"] == "completed"
            assert client.get(f"{url}/audio").status_code == 409
            assert provider.calls == 1
            assert client.get(f"{url}/audio").status_code == 400
    finally:
        del _CASES[case_id]


def test_released_briefing_narrates_current_policy_order_status_and_unknown_totals():
    client = TestClient(app)
    case_id = client.post("/api/cases", json={}).json()["case_id"]
    url = f"/api/cases/{case_id}"
    try:
        assert client.post(f"{url}/run").json()["status"] == "completed"
        assert client.post(f"{url}/preauthorizations/Insurer2", json={"scenario": "clarification_required"}).status_code == 202
        response = client.get(f"{url}/audio")
        assert response.headers["cache-control"] == "no-store"
        transcript = response.json()["transcript"]
        for phrase in (
            "Insurer2 is Aarav's primary insurer", "Insurer1 is Aarav's secondary insurer",
            "Insurer1 is Priya's primary insurer", "Insurer2 is Priya's secondary insurer",
            "₹3,52,000", "₹68,600", "₹29,400",
            "Priya's out-of-pocket cost cannot be determined", "Household out-of-pocket cost cannot be determined",
            "Insurer2: clarification required", "address its requested changes",
            "do not guarantee payment", "looks at the bill first", "reviews what is left",
            "a written diagnosis from the clinic",
        ):
            assert phrase in transcript
    finally:
        del _CASES[case_id]


def test_real_windows_speech_returns_non_silent_pcm_wav_when_enabled():
    if os.getenv("DUCO_VERIFY_WINDOWS_TTS") != "1":
        raise SkipTest("Set DUCO_VERIFY_WINDOWS_TTS=1 on a Windows host with an installed English voice")
    result = WindowsSpeechProvider().synthesize("Insurer One pays three lakh rupees.")
    with wave.open(BytesIO(result.content), "rb") as audio:
        assert audio.getsampwidth() == 2
        assert audio.getnframes() > audio.getframerate()
        samples = array("h", audio.readframes(audio.getnframes()))
    assert max(map(abs, samples)) > 100
    assert result.mime_type == "audio/wav"
