"use client";

import { useCallback, useEffect, useImperativeHandle, useRef, useState, type Ref } from "react";
import Icon from "./Icon";

const STORE_KEY = "duco-briefing-voice";

interface Voice {
  id: string;
  name: string;
  locale: string;
  gender: string;
  kind: "offline" | "neural";
  available: boolean;
}

interface Catalog {
  voices: Voice[];
  default_voice: string | null;
  azure_status: "available" | "unavailable" | "setup_required";
}

export interface VoicePickerHandle {
  stop: () => void;
}

function voiceLabel(voice: Voice) {
  const locale = voice.locale === "en-IN" ? "Indian English" : voice.locale === "en-US" ? "US English" : voice.locale;
  const availability = voice.available ? "" : " · Unavailable";
  return `${voice.name} · ${[voice.gender, locale].filter(Boolean).join(", ")}${availability}`;
}

export default function VoicePicker({ ref, apiBase, value, onChange, onPreview, disabled }: {
  ref: Ref<VoicePickerHandle>;
  apiBase: string;
  value: string;
  onChange: (value: string) => void;
  onPreview: () => void;
  disabled: boolean;
}) {
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [previewState, setPreviewState] = useState<"idle" | "loading" | "playing">("idle");
  const [message, setMessage] = useState("");
  const active = useRef<AbortController | null>(null);
  const sound = useRef<HTMLAudioElement | null>(null);

  const release = useCallback(() => {
    active.current?.abort();
    active.current = null;
    sound.current?.pause();
    sound.current?.removeAttribute("src");
    sound.current = null;
  }, []);

  const stop = useCallback(() => {
    release();
    setPreviewState("idle");
    setMessage("");
  }, [release]);

  useImperativeHandle(ref, () => ({ stop }), [stop]);
  useEffect(() => release, [release]);

  useEffect(() => {
    const controller = new AbortController();
    async function discover() {
      try {
        const response = await fetch(`${apiBase}/api/audio/voices`, { signal: controller.signal, cache: "no-store" });
        if (!response.ok) throw new Error("Could not list voices");
        const result: Catalog = await response.json();
        if (controller.signal.aborted) return;
        let remembered: string | null = null;
        try { remembered = localStorage.getItem(STORE_KEY); } catch { /* Use the current default. */ }
        onChange(remembered || result.default_voice || "");
        setCatalog(result);
      } catch {
        if (!controller.signal.aborted) {
          onChange("");
          setMessage("The voice list is unavailable. Reload to try again.");
        }
      }
    }
    void discover();
    return () => controller.abort();
  }, [apiBase, onChange]);

  function change(value: string) {
    stop();
    try { localStorage.setItem(STORE_KEY, value); } catch { /* Keep selection for this case. */ }
    onChange(value);
  }

  async function togglePreview() {
    if (active.current || sound.current) {
      stop();
      return;
    }
    onPreview();
    const controller = new AbortController();
    active.current = controller;
    setMessage("");
    setPreviewState("loading");

    try {
      const response = await fetch(`${apiBase}/api/audio/preview`, {
        method: "POST", signal: controller.signal, cache: "no-store",
        headers: { "Content-Type": "application/json" }, body: JSON.stringify({ voice: value }),
      });
      if (!response.ok) throw new Error("Preview unavailable");
      const clip = await response.json();
      if (controller.signal.aborted) return;
      const audio = new Audio(`data:${clip.audio_mime_type};base64,${clip.audio_data}`);
      sound.current = audio;
      audio.onended = () => { if (sound.current === audio) stop(); };
      await audio.play();
      if (!controller.signal.aborted) setPreviewState("playing");
    } catch {
      if (!controller.signal.aborted) {
        stop();
        setMessage("Voice preview is unavailable. Try another voice.");
      }
    }
  }

  const available = catalog?.voices.some(voice => voice.id === value && voice.available) ?? false;
  const previewLabel = previewState === "idle" ? "Preview voice" : "Stop voice preview";
  return (
    <div className="voice-picker">
      <div className="voice-picker-row">
        <label className="select-control">
          Briefing voice
          <select value={value} onChange={event => change(event.target.value)} disabled={disabled || !catalog}>
            {!catalog && <option value="">Voice list</option>}
            {catalog && !value && <option value="">No voice selected</option>}
            {catalog && value && !catalog.voices.some(voice => voice.id === value) && (
              <option value={value} disabled>Previously selected voice unavailable</option>
            )}
            {catalog && ["offline", "neural"].map(kind => {
              const voices = catalog.voices.filter(voice => voice.kind === kind);
              if (!voices.length) return null;
              return (
                <optgroup key={kind} label={kind === "offline" ? "Offline voices" :
                  catalog.azure_status === "setup_required" ? "Neural voices · Setup required" : "Neural voices"}>
                  {voices.map(voice => <option key={voice.id} value={voice.id} disabled={!voice.available}>{voiceLabel(voice)}</option>)}
                </optgroup>
              );
            })}
          </select>
        </label>
        <button type="button" className="button player-button" aria-label={previewLabel} title={previewLabel}
          disabled={disabled || !available} onClick={() => void togglePreview()}>
          <Icon name={previewState === "idle" ? "briefing" : "pause"} />
        </button>
      </div>
      {(message || previewState !== "idle") && <p className="muted text-sm" role="status">
        {message || (previewState === "loading" ? "Preparing voice preview…" : "Playing voice preview.")}
      </p>}
      <details className="disclosure">
        <summary>About these voices</summary>
        <p className="muted">Offline voices come from Windows. Neural voices require an opt-in Azure Speech resource and internet access. See DEMO.md in the repository for setup. Online briefings are limited to the bundled synthetic case.</p>
      </details>
    </div>
  );
}
