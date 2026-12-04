import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Keep launcher output separate from direct Next.js dev and production commands.
  ...(process.env.DUCO_LOCAL_LAUNCHER === "1" ? { distDir: ".next-launcher" } : {}),
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
