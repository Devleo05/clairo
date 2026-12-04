import type { CSSProperties } from "react";

export type IconName = "sun" | "moon" | "shield-check" | "upload" | "file-text" | "arrow-right" | "download" | "activity" | "headphones";

export default function Icon({ name, className = "" }: { name: IconName; className?: string }) {
  return <span aria-hidden="true" className={`icon ${className}`}
    style={{ "--icon-image": `url("/icons/${name}.svg")` } as CSSProperties} />;
}
