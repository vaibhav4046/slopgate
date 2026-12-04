"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ArrowUpRight, GithubLogo } from "@phosphor-icons/react";

export function Wordmark({ dark = false, symbolOnly = false }: { dark?: boolean; symbolOnly?: boolean }) {
  return (
    <Link href="/" className="flex items-center gap-2.5" aria-label="SlopGate home">
      <svg width="24" height="24" viewBox="0 0 24 24" aria-hidden className={dark ? "text-paper" : "text-ink"}>
        <path d="M4 2v20M20 2v20M4 12h16" stroke="currentColor" strokeWidth="2.6" fill="none" strokeLinecap="round" />
      </svg>
      <span
        className={`font-display text-[19px] font-semibold leading-none tracking-tight ${
          dark ? "text-paper" : "text-ink"
        } ${symbolOnly ? "sr-only" : ""}`}
      >
        SlopGate
      </span>
    </Link>
  );
}

const LINKS = [
  { href: "/#problem", label: "The problem" },
  { href: "/#demo", label: "Live demo" },
  { href: "/#pipeline", label: "Pipeline" },
  { href: "/#mcp", label: "MCP setup" },
  { href: "/#eval", label: "Eval" },
  { href: "/diagnose", label: "Slop Diagnosis" },
  { href: "/rebuild", label: "Slop to Product" },
];

