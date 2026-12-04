"use client";

import { useCallback, useEffect, useImperativeHandle, useRef, useState, type Ref } from "react";
import Icon from "./Icon";

const STORE_KEY = "duco-briefing-voice";

const CHOICES = [
  { id: "windows:MSTTS_V110_enUS_MarkM", label: "Male voice", icon: "male" },
  { id: "windows:MSTTS_V110_enIN_HeeraM", label: "Female voice", icon: "female" },
] as const;

interface Catalog {
  voices: { id: string; available: boolean; kind: string; gender: string }[];
}

function choicesFor(catalog: Catalog | null) {
  const offline = catalog?.voices.filter(voice => voice.available && voice.kind === "offline") ?? [];
  return CHOICES.map((choice, index) => ({
    ...choice,
    id: (offline.find(voice => voice.id === choice.id)
      ?? offline.find(voice => voice.gender === (index === 0 ? "Male" : "Female")))?.id,
  }));
}

export interface VoicePickerHandle {
  stop: () => void;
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
        const available = choicesFor(result).filter(choice => choice.id);
        onChange(available.find(choice => choice.id === remembered)?.id ?? available[0]?.id ?? "");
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
        <div className="actions" role="group" aria-label="Briefing voice">
          {choicesFor(catalog).map(choice => (
            <button key={choice.icon} type="button" className={`button player-button${value === choice.id ? " primary" : ""}`}
              aria-label={choice.label} title={choice.label} aria-pressed={value === choice.id}
              disabled={disabled || !choice.id}
              onClick={() => { if (choice.id && value !== choice.id) change(choice.id); }}>
              <Icon name={choice.icon} />
            </button>
          ))}
        </div>
        <button type="button" className="button player-button" aria-label={previewLabel} title={previewLabel}
          disabled={disabled || !available} onClick={() => void togglePreview()}>
          <Icon name={previewState === "idle" ? "briefing" : "pause"} />
        </button>
      </div>
      {(message || previewState !== "idle") && <p className="muted text-sm" role="status">
        {message || (previewState === "loading" ? "Preparing voice preview…" : "Playing voice preview.")}
      </p>}
    </div>
  );
}
