"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ArrowUpRight, GithubLogo } from "@phosphor-icons/react";
import { OPEN_CONNECT_EVENT } from "@/components/ConnectAgent";

const REPO_URL = "https://github.com/vaibhav4046/slopgate";

export function Wordmark({ symbolOnly = false }: { symbolOnly?: boolean }) {
  return (
    <Link href="/" className="flex items-center gap-2.5" aria-label="Polira home">
      <svg width="30" height="30" viewBox="0 0 32 32" aria-hidden className="shrink-0">
        <rect width="32" height="32" rx="8" fill="#ffd60a" />
        <circle cx="16" cy="16" r="9.5" fill="#0a0a0a" />
        <path d="M12.6 8.9l1.05 2.85 2.85 1.05-2.85 1.05-1.05 2.85-1.05-2.85-2.85-1.05 2.85-1.05z" fill="#ffd60a" />
      </svg>
      <span
        className={`font-display text-[20px] font-bold leading-none tracking-[-0.03em] text-cream ${
          symbolOnly ? "sr-only" : ""
        }`}
      >
        Polira
      </span>
    </Link>
  );
}

/** On the home page the dialog opens in place; elsewhere the link goes to /#connect, which opens it. */
function ConnectLink({ className, onNavigate, label = "Connect" }: { className: string; onNavigate?: () => void; label?: string }) {
  const pathname = usePathname();
  return (
    <Link
      href="/#connect"
      className={className}
      onClick={(e) => {
        onNavigate?.();
        if (pathname === "/") {
          e.preventDefault();
          window.dispatchEvent(new Event(OPEN_CONNECT_EVENT));
        }
      }}
    >
      {label}
    </Link>
  );
}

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

  const linkClass = (active: boolean) =>
    `text-[13px] font-medium transition-colors hover:text-gate ${active ? "text-gate" : "text-ink-soft"}`;

  return (
    <header className="sticky top-0 z-50 border-b border-gate/25 glass-nav">
      <div className="mx-auto flex h-14 max-w-7xl items-center justify-between gap-3 px-5 sm:px-8">
        <Wordmark />
        <nav className="hidden items-center gap-6 md:flex" aria-label="Main">
          <Link href="/about" aria-current={pathname === "/about" ? "page" : undefined} className={linkClass(pathname === "/about")}>
            How it works
          </Link>
          <a href={REPO_URL} target="_blank" rel="noopener noreferrer" className={linkClass(false)}>
            GitHub<span className="sr-only"> (opens in a new tab)</span>
          </a>
        </nav>
        <div className="flex items-center gap-2">
          <ConnectLink className="inline-flex rounded-full bg-gate px-3.5 py-1.5 text-[13px] font-semibold text-black transition-all hover:bg-cream active:scale-[0.97]" />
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
            <li>
              <Link href="/about" onClick={() => setMenuOpen(false)} className="block py-2.5 text-[15px] font-medium text-ink-soft hover:text-gate">
                How it works
              </Link>
            </li>
            <li>
              <ConnectLink onNavigate={() => setMenuOpen(false)} className="block py-2.5 text-[15px] font-medium text-ink-soft hover:text-gate" />
            </li>
            <li>
              <a href={REPO_URL} target="_blank" rel="noopener noreferrer" className="block py-2.5 text-[15px] font-medium text-ink-soft hover:text-gate">
                GitHub<span className="sr-only"> (opens in a new tab)</span>
              </a>
            </li>
          </ul>
        </nav>
      )}
    </header>
  );
}

export function Footer() {
  return (
    <footer className="glass-deep border-t border-gate/30 text-cream">
      <div className="mx-auto flex max-w-7xl flex-col gap-6 px-5 py-10 sm:px-8 md:flex-row md:items-start md:justify-between">
        <div className="max-w-md">
          <Wordmark />
          <p className="mt-3 text-[14px] leading-relaxed text-cream/70">
            Built solo for the Zyrelyx Global AI Hackathon, 1 to 7 December 2026. Reused libraries are credited in the repo
            under docs/CREDITS.md. Logos are trademarks of their owners.
          </p>
        </div>
        <ul className="flex flex-wrap items-center gap-x-6 gap-y-2 text-[14px] text-cream/80">
          <li><Link className="hover:text-gate" href="/about">How it works</Link></li>
          <li><ConnectLink label="Connect your agent" className="hover:text-gate" /></li>
          <li>
            <a href={REPO_URL} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1.5 hover:text-gate">
              <GithubLogo className="h-4 w-4" aria-hidden /> GitHub <ArrowUpRight className="h-3.5 w-3.5" aria-hidden />
              <span className="sr-only">(opens in a new tab)</span>
            </a>
          </li>
        </ul>
      </div>
    </footer>
  );
}