export function Nav() {
  const pathname = usePathname();
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    if (!menuOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMenuOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [menuOpen]);

  return (
    <header className="sticky top-0 z-50 border-b border-line bg-paper/90 backdrop-blur-sm">
      <div className="mx-auto flex h-14 max-w-7xl items-center justify-between gap-3 px-5 sm:px-8">
        <Wordmark symbolOnly />
        <nav className="hidden items-center gap-6 md:flex" aria-label="Main">
          {LINKS.map((l) => (
            <Link
              key={l.href}
              href={l.href}
              className={`text-[13px] font-medium transition-colors hover:text-gate ${
                pathname === l.href ? "text-gate" : "text-ink-soft"
              }`}
            >
              {l.label}
            </Link>
          ))}
        </nav>
        <div className="flex items-center gap-2">
          <Link
            href="/dashboard"
            className="hidden rounded-full border border-ink px-3.5 py-1.5 text-[13px] font-medium transition-all hover:bg-ink hover:text-paper active:scale-[0.97] sm:inline-flex"
          >
            Dashboard
          </Link>
          <Link
            href="/#demo"
            className="inline-flex rounded-full bg-gate px-3.5 py-1.5 text-[13px] font-medium text-paper transition-all hover:bg-gate-deep active:scale-[0.97]"
          >
            Run the gate
          </Link>
          <button
            type="button"
            onClick={() => setMenuOpen((o) => !o)}
            aria-expanded={menuOpen}
            aria-controls="mobile-nav"
            className="inline-flex items-center rounded-full border border-line px-3 py-1.5 text-[13px] font-medium text-ink-soft transition-all hover:border-ink active:scale-[0.97] md:hidden"
          >
            {menuOpen ? "Close" : "Menu"}
          </button>
        </div>
      </div>
      {menuOpen && (
        <nav id="mobile-nav" aria-label="Main mobile" className="border-t border-line bg-paper px-5 py-3 md:hidden">
          <ul className="flex flex-col">
            {[...LINKS, { href: "/dashboard", label: "Dashboard" }].map((l) => (
              <li key={l.href}>
                <Link
                  href={l.href}
                  onClick={() => setMenuOpen(false)}
                  className={`block py-2.5 text-[15px] font-medium hover:text-gate ${
                    pathname === l.href ? "text-gate" : "text-ink-soft"
                  }`}
                >
                  {l.label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      )}
    </header>
  );
}

export function Footer() {
  return (
    <footer className="bg-ink text-paper">
      <div className="mx-auto max-w-7xl px-5 py-14 sm:px-8">
        <div className="grid grid-cols-1 gap-10 md:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)_minmax(0,1fr)]">
          <div>
            <Wordmark dark />
            <p className="mt-4 max-w-md text-[15px] leading-relaxed text-paper/70">
              AI writes the bug reports now. Somebody has to check them. This is the checker —
              and it also checks the websites the AI built.
            </p>
            <p className="mt-6 font-mono text-[11px] uppercase tracking-[0.16em] text-paper/40">
              Zyrelyx Global AI Hackathon · 1–7 Dec 2026 · Solo build
            </p>
          </div>
          <div>
            <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-paper/40">Product</p>
            <ul className="mt-4 space-y-2.5 text-[14px]">
              <li><Link className="hover:text-gate" href="/#demo">Live demo</Link></li>
              <li><Link className="hover:text-gate" href="/dashboard">Dashboard</Link></li>
              <li><Link className="hover:text-gate" href="/diagnose">Slop Diagnosis</Link></li>
              <li><Link className="hover:text-gate" href="/rebuild">Slop to Product</Link></li>
              <li><Link className="hover:text-gate" href="/#mcp">MCP setup</Link></li>
              <li><Link className="hover:text-gate" href="/#eval">Eval &amp; honesty</Link></li>
            </ul>
          </div>
          <div>
            <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-paper/40">Sources &amp; credits</p>
            <ul className="mt-4 space-y-2.5 text-[14px] text-paper/70">
              <li><a className="hover:text-gate" target="_blank" rel="noopener noreferrer" href="https://daniel.haxx.se/blog/2026/01/26/the-end-of-the-curl-bug-bounty/">curl ends its bug bounty — Stenberg, Jan 2026</a></li>
              <li><a className="hover:text-gate" target="_blank" rel="noopener noreferrer" href="https://daniel.haxx.se/blog/2026/06/15/curl-summer-of-bliss/">curl summer of bliss — Stenberg, Jun 2026</a></li>
              <li><a className="hover:text-gate" target="_blank" rel="noopener noreferrer" href="http://thehackernews.com/2026/10/google-pauses-oss-product-bug-bounty.html">Google pauses OSS product bounties — Oct 2026</a></li>
              <li><a className="hover:text-gate" target="_blank" rel="noopener noreferrer" href="https://www.bugcrowd.com/blog/evolving-our-submission-accuracy-and-throttling-controls-to-protect-triage-speed/">Bugcrowd triage volume +388% — Bugcrowd, 8 Oct 2026</a></li>
              <li><a className="hover:text-gate" target="_blank" rel="noopener noreferrer" href="https://venturebeat.com/security/anthropics-cyber-mission-starts-with-6-157-findings-reported-to-maintainers-and-516-patched">Anthropic 29,439 → 516 patched — CVD dashboard, 2 Oct 2026</a></li>
              <li><a className="hover:text-gate" target="_blank" rel="noopener noreferrer" href="https://blog.github.com/open-source/maintainers/maintainers-dont-need-more-ai-bug-reports-they-need-fixes/">GitHub / Microsoft MDASH pilot — Nov 2026</a></li>
              <li><a className="hover:text-gate" target="_blank" rel="noopener noreferrer" href="https://hackernoon.com/ai-is-finding-more-software-vulnerabilities-than-humans-can-verify">Stenberg, Oct 2026: slop reports "practically gone" — HackerNoon, 6 Nov 2026</a></li>
              <li><a className="hover:text-gate" target="_blank" rel="noopener noreferrer" href="https://www-cs-faculty.stanford.edu/~knuth/moratorium.html">Knuth moratorium on error reports — Nov 2026</a></li>
              <li><a className="hover:text-gate" target="_blank" rel="noopener noreferrer" href="https://www.foundra.ai/key-reads/ai-slop-startup-inbox-triage-2026-founder-playbook">30 sec / 30 min rule of thumb — Foundra, Jul 2026</a></li>
            </ul>
          </div>
        </div>
        <div className="rule-dark mt-12 flex flex-col gap-3 pt-6 text-[13px] text-paper/50 sm:flex-row sm:items-start sm:justify-between">
          <p className="max-w-2xl leading-relaxed">
            Disclosure: all core code, prompts and creative work were built during the
            1–7 Dec 2026 sprint. Reused libraries are credited in the repo
            (docs/CREDITS.md) and in the design system (web/DESIGN-SYSTEM.md).
            Statistics on this page are cited to their sources and dates; none are
            presented as SlopGate&rsquo;s own measurements.
          </p>
          <a
            href="https://github.com/vaibhav4046/slopgate"
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex shrink-0 items-center gap-1.5 font-medium text-paper/70 hover:text-paper"
          >
            <GithubLogo className="h-4 w-4" /> Repo <ArrowUpRight className="h-3.5 w-3.5" />
          </a>
        </div>
      </div>
    </footer>
  );
}

/** Numbered editorial section heading — the dossier look. */
export function SectionHead({
  index,
  eyebrow,
  title,
  intro,
  dark = false,
}: {
  index: string;
  eyebrow: string;
  title: string;
  intro?: string;
  dark?: boolean;
}) {
  return (
    <div className="mb-10 sm:mb-14">
      <div className="flex items-center gap-3 font-mono text-[11px] uppercase tracking-[0.18em]">
        <span className="text-gate">{index}</span>
        <span className={dark ? "text-paper/50" : "text-muted"}>{eyebrow}</span>
        <span className={`h-px flex-1 ${dark ? "bg-line-dark" : "bg-line"}`} />
      </div>
      <h2
        className={`mt-5 max-w-3xl font-display text-4xl font-semibold leading-[1.05] tracking-tight text-balance sm:text-5xl ${
          dark ? "text-paper" : "text-ink"
        }`}
      >
        {title}
      </h2>
      {intro ? (
        <p className={`mt-4 max-w-2xl text-[17px] leading-relaxed ${dark ? "text-paper/70" : "text-muted"}`}>
          {intro}
        </p>
      ) : null}
    </div>
  );
}
