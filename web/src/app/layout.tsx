import type { Metadata, Viewport } from "next";
import { Inter_Tight } from "next/font/google";
import "./globals.css";
import { Nav, Footer } from "@/components/chrome";
import SmoothScroll from "@/components/SmoothScroll";
import GoldWave from "@/components/GoldWave";

const interTight = Inter_Tight({ subsets: ["latin"], variable: "--font-inter-tight", display: "swap" });

export const viewport: Viewport = {
  themeColor: "#0a0a0a",
};

export const metadata: Metadata = {
  metadataBase: new URL(process.env.NEXT_PUBLIC_SITE_URL ?? "https://slopgate-ten.vercel.app"),
  title: "Polira: send your site's address, get a cleaner version back",
  description:
    "Polira reads your page, fixes what is broken, removes claims it cannot back up and gives you a cleaner design to download. You can also connect it to Claude, ChatGPT or Cursor.",
  openGraph: {
    title: "Polira",
    description: "Send your site's address. Get a cleaner version back.",
    type: "website",
    images: [{ url: "/og.png", width: 1200, height: 630, alt: "Polira" }],
  },
  twitter: { card: "summary_large_image", images: ["/og.png"] },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={interTight.variable}>
      <body className="min-h-screen">
        <a href="#main" className="skip-link">Skip to the content</a>
        <GoldWave />
        <SmoothScroll />
        <Nav />
        <main id="main">{children}</main>
        <Footer />
      </body>
    </html>
  );
}
