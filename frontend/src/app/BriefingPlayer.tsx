import { useEffect, useState, type RefObject } from "react";
import Icon, { type IconName } from "./Icon";

export interface Briefing {
  transcript: string;
  transcript_available: boolean;
  audio_available: boolean;
  audio_mime_type: string | null;
  audio_data: string | null;
  audio_reason: string | null;
  audio_provider: string | null;
  audio_cues?: { start: number; text: string }[];
  audio_fallback: boolean;
  audio_fallback_reason: string | null;
}

function timeLabel(value: number) {
  return `${Math.floor(value / 60)}:${String(Math.floor(value % 60)).padStart(2, "0")}`;
}

function PlayerButton({ name, icon, action, primary }: {
  name: string; icon: IconName; action: () => void; primary?: boolean;
}) {
  return (
    <button type="button" className={`button player-button${primary ? " primary" : ""}`}
      aria-label={name} title={name} onClick={action}>
      <Icon name={icon} />
    </button>
  );
}

export default function BriefingPlayer({ briefing, audioRef, onPlay }: {
  briefing: Briefing;
  audioRef: RefObject<HTMLAudioElement | null>;
  onPlay: () => void;
}) {
  const [position, setPosition] = useState(0);
  const [duration, setDuration] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [volume, setVolume] = useState(1);
  const [muted, setMuted] = useState(false);
  const [mediaError, setMediaError] = useState(false);
  const [playError, setPlayError] = useState(false);
  const source = briefing.audio_available && briefing.audio_mime_type && briefing.audio_data
    ? `data:${briefing.audio_mime_type};base64,${briefing.audio_data}`
    : null;
  const seekable = Number.isFinite(duration) && duration > 0;

  useEffect(() => {
    const audio = audioRef.current;
    return () => { audio?.pause(); };
  }, [audioRef]);

  async function play(replay = false) {
    const audio = audioRef.current;
    if (!audio) return;
    setPlayError(false);
    if (replay) audio.currentTime = 0;
    try {
      await audio.play();
    } catch (err) {
      if (!(err instanceof DOMException && err.name === "AbortError")) setPlayError(true);
    }
  }

  const mutedOutput = muted || volume === 0;
  const cues = briefing.audio_cues ?? [];
  const currentSentence = playing ? cues.findLastIndex(cue => cue.start <= position) : -1;
  return (
    <div className="briefing">
      <p role="status" className="muted">
        {mediaError ? "This browser could not decode the audio. The transcript is available." :
          source ? (playing ? "Playing briefing." : "Audio ready.") :
          "Audio unavailable. Open Transcript below."}
      </p>
      {source && briefing.audio_fallback && <p className="muted text-xs">Offline fallback</p>}
      {(briefing.audio_fallback_reason || briefing.audio_reason) && (
        <details className="disclosure">
          <summary>Audio details</summary>
          <p className="muted">{briefing.audio_fallback_reason || briefing.audio_reason}</p>
        </details>
      )}
      {source && (
        <audio ref={audioRef} preload="metadata" aria-label="Patient audio briefing" src={source}
          onLoadedMetadata={(event) => setDuration(event.currentTarget.duration)}
          onTimeUpdate={(event) => setPosition(event.currentTarget.currentTime)}
          onVolumeChange={({ currentTarget }) => { setVolume(currentTarget.volume); setMuted(currentTarget.muted); }}
          onPlay={() => { setPlaying(true); onPlay(); }} onPause={() => setPlaying(false)}
          onEnded={() => setPlaying(false)} onError={() => { setPlaying(false); setMediaError(true); }} />
      )}
      {source && !mediaError && (
        <div className="briefing-controls">
          <div role="group" aria-label="Briefing playback" className="actions">
            <PlayerButton name={playing ? "Pause" : "Play"} icon={playing ? "pause" : "play"} primary
              action={() => { if (playing) audioRef.current?.pause(); else void play(); }} />
            <PlayerButton name="Replay" icon="replay" action={() => void play(true)} />
          </div>
          <div className="audio-progress">
            <span className="mono">{timeLabel(position)}</span>
            <input type="range" aria-label="Seek briefing" aria-valuetext={`${timeLabel(position)} of ${timeLabel(seekable ? duration : 0)}`}
              min={0} max={seekable ? duration : 0} step={0.1} value={position} disabled={!seekable}
              onChange={(event) => {
                if (!audioRef.current) return;
                audioRef.current.currentTime = Number(event.target.value);
                setPosition(audioRef.current.currentTime);
              }} />
            <span className="mono">{seekable ? timeLabel(duration) : "–:–"}</span>
          </div>
          <div role="group" aria-label="Briefing volume and download" className="briefing-options">
            <PlayerButton name={mutedOutput ? "Unmute" : "Mute"} icon={mutedOutput ? "muted" : "volume"}
              action={() => {
                const audio = audioRef.current;
                if (!audio) return;
                if (mutedOutput && audio.volume === 0) audio.volume = 0.8;
                audio.muted = !mutedOutput;
              }} />
            <input type="range" aria-label="Volume" min={0} max={1} step={0.05} value={muted ? 0 : volume}
              onChange={(event) => {
                const audio = audioRef.current;
                if (!audio) return;
                audio.volume = Number(event.target.value);
                audio.muted = false;
              }} />
            {briefing.audio_mime_type === "audio/wav" && (
              <a className="button player-button" href={source} download="duco-patient-briefing.wav"
                aria-label="Download briefing audio" title="Download briefing audio"><Icon name="download" /></a>
            )}
          </div>
        </div>
      )}
      {playError && <p role="alert" className="feedback error"><Icon name="warning" />Playback could not start. Try Play again or read the transcript.</p>}
      {briefing.transcript_available && (
        <details className="transcript">
          <summary>Transcript</summary>
          <p>{cues.length && !mediaError ? cues.map((cue, index) => (
            <span key={cue.start} className={index === currentSentence ? "spoken-sentence" : undefined}
              aria-current={index === currentSentence ? "true" : undefined}>{cue.text}{index < cues.length - 1 ? " " : ""}</span>
          )) : briefing.transcript}</p>
        </details>
      )}
    </div>
  );
}
