"""Offline Windows speech synthesis for the synthetic demo."""
from array import array
import base64
from io import BytesIO
import re
import subprocess
import sys
import wave

from backend.services.outputs import SynthesizedAudio


_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [Text.UTF8Encoding]::new($false)
$text = [Console]::In.ReadToEnd()
Add-Type -AssemblyName System.Speech
$speech = [System.Speech.Synthesis.SpeechSynthesizer]::new()
$stream = [IO.MemoryStream]::new()
try {
    $voices = @($speech.GetInstalledVoices() | Where-Object {
        $_.Enabled -and $_.VoiceInfo.Culture.TwoLetterISOLanguageName -eq 'en'
    } | Sort-Object @{ Expression = { $_.VoiceInfo.Culture.Name -ne 'en-IN' } },
        @{ Expression = { $_.VoiceInfo.Name -notmatch 'Natural|Neural' } },
        @{ Expression = { $_.VoiceInfo.Name } })
    if ($voices.Count -eq 0) { throw 'No English speech voice is available' }
    $speech.SelectVoice($voices[0].VoiceInfo.Name)
    $speech.Rate = -1
    $speech.SetOutputToWaveStream($stream)
    $prompt = [System.Speech.Synthesis.PromptBuilder]::new($voices[0].VoiceInfo.Culture)
    $sections = @($text -split "\r?\n" | Where-Object { $_.Trim() })
    for ($i = 0; $i -lt $sections.Count; $i++) {
        if ($i -gt 0) { $prompt.AppendBreak([TimeSpan]::FromMilliseconds(360)) }
        $prompt.AppendText($sections[$i])
    }
    $speech.Speak($prompt)
    $speech.SetOutputToNull()
    $output = [Console]::OpenStandardOutput()
    $stream.WriteTo($output)
    $output.Flush()
} finally {
    $speech.Dispose()
    $stream.Dispose()
}
"""
_ENCODED_SCRIPT = base64.b64encode(_SCRIPT.encode("utf-16-le")).decode("ascii")
_SMALL = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen"
).split()
_TENS = "zero ten twenty thirty forty fifty sixty seventy eighty ninety".split()


def _words(value: int) -> str:
    if value < 20:
        return _SMALL[value]
    if value < 100:
        tens, remainder = divmod(value, 10)
        return _TENS[tens] + (f" {_words(remainder)}" if remainder else "")
    for size, label in ((10_000_000, "crore"), (100_000, "lakh"), (1_000, "thousand"), (100, "hundred")):
        if value >= size:
            count, remainder = divmod(value, size)
            return f"{_words(count)} {label}" + (f" {_words(remainder)}" if remainder else "")
    raise AssertionError("Unreachable currency magnitude")


def spoken_text(transcript: str) -> str:
    def say_amount(match: re.Match) -> str:
        rupees = int(match[1].replace(",", ""))
        paise = int((match[2] or "0").ljust(2, "0"))
        result = f"{_words(rupees)} {'rupee' if rupees == 1 else 'rupees'}"
        return result + (f" and {_words(paise)} {'paisa' if paise == 1 else 'paise'}" if paise else "")

    text = re.sub(r"₹(\d[\d,]*\d|\d)(?:\.(\d{1,2}))?", say_amount, transcript)
    text = re.sub(r"\bInsurer([12])\b", lambda match: f"Insurer {_words(int(match[1])).title()}", text)
    return text.replace("ICD-10", "I C D ten")


def speech_sections(transcript: str) -> str:
    """Add section breaks without inserting markup or splitting decimal amounts."""
    return re.sub(
        r"(?<=\.) (?=(?:Aarav's surgery bill|For Priya,|Household billed expenses|For the surgery paperwork,|Next,))",
        "\n",
        spoken_text(transcript),
    )


class WindowsSpeechProvider:
    """Turn validated briefing text into a PCM WAV using an installed English SAPI voice."""

    def synthesize(self, transcript: str) -> SynthesizedAudio:
        if sys.platform != "win32":
            raise RuntimeError("Windows Speech requires a Windows backend host")
        result = subprocess.run(
            ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-EncodedCommand", _ENCODED_SCRIPT],
            input=speech_sections(transcript).encode("utf-8"), capture_output=True,
            timeout=20, check=True, creationflags=subprocess.CREATE_NO_WINDOW,
        )
        data = result.stdout
        if len(data) > 8 * 1024 * 1024:
            raise ValueError("Speech output exceeds the demo size limit")
        with wave.open(BytesIO(data), "rb") as pcm:
            if pcm.getsampwidth() != 2 or pcm.getnframes() < pcm.getframerate() // 2:
                raise ValueError("Speech did not return a playable PCM clip")
            samples = array("h", pcm.readframes(pcm.getnframes()))
        if not any(samples):
            raise ValueError("Speech output was silent")
        return SynthesizedAudio(data, "audio/wav", "wav")
