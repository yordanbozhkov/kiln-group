import type { NextConfig } from "next";

// Everything the app loads is served by itself: no third-party scripts, fonts, images or connections.
// By default proxy.ts sends a per-request nonce policy with 'strict-dynamic' (review API-17), and this static policy is
// left out so the two never disagree. QUANTA_CSP_NONCE=0 (for the build and the run) goes back to this static policy,
// where Next's inline hydration scripts need 'unsafe-inline'; `next dev` additionally needs eval.
const dev = process.env.NODE_ENV !== "production";
const nonceCsp = process.env.QUANTA_CSP_NONCE !== "0";
const csp = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${dev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  "font-src 'self'",
  `connect-src 'self'${dev ? " ws://127.0.0.1:* ws://localhost:*" : ""}`,
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ");

const config: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  devIndicators: false,
  // Don't write agent instruction files (AGENTS.md) into the repository during dev or build.
  agentRules: false,
  experimental: { agentUpgrade: false },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          ...(nonceCsp ? [] : [{ key: "Content-Security-Policy", value: csp }]),
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "no-referrer" },
          { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
        ],
      },
    ];
  },
  // Short addresses people guess or remember. Temporary redirects, so a browser never pins one while the routes may move.
  async redirects() {
    return [
      { source: "/privacy", destination: "/legal/privacy", permanent: false },
      { source: "/terms", destination: "/legal/terms", permanent: false },
      { source: "/licences", destination: "/legal/licences", permanent: false },
      { source: "/licenses", destination: "/legal/licences", permanent: false },
      { source: "/options", destination: "/settings", permanent: false },
    ];
  },
};

export default config;
