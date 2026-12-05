import type { NextConfig } from "next";

// API origin the pages call (see src/lib/api.ts, diagnose.ts, rebuild/page.tsx). Default is the
// public deployment; NEXT_PUBLIC_SLOPGATE_API_URL points a build at another broker.
const apiOrigin = (() => {
  try {
    return new URL(process.env.NEXT_PUBLIC_SLOPGATE_API_URL || "https://slopgate-api.vercel.app").origin;
  } catch {
    return "https://slopgate-api.vercel.app";
  }
})();
const connectSrc = [...new Set(["'self'", "https://slopgate-api.vercel.app", apiOrigin])].join(" ");

const isDev = process.env.NODE_ENV !== "production";

// Next.js emits inline bootstrap scripts and styles, so 'unsafe-inline' stays; everything else is
// closed. Dev mode also needs 'unsafe-eval' (React refresh) and a websocket for HMR.
function csp(extra: { img?: string; style?: string; font?: string } = {}): string {
  return [
    "default-src 'self'",
    `script-src 'self' 'unsafe-inline'${isDev ? " 'unsafe-eval'" : ""}`,
    `style-src 'self' 'unsafe-inline'${extra.style ? ` ${extra.style}` : ""}`,
    `img-src 'self' data: blob:${extra.img ? ` ${extra.img}` : ""}`,
    `font-src 'self' data:${extra.font ? ` ${extra.font}` : ""}`,
    `connect-src ${connectSrc}${isDev ? " ws: http://localhost:*" : ""}`,
    // /rebuild previews the rebuilt page in a sandboxed srcdoc iframe.
    "frame-src 'self' about: data: blob:",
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
      {
        // The srcdoc preview inherits this policy. The rebuilt page links Google Fonts and the
        // source page's images (https), and its scripts are blocked by sandbox="" anyway.
        source: "/rebuild",
        headers: [
          {
            key: "Content-Security-Policy",
            value: csp({
              img: "https:",
              style: "https://fonts.googleapis.com",
              font: "https://fonts.gstatic.com",
            }),
          },
        ],
      },
    ];
  },
};

export default nextConfig;
