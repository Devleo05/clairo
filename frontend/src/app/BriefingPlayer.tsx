import { useEffect, useRef, useState } from "react";
import Icon from "./Icon";

export interface Briefing {
  transcript: string;
  transcript_available: boolean;
  audio_available: boolean;
  audio_mime_type: string | null;
  audio_data: string | null;
  audio_reason: string | null;
}

function timeLabel(value: number) {
  return `${Math.floor(value / 60)}:${String(Math.floor(value % 60)).padStart(2, "0")}`;
}

export default function BriefingPlayer({ briefing }: { briefing: Briefing }) {
  const audioRef = useRef<HTMLAudioElement>(null);
  const [position, setPosition] = useState(0);
  const [duration, setDuration] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [mediaError, setMediaError] = useState(false);
  const [playError, setPlayError] = useState(false);
  const available = briefing.audio_available && briefing.audio_mime_type && briefing.audio_data;

  useEffect(() => {
    const audio = audioRef.current;
    return () => { audio?.pause(); };
  }, []);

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

  function stop() {
    const audio = audioRef.current;
    if (!audio) return;
    audio.pause();
    audio.currentTime = 0;
    setPosition(0);
    setPlayError(false);
  }

  return (
    <div className="briefing">
      <p role="status" className="muted">
        {briefing.transcript_available ? "Transcript available. " : "Transcript unavailable. "}
        {mediaError ? "This browser could not decode the audio." :
          available ? (playing ? "Playing briefing." : "Audio available.") :
          briefing.audio_reason || "Audio unavailable."}
      </p>
      {available && (
        <>
          <audio ref={audioRef} preload="metadata" aria-label="Patient audio briefing"
            src={`data:${briefing.audio_mime_type};base64,${briefing.audio_data}`}
            onLoadedMetadata={(event) => setDuration(event.currentTarget.duration)}
            onTimeUpdate={(event) => setPosition(event.currentTarget.currentTime)}
            onPlaying={() => setPlaying(true)} onPause={() => setPlaying(false)}
            onEnded={() => setPlaying(false)} onError={() => { setPlaying(false); setMediaError(true); }} />
          <div role="group" aria-label="Briefing playback" className="actions">
            <button className="button primary" disabled={playing || mediaError} onClick={() => void play()}>Play</button>
            <button className="button" disabled={!playing || mediaError} onClick={() => audioRef.current?.pause()}>Pause</button>
            <button className="button" disabled={mediaError} onClick={stop}>Stop</button>
            <button className="button" disabled={mediaError} onClick={() => void play(true)}>Replay</button>
          </div>
          {Number.isFinite(duration) && duration > 0 && (
            <div className="audio-progress">
              <span className="mono">{timeLabel(position)}</span>
              <progress aria-label="Briefing playback progress" value={position} max={duration} />
              <span className="mono">{timeLabel(duration)}</span>
            </div>
          )}
        </>
      )}
      {playError && <p role="alert" className="feedback error"><Icon name="warning" />Playback could not start. Try Play again or read the transcript.</p>}
      <div className="transcript"><h3>Transcript</h3><p>{briefing.transcript}</p></div>
    </div>
  );
}
