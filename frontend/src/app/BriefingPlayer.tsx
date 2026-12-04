import { useEffect, useRef, useState } from "react";

export interface Briefing {
  transcript: string;
  transcript_available: boolean;
  audio_available: boolean;
  audio_mime_type: string | null;
  audio_data: string | null;
  audio_reason: string | null;
}

const control = "rounded border border-slate-400 bg-white px-3 py-2 text-sm disabled:opacity-50";

export default function BriefingPlayer({ briefing }: { briefing: Briefing }) {
  const audioRef = useRef<HTMLAudioElement>(null);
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
    setPlayError(false);
  }

  return (
    <div className="space-y-3">
      <p role="status" className="text-sm text-slate-700">
        {briefing.transcript_available ? "Transcript available. " : "Transcript unavailable. "}
        {mediaError ? "This browser could not decode the audio." :
          available ? (playing ? "Playing briefing." : "Audio available.") :
          briefing.audio_reason || "Audio unavailable."}
      </p>
      {available && (
        <>
          <audio ref={audioRef} preload="metadata" aria-label="Patient audio briefing"
            src={`data:${briefing.audio_mime_type};base64,${briefing.audio_data}`}
            onPlaying={() => setPlaying(true)} onPause={() => setPlaying(false)}
            onEnded={() => setPlaying(false)} onError={() => { setPlaying(false); setMediaError(true); }} />
          <div role="group" aria-label="Briefing playback" className="flex flex-wrap gap-2">
            <button className={control} disabled={playing || mediaError} onClick={() => void play()}>Play</button>
            <button className={control} disabled={!playing || mediaError} onClick={() => audioRef.current?.pause()}>Pause</button>
            <button className={control} disabled={mediaError} onClick={stop}>Stop</button>
            <button className={control} disabled={mediaError} onClick={() => void play(true)}>Replay</button>
          </div>
        </>
      )}
      {playError && <p role="alert" className="text-sm text-red-800">Playback could not start. Try Play again or read the transcript.</p>}
      <p className="rounded border border-slate-200 bg-slate-50 p-3 text-sm text-slate-700">{briefing.transcript}</p>
    </div>
  );
}
