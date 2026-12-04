import type { Metadata, Viewport } from "next";
import { Inter_Tight } from "next/font/google";
import "./globals.css";
import { Nav, Footer } from "@/components/chrome";
import SmoothScroll from "@/components/SmoothScroll";

const interTight = Inter_Tight({ subsets: ["latin"], variable: "--font-inter-tight", display: "swap" });

export const viewport: Viewport = {
  themeColor: "#fbfbfd",
};

export const metadata: Metadata = {
  metadataBase: new URL(process.env.NEXT_PUBLIC_SITE_URL ?? "https://slopgate-ten.vercel.app"),
  title: "SlopGate — Does it do what it says?",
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
    <html lang="en" className={interTight.variable}>
      <body className="min-h-screen">
        <SmoothScroll />
        <Nav />
        <main>{children}</main>
        <Footer />
      </body>
    </html>
  );
}
