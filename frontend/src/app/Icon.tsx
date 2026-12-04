import type { CSSProperties } from "react";

export type IconName =
  | "sun" | "moon" | "duco-mark" | "upload" | "file-text" | "evidence"
  | "arrow-right" | "download" | "activity" | "briefing" | "coverage" | "finance"
  | "warning" | "blocked" | "done" | "pending" | "unknown" | "clinical"
  | "play" | "pause" | "replay" | "volume" | "muted" | "male" | "female";

const statusIcons: Partial<Record<string, IconName>> = {
  approved: "done", completed: "done", confirmed: "done", done: "done", extracted: "done",
  blocked: "blocked", rejected: "blocked", failed: "blocked",
  pending: "pending", awaiting_human: "pending", running: "activity",
  needs_review: "warning", clarification_required: "warning",
  cannot_determine: "unknown", no_coverage: "unknown",
  draft: "file-text", documented: "evidence", estimated: "finance",
};

export function StatusIcon({ status }: { status: string }) {
  const icon = statusIcons[status];
  return icon ? <Icon name={icon} /> : null;
}

export default function Icon({ name, className = "" }: { name: IconName; className?: string }) {
  return <span aria-hidden="true" className={`icon ${className}`}
    style={{ "--icon-image": `url("/icons/${name}.svg")` } as CSSProperties} />;
}
