"""Offline macOS speech synthesis using built-in `say` and `afconvert`."""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import wave

from backend.services.local_speech import speech_sections
from backend.services.outputs import SpeechUnavailable, SynthesizedAudio


_MAX_WAV_BYTES = 8 * 1024 * 1024
_VOICE_LINE = re.compile(r"^(.+?)\s+([a-z]{2}[_-][A-Z]{2})\s+#")
_MALE_VOICES = ("Rishi", "Daniel", "Alex", "Fred", "Ralph")
_FEMALE_VOICES = ("Veena", "Isha", "Samantha", "Karen", "Moira", "Victoria", "Kathy")
_PREFERRED_ORDER = (
    "Rishi",
    "Veena",
    "Isha",
    "Daniel",
    "Samantha",
    "Alex",
    "Karen",
    "Moira",
    "Victoria",
    "Fred",
    "Kathy",
    "Ralph",
)


def _voice_gender(name: str) -> str | None:
    if name in _MALE_VOICES:
        return "Male"
    if name in _FEMALE_VOICES:
        return "Female"
    return None


def _parse_say_voices(output: str) -> tuple[dict, ...]:
    found: dict[str, dict] = {}
    for line in output.splitlines():
        match = _VOICE_LINE.match(line.strip())
        if not match:
            continue
        name, raw_locale = match.group(1).strip(), match.group(2).strip()
        locale = raw_locale.replace("_", "-")
        if not locale.lower().startswith("en-"):
            continue
        gender = _voice_gender(name)
        if gender is None:
            continue
        found.setdefault(name, {"id": name, "name": name, "locale": locale, "gender": gender})

    def sort_key(item: dict) -> tuple[int, int, str]:
        name = item["name"]
        pref = _PREFERRED_ORDER.index(name) if name in _PREFERRED_ORDER else len(_PREFERRED_ORDER)
        return (0 if item["locale"].lower() == "en-in" else 1, pref, name.lower())

    return tuple(sorted(found.values(), key=sort_key))


def installed_macos_voices() -> tuple[dict, ...]:
    """Discover installed macOS English voices via `say -v ?` without shell interpolation."""
    if sys.platform != "darwin":
        return ()
    say_bin = shutil.which("say")
    afconvert_bin = shutil.which("afconvert")
    if not say_bin or not afconvert_bin:
        return ()
    try:
        completed = subprocess.run(
            [say_bin, "-v", "?"],
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return ()
    return _parse_say_voices(completed.stdout)


@dataclass(frozen=True)
class MacOSSpeechProvider:
    """Offline TextToSpeechProvider backed by macOS `say` + `afconvert`."""

    voice_id: str | None = None
    timeout_seconds: int = 20

    def synthesize(self, transcript: str) -> SynthesizedAudio:
        if not transcript or not transcript.strip():
            raise SpeechUnavailable("No briefing text is available to synthesize.")
        say_bin = shutil.which("say")
        afconvert_bin = shutil.which("afconvert")
        if not say_bin or not afconvert_bin:
            raise SpeechUnavailable("macOS speech utilities (say and afconvert) are unavailable.")

        voices = installed_macos_voices()
        if self.voice_id is not None:
            selected = next((v for v in voices if v["id"] == self.voice_id), None)
            if selected is None:
                raise SpeechUnavailable("The selected macOS voice is unavailable.")
        else:
            if not voices:
                raise SpeechUnavailable("No supported macOS English voice is installed.")
            selected = voices[0]

        spoken = speech_sections(transcript)
        tmp_dir = Path(tempfile.mkdtemp(prefix="duco-macos-tts-"))
        aiff_path = tmp_dir / "briefing.aiff"
        wav_path = tmp_dir / "briefing.wav"
        try:
            subprocess.run(
                [say_bin, "-v", selected["name"], "-o", str(aiff_path), spoken],
                capture_output=True,
                timeout=self.timeout_seconds,
                check=True,
            )
            subprocess.run(
                [afconvert_bin, "-f", "WAVE", "-d", "LEI16", str(aiff_path), str(wav_path)],
                capture_output=True,
                timeout=self.timeout_seconds,
                check=True,
            )
            data = wav_path.read_bytes()
        except (OSError, subprocess.SubprocessError) as exc:
            raise SpeechUnavailable("macOS Speech could not generate audio.") from exc
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

        if not data or len(data) > _MAX_WAV_BYTES:
            raise SpeechUnavailable("macOS Speech audio exceeded the allowed size limit.")
        try:
            with wave.open(BytesIO(data), "rb") as pcm:
                if pcm.getsampwidth() != 2 or pcm.getnframes() == 0:
                    raise wave.Error("Unexpected PCM WAV format")
                if not any(pcm.readframes(pcm.getnframes())):
                    raise wave.Error("Silent PCM audio")
        except (wave.Error, EOFError) as exc:
            raise SpeechUnavailable("macOS Speech did not return playable WAV audio.") from exc

        return SynthesizedAudio(
            content=data,
            mime_type="audio/wav",
            file_extension="wav",
            provider="macOS Speech",
            voice=selected["name"],
            voice_id=selected["id"],
        )
