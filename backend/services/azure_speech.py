"""Opt-in Microsoft Azure Speech REST synthesis for the bundled demo only."""

from dataclasses import dataclass, field
from html import escape
from io import BytesIO
import re
import wave

import httpx

from backend.services.local_speech import speech_sections
from backend.services.outputs import SpeechUnavailable, SynthesizedAudio


DEFAULT_VOICE = "en-IN-NeerjaNeural"
_ALLOWED_VOICES = {DEFAULT_VOICE, "en-IN-PrabhatNeural"}
# Pin the original tracked fixtures. A similarly named or locally replaced file is not trusted.
_SYNTHETIC_INPUTS = {
    ("aarav_mri_report.pdf", "16b135edac2a2a676dee42f39146fc8e4869031d53a29d6bc4bd11ca0050cc3e"),
    ("priya_pt_invoice.png", "6aecae931285b23d790076f476dedaf31dc7b739d588929800a71fb25cb77a6d"),
    ("surgeon_estimate.jpg", "92bad2ccc4de72d7b4b3cf100cc6a8cee92294857d91e578c19168951a2d9bfa"),
    ("user_query.txt", "b4807678fc812c88444b543f38c51b2bd5fe54b82c2c0a829c81d18162570334"),
}
_MAX_WAV_BYTES = 8 * 1024 * 1024


def is_bundled_demo(documents: list[dict]) -> bool:
    """Allow built-in Sen facts or the exact four supplied synthetic inputs."""
    return not documents or (
        len(documents) == len(_SYNTHETIC_INPUTS)
        and {(doc.get("source_filename"), doc.get("sha256")) for doc in documents} == _SYNTHETIC_INPUTS
    )


def _ssml(voice: str, transcript: str) -> str:
    spoken = '<break time="380ms"/>'.join(escape(section) for section in speech_sections(transcript).splitlines())
    spoken = f'<prosody rate="-5%">{spoken}</prosody>'
    if voice == DEFAULT_VOICE:
        spoken = f'<mstts:express-as style="empathetic" styledegree="0.7">{spoken}</mstts:express-as>'
    return (
        '<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" '
        'xmlns:mstts="https://www.w3.org/2001/mstts" xml:lang="en-IN">'
        f'<voice name="{voice}">{spoken}</voice></speak>'
    )


@dataclass(frozen=True)
class AzureSpeechProvider:
    region: str
    key: str = field(repr=False)
    voice: str = DEFAULT_VOICE

    def synthesize(self, transcript: str) -> SynthesizedAudio:
        if not self.key or not re.fullmatch(r"[a-z][a-z0-9]{1,30}", self.region):
            raise SpeechUnavailable("Azure Speech needs AZURE_SPEECH_KEY and a valid AZURE_SPEECH_REGION.")
        if self.voice not in _ALLOWED_VOICES:
            raise SpeechUnavailable("Choose en-IN-NeerjaNeural or en-IN-PrabhatNeural for Azure Speech.")

        endpoint = f"https://{self.region}.tts.speech.microsoft.com/cognitiveservices/v1"
        headers = {
            "Ocp-Apim-Subscription-Key": self.key,
            "Content-Type": "application/ssml+xml",
            "X-Microsoft-OutputFormat": "riff-24khz-16bit-mono-pcm",
            "User-Agent": "DuCO-Agent",
        }
        data = bytearray()
        try:
            with httpx.Client(timeout=15, follow_redirects=False, trust_env=False) as client:
                with client.stream("POST", endpoint, headers=headers,
                                   content=_ssml(self.voice, transcript).encode("utf-8")) as response:
                    if response.status_code in {401, 403}:
                        raise SpeechUnavailable("Azure Speech rejected the configured key or region.")
                    if response.status_code != 200:
                        raise SpeechUnavailable(f"Azure Speech could not synthesize the selected voice (HTTP {response.status_code}).")
                    for chunk in response.iter_bytes():
                        if len(data) + len(chunk) > _MAX_WAV_BYTES:
                            raise SpeechUnavailable("Azure Speech audio exceeded the demo size limit.")
                        data.extend(chunk)
        except httpx.RequestError as exc:
            raise SpeechUnavailable("Could not connect to Azure Speech. Check internet access and the region.") from exc
        try:
            with wave.open(BytesIO(data), "rb") as pcm:
                if (pcm.getnchannels(), pcm.getsampwidth(), pcm.getframerate()) != (1, 2, 24000):
                    raise wave.Error("Unexpected PCM format")
                if pcm.getnframes() < 12000 or not any(pcm.readframes(pcm.getnframes())):
                    raise wave.Error("Empty or silent PCM audio")
        except (wave.Error, EOFError) as exc:
            raise SpeechUnavailable("Azure Speech did not return playable WAV audio.") from exc
        return SynthesizedAudio(bytes(data), "audio/wav", "wav", "Azure Speech", self.voice, self.voice)
