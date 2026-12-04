import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "DuCO-Agent | Coverage coordination",
  description: "Review documents and coordinate payments between two fictional health insurance plans.",
};

// Run before paint. The root theme attribute is the only pre-hydration mutation.
const initializeTheme = `(() => {
  const root = document.documentElement;
  let choice;
  try { choice = localStorage.getItem("duco-theme"); } catch {}
  if (choice === "light" || choice === "dark") root.dataset.themeChoice = choice;
  root.dataset.theme = root.dataset.themeChoice ||
    (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
})();`;

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head><script dangerouslySetInnerHTML={{ __html: initializeTheme }} /></head>
      <body><div className="ambient-grid" aria-hidden="true" />{children}</body>
    </html>
  );
}
