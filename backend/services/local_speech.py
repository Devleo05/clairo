"""Offline Windows speech synthesis for the synthetic demo."""
from array import array
import base64
from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
import json
import re
import shutil
import subprocess
import sys
import wave

from backend.services.outputs import SpeechUnavailable, SynthesizedAudio


_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$request = [Console]::In.ReadToEnd() | ConvertFrom-Json
Add-Type -AssemblyName System.Speech
$speech = [System.Speech.Synthesis.SpeechSynthesizer]::new()
$stream = [IO.MemoryStream]::new()
$bookmarksRegistered = $false
try {
    $voices = @($speech.GetInstalledVoices() | Where-Object {
        $_.Enabled -and $_.VoiceInfo.Culture.TwoLetterISOLanguageName -eq 'en'
    } | Sort-Object @{ Expression = { $_.VoiceInfo.Culture.Name -ne 'en-IN' } },
        @{ Expression = { $_.VoiceInfo.Name -ne 'Microsoft Heera' } },
        @{ Expression = { $_.VoiceInfo.Name -notmatch 'Natural|Neural' } },
        @{ Expression = { $_.VoiceInfo.Name } })
    if ($request.mode -eq 'list') {
        $catalog = @($voices | ForEach-Object {
            $voice = $_.VoiceInfo
            @{ id = $voice.Id; name = $voice.Name; locale = $voice.Culture.Name; gender = [string]$voice.Gender }
        })
        [Console]::Out.Write((ConvertTo-Json -InputObject $catalog -Compress))
        return
    }
    if ($request.voice_id) {
        $voices = @($voices | Where-Object { $_.VoiceInfo.Id -ceq $request.voice_id })
    }
    if ($voices.Count -eq 0) { throw 'Requested English speech voice is unavailable' }
    $speech.SelectVoice($voices[0].VoiceInfo.Name)
    if ($speech.Voice.Id -cne $voices[0].VoiceInfo.Id) { throw 'Unexpected voice substitution' }
    $selected = @{ name = $speech.Voice.Name; id = $speech.Voice.Id }
    $speech.Rate = -1
    $speech.SetOutputToWaveStream($stream)
    $prompt = [System.Speech.Synthesis.PromptBuilder]::new($voices[0].VoiceInfo.Culture)
    $null = Register-ObjectEvent $speech BookmarkReached -SourceIdentifier DucoSpeechBookmark
    $bookmarksRegistered = $true
    for ($i = 0; $i -lt $request.segments.Count; $i++) {
        if ($request.segments[$i].topic_break) { $prompt.AppendBreak([TimeSpan]::FromMilliseconds(360)) }
        $prompt.AppendBookmark([string]$i)
        $prompt.AppendText($request.segments[$i].spoken)
    }
    $prompt.AppendBookmark("end")
    $speech.Speak($prompt)
    $selected.cues = @(Get-Event -SourceIdentifier DucoSpeechBookmark -ErrorAction SilentlyContinue | ForEach-Object {
        @{ index = $_.SourceEventArgs.Bookmark; start = $_.SourceEventArgs.AudioPosition.TotalSeconds }
    })
    $speech.SetOutputToNull()
    $output = [Console]::OpenStandardOutput()
    $stream.WriteTo($output)
    $output.Flush()
    $metadata = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes((ConvertTo-Json -InputObject $selected -Compress)))
    [Console]::Error.WriteLine("DUCO_VOICE:" + $metadata)
} finally {
    if ($bookmarksRegistered) { Unregister-Event -SourceIdentifier DucoSpeechBookmark }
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


def _speech_executables():
    if sys.platform == "win32":
        for name in ("pwsh.exe", "powershell.exe"):
            if executable := shutil.which(name):
                yield executable


def _invoke(executable: str, request: dict, timeout: int) -> subprocess.CompletedProcess:
    return subprocess.run(
        [executable, "-NoLogo", "-NoProfile", "-NonInteractive", "-EncodedCommand", _ENCODED_SCRIPT],
        input=json.dumps(request, ensure_ascii=False).encode("utf-8"), capture_output=True,
        timeout=timeout, check=True, creationflags=subprocess.CREATE_NO_WINDOW,
    )


@lru_cache(maxsize=1)
def installed_windows_voices() -> tuple[dict, ...]:
    """Discover enabled voices through the same engines used to synthesize audio."""
    for executable in _speech_executables():
        try:
            if voices := json.loads(_invoke(executable, {"mode": "list"}, 5).stdout):
                return tuple(voices)
        except (OSError, subprocess.SubprocessError, ValueError):
            continue
    return ()


@dataclass(frozen=True)
class WindowsSpeechProvider:
    """Turn validated briefing text into a PCM WAV using an installed English SAPI voice."""

    voice_id: str | None = None

    def synthesize(self, transcript: str) -> SynthesizedAudio:
        for executable in _speech_executables():
            try:
                return self._synthesize(executable, transcript)
            except (OSError, subprocess.SubprocessError, ValueError, wave.Error, EOFError):
                continue
        raise SpeechUnavailable("The selected Windows voice is unavailable. Choose another offline voice.")

    def _synthesize(self, executable: str, transcript: str) -> SynthesizedAudio:
        sentences = re.split(r"(?<=[.!?])\s+", transcript.strip())
        topics = set(speech_sections(transcript).splitlines()[1:])
        segments = []
        for index, sentence in enumerate(sentences):
            spoken = spoken_text(sentence)
            topic_break = index > 0 and any(topic.startswith(spoken) for topic in topics)
            segments.append({"spoken": spoken, "topic_break": topic_break})
        result = _invoke(executable, {"mode": "speak", "voice_id": self.voice_id, "segments": segments}, 20)
        data = result.stdout
        if len(data) > 8 * 1024 * 1024:
            raise ValueError("Speech output exceeds the demo size limit")
        with wave.open(BytesIO(data), "rb") as pcm:
            if pcm.getsampwidth() != 2 or pcm.getnframes() < pcm.getframerate() // 2:
                raise ValueError("Speech did not return a playable PCM clip")
            duration = pcm.getnframes() / pcm.getframerate()
            samples = array("h", pcm.readframes(pcm.getnframes()))
        if not any(samples):
            raise ValueError("Speech output was silent")
        marker = re.search(rb"DUCO_VOICE:([A-Za-z0-9+/=]+)", result.stderr)
        if marker is None:
            raise ValueError("Windows Speech did not report the selected voice")
        selected = json.loads(base64.b64decode(marker[1]))
        times = {cue["index"]: cue["start"] for cue in selected.get("cues", [])}
        bookmark_end = times.get("end", 0)
        if not bookmark_end:
            return SynthesizedAudio(data, "audio/wav", "wav", "Windows Speech", selected["name"], selected["id"])
        # SAPI bookmark clocks can use a different sample rate from the emitted WAV.
        clock_ratio = duration / bookmark_end
        starts = [times.get(str(index), -1) * clock_ratio for index in range(len(sentences))]
        cues = tuple(zip(starts, sentences)) if (
            starts and 0 <= starts[0] and starts[-1] < duration
            and all(first < second for first, second in zip(starts, starts[1:]))
        ) else ()
        return SynthesizedAudio(data, "audio/wav", "wav", "Windows Speech", selected["name"], selected["id"], cues)
