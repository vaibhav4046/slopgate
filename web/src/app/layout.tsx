import type { Metadata, Viewport } from "next";
import { Archivo } from "next/font/google";
import "./globals.css";
import { Nav, Footer } from "@/components/chrome";
import SmoothScroll from "@/components/SmoothScroll";
import GoldWave from "@/components/GoldWave";
import Reveal from "@/components/Reveal";

const archivo = Archivo({ subsets: ["latin"], axes: ["wdth"], variable: "--font-archivo", display: "swap" });

export const viewport: Viewport = {
  themeColor: "#0a0a0a",
};

export const metadata: Metadata = {
  metadataBase: new URL(process.env.NEXT_PUBLIC_SITE_URL ?? "https://slopgate-ten.vercel.app"),
  title: "Polira: an accessibility harness for AI coding agents",
  description:
    "Polira is an MCP harness for AI coding agents. Your agent builds the page; Polira checks it against WCAG 2.2 AA, hands back exact fixes, and lets you hear it the way a screen reader reads it (an approximation, not a real screen reader).",
  openGraph: {
    title: "Polira",
    description: "Your agent builds the page. Polira checks it for accessibility barriers and tells it what to fix.",
    type: "website",
    images: [{ url: "/og.png", width: 1200, height: 630, alt: "Polira" }],
  },
  twitter: { card: "summary_large_image", images: ["/og.png"] },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={archivo.variable}>
      <body className="min-h-screen">
        <a href="#main" className="skip-link">Skip to the content</a>
        <GoldWave />
        <SmoothScroll />
        <Reveal />
        <Nav />
        <main id="main">{children}</main>
        <Footer />
      </body>
    </html>
  );
}
