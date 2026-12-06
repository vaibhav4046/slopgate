import type { NextConfig } from "next";

// API origin the pages call and frame (see src/lib/api.ts). Default is the
// public deployment; NEXT_PUBLIC_SLOPGATE_API_URL points a build at another broker.
const apiOrigin = (() => {
  try {
    return new URL(process.env.NEXT_PUBLIC_POLIRA_API || process.env.NEXT_PUBLIC_SLOPGATE_API_URL || "https://slopgate-api.vercel.app").origin;
  } catch {
    return "https://slopgate-api.vercel.app";
  }
})();
const apiOrigins = [...new Set(["https://slopgate-api.vercel.app", apiOrigin])].join(" ");
const connectSrc = `'self' ${apiOrigins}`;

const isDev = process.env.NODE_ENV !== "production";

// Next.js emits inline bootstrap scripts and styles, so 'unsafe-inline' stays; everything else is
// closed. Dev mode also needs 'unsafe-eval' (React refresh) and a websocket for HMR.
function csp(): string {
  return [
    "default-src 'self'",
    `script-src 'self' 'unsafe-inline'${isDev ? " 'unsafe-eval'" : ""}`,
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
    "img-src 'self' data: blob: https:",
    "font-src 'self' data: https://fonts.gstatic.com",
    `connect-src ${connectSrc}${isDev ? " ws: http://localhost:*" : ""}`,
    // The result page shows the rebuilt page, served by the broker, in a sandboxed iframe.
    `frame-src ${apiOrigins}`,
    "frame-ancestors 'none'",
    "base-uri 'self'",
    "object-src 'none'",
    "form-action 'self'",
  ].join("; ");
}

const baseHeaders = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
];

const nextConfig: NextConfig = {
  reactStrictMode: true,
  output: "standalone",
  async headers() {
    return [
      { source: "/:path*", headers: [...baseHeaders, { key: "Content-Security-Policy", value: csp() }] },
    ];
  },
};

export default nextConfig;
