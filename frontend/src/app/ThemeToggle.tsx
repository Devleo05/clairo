"use client";

import { useRef, useSyncExternalStore } from "react";
import Icon from "./Icon";

const THEME_CHANGED = "duco-theme-change";
const SYSTEM_THEME = "(prefers-color-scheme: dark)";

function subscribe(onChange: () => void) {
  const system = window.matchMedia(SYSTEM_THEME);
  function onSystemChange() {
    if (document.documentElement.dataset.themeChoice) return;
    document.documentElement.dataset.theme = system.matches ? "dark" : "light";
    onChange();
  }
  system.addEventListener("change", onSystemChange);
  window.addEventListener(THEME_CHANGED, onChange);
  return () => {
    system.removeEventListener("change", onSystemChange);
    window.removeEventListener(THEME_CHANGED, onChange);
  };
}

function isDark() {
  return document.documentElement.dataset.theme === "dark";
}

export default function ThemeToggle() {
  const switching = useRef(false);
  const dark = useSyncExternalStore(subscribe, isDark, () => false);

  function toggle(button: HTMLButtonElement) {
    if (switching.current) return;
    const root = document.documentElement;
    const next = isDark() ? "light" : "dark";
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const apply = () => {
      root.dataset.theme = next;
      root.dataset.themeChoice = next;
      try { localStorage.setItem("duco-theme", next); } catch { /* Theme still works in this tab. */ }
      window.dispatchEvent(new Event(THEME_CHANGED));
    };

    if (reduceMotion) {
      apply();
      return;
    }

    const bounds = button.getBoundingClientRect();
    button.animate([
      { transform: "translate(2px, 3px) scale(.94) rotate(-4deg)", boxShadow: "0 0 var(--edge)" },
      { transform: "translate(-1px, -1px) scale(1.03)", offset: .65 },
      { transform: "none" },
    ], { duration: 250, easing: "cubic-bezier(.2,.75,.35,1)" });

    if (!document.startViewTransition) {
      apply();
      return;
    }

    const x = bounds.left + bounds.width / 2;
    const y = bounds.top + bounds.height / 2;
    const radius = Math.ceil(Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y)));
    root.style.setProperty("--reveal-x", `${x}px`);
    root.style.setProperty("--reveal-y", `${y}px`);
    root.style.setProperty("--reveal-radius", `${radius}px`);
    root.classList.add("theme-changing");
    switching.current = true;
    const transition = document.startViewTransition(apply);
    const finish = () => {
      root.classList.remove("theme-changing");
      switching.current = false;
    };
    void transition.finished.then(finish, finish);
  }

  return (
    <button type="button" className="theme-toggle" role="switch" aria-label="Dark mode" aria-checked={dark}
      onClick={(event) => toggle(event.currentTarget)}>
      <Icon name="sun" className="theme-sun" />
      <Icon name="moon" className="theme-moon" />
    </button>
  );
}
