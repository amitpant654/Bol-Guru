import type { NextConfig } from "next";

// Rewrites are resolved at build time; compose builds with the default service URL.
const apiUrl = process.env.API_INTERNAL_URL ?? "http://api:8000";

const nextConfig: NextConfig = {
  output: "standalone",
  async rewrites() {
    // Same-origin proxy (CLAUDE.md §4): the browser only ever talks to the web origin.
    // Vercel Services owns /api ingress there; keep the proxy for local/Compose use.
    if (process.env.VERCEL === "1") return [];
    return [{ source: "/api/:path*", destination: `${apiUrl}/api/:path*` }];
  },
};

export default nextConfig;
