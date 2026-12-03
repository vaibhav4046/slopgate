import type { Metadata, Viewport } from "next";
import "./globals.css";
import { Nav, Footer } from "@/components/chrome";
import SmoothScroll from "@/components/SmoothScroll";

export const viewport: Viewport = {
  themeColor: "#17130e",
};

export const metadata: Metadata = {
  metadataBase: new URL(process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3000"),
  title: "SlopGate — AI writes the bug reports now. Somebody has to check them.",
  description:
    "SlopGate is an autonomous verifier that proves or kills AI-generated vulnerability and bug reports against the actual code — before a human wastes 30 minutes on a fake. MCP first, SaaS second.",
  openGraph: {
    title: "SlopGate — the checker",
    description:
      "AI writes the bug reports now. Somebody has to check them. This is the checker.",
    type: "website",
    images: [{ url: "/og.png", width: 1200, height: 630, alt: "SlopGate: verdict on an AI-written bug report" }],
  },
  twitter: { card: "summary_large_image", images: ["/og.png"] },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="grain min-h-screen">
        <SmoothScroll />
        <Nav />
        <main>{children}</main>
        <Footer />
      </body>
    </html>
  );
}
