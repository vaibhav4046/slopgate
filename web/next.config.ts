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
    // The broker's rebuilt pages, and the static samples in "Hear your page" (same origin), show in sandboxed iframes.
    `frame-src 'self' ${apiOrigins}`,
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

// The sample pages in public/samples are framed by our own home page (sandbox="", no scripts). They may be
// framed by this origin only, run no script, and load only their fonts and photos.
const sampleCsp = [
  "default-src 'none'",
  "style-src 'unsafe-inline' https://fonts.googleapis.com",
  "font-src https://fonts.gstatic.com data:",
  "img-src 'self' data: https:",
  "frame-ancestors 'self'",
].join("; ");

const nextConfig: NextConfig = {
  reactStrictMode: true,
  output: "standalone",
  async headers() {
    return [
      { source: "/((?!samples/).*)", headers: [...baseHeaders, { key: "Content-Security-Policy", value: csp() }] },
      {
        source: "/samples/:path*",
        headers: [
          ...baseHeaders.filter((h) => h.key !== "X-Frame-Options"),
          { key: "X-Frame-Options", value: "SAMEORIGIN" },
          { key: "Content-Security-Policy", value: sampleCsp },
        ],
      },
    ];
  },
};

export default nextConfig;
