"""Azure Speech opt-in contract and synthetic-only routing."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
import wave

from fastapi.testclient import TestClient
import httpx

from backend.api.cases import _CASES
from backend.main import app
from backend.services.azure_speech import AzureSpeechProvider, is_bundled_demo
from backend.services.outputs import SynthesizedAudio, build_audio_briefing_response


def _wav() -> bytes:
    output = BytesIO()
    with wave.open(output, "wb") as file:
        file.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
        file.writeframes(b"\x20\x01\x80\xfe" * 6500)
    return output.getvalue()


def test_azure_requests_exact_supported_voice_and_escapes_live_briefing():
    encoded = _wav()
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(200, content=encoded)

    real_client = httpx.Client

    def client(**kwargs):
        assert kwargs["follow_redirects"] is False and kwargs["trust_env"] is False
        return real_client(transport=httpx.MockTransport(respond), **kwargs)

    for voice in ("en-IN-NeerjaNeural", "en-IN-PrabhatNeural"):
        with patch("backend.services.azure_speech.httpx.Client", side_effect=client):
            result = AzureSpeechProvider("centralindia", "unit-test-only", voice).synthesize(
                "Hello & welcome. Aarav's surgery bill is ₹4,50,000."
            )
        request = requests[-1]
        text = request.content.decode()
        assert str(request.url) == "https://centralindia.tts.speech.microsoft.com/cognitiveservices/v1"
        assert request.headers["X-Microsoft-OutputFormat"] == "riff-24khz-16bit-mono-pcm"
        assert request.headers["Ocp-Apim-Subscription-Key"] == "unit-test-only"
        assert f'name="{voice}"' in text and "Hello &amp; welcome" in text
        assert "four lakh fifty thousand rupees" in text and '<break time="380ms"/>' in text
        assert ('style="empathetic"' in text) is ("Neerja" in voice)
        assert (result.provider, result.voice_id, result.content) == ("Azure Speech", voice, encoded)


def test_azure_without_credentials_explicitly_reports_local_fallback():
    class LocalSpeech:
        def synthesize(self, transcript):
            return SynthesizedAudio(_wav(), "audio/wav", "wav", "Windows Speech", "Offline test voice", "offline-test")

    with patch("backend.services.azure_speech.httpx.Client") as network:
        data = build_audio_briefing_response(
            {}, {}, provider=AzureSpeechProvider("centralindia", ""), fallback_provider=LocalSpeech(),
        )
    network.assert_not_called()
    assert data["audio_provider"] == "Windows Speech" and data["audio_voice_id"] == "offline-test"
    assert data["audio_fallback"] is True and "AZURE_SPEECH_KEY" in data["audio_fallback_reason"]


def test_neural_speech_is_blocked_for_non_fixture_uploads():
    root = Path(__file__).resolve().parents[2] / "mock_data" / "inputs"
    documents = [{"source_filename": file.name, "sha256": sha256(file.read_bytes()).hexdigest()}
                 for file in root.iterdir() if file.is_file() and file.name in {
                     "aarav_mri_report.pdf", "priya_pt_invoice.png", "surgeon_estimate.jpg", "user_query.txt"
                 }]
    assert is_bundled_demo([]) and is_bundled_demo(documents)
    assert not is_bundled_demo(documents[:-1])
    documents[0]["sha256"] = "modified"
    assert not is_bundled_demo(documents)

    client = TestClient(app)
    url = f"/api/cases/{client.post('/api/cases', json={}).json()['case_id']}"
    provider = AzureSpeechProvider("centralindia", "unit-test-only")
    try:
        assert client.post(f"{url}/documents", files={"files": ("user_query.txt", b"Please review the plans.")}).status_code == 201
        assert client.post(f"{url}/run").json()["status"] == "completed"
        with patch.object(app.state, "tts_provider", provider, create=True),                 patch("backend.services.azure_speech.httpx.Client") as network:
            result = client.get(f"{url}/audio").json()
        network.assert_not_called()
        assert result["audio_available"] is False
        assert "restricted" in result["audio_reason"]
    finally:
        del _CASES[url.rsplit("/", 1)[-1]]


def test_bundled_demo_accepts_both_lf_and_crlf_transcript_hashes():
    root = Path(__file__).resolve().parents[2] / "mock_data" / "inputs"
    base_docs = [
        {"source_filename": name, "sha256": sha256((root / name).read_bytes()).hexdigest()}
        for name in ("aarav_mri_report.pdf", "priya_pt_invoice.png", "surgeon_estimate.jpg")
    ]
    raw_query = (root / "user_query.txt").read_bytes()
    lf_bytes = raw_query.replace(b"\r\n", b"\n")
    crlf_bytes = lf_bytes.replace(b"\n", b"\r\n")

    lf_docs = [*base_docs, {"source_filename": "user_query.txt", "sha256": sha256(lf_bytes).hexdigest()}]
    crlf_docs = [*base_docs, {"source_filename": "user_query.txt", "sha256": sha256(crlf_bytes).hexdigest()}]
    assert is_bundled_demo(lf_docs)
    assert is_bundled_demo(crlf_docs)

    # Duplicate user_query.txt (LF + CRLF) cannot substitute for a missing fixture.
    duplicate_query = [
        *base_docs[:2],
        {"source_filename": "user_query.txt", "sha256": sha256(lf_bytes).hexdigest()},
        {"source_filename": "user_query.txt", "sha256": sha256(crlf_bytes).hexdigest()},
    ]
    assert not is_bundled_demo(duplicate_query)
    tampered = [*base_docs, {"source_filename": "user_query.txt", "sha256": sha256(lf_bytes + b" ").hexdigest()}]
    assert not is_bundled_demo(tampered)
