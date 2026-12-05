"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Image from "next/image";
import { Check, Copy, Plugs, X } from "@phosphor-icons/react";

/** The remote MCP endpoint of the broker (POST /mcp, Streamable HTTP, no sign-in). */
const API_BASE = (process.env.NEXT_PUBLIC_SLOPGATE_API_URL || "https://slopgate-api.vercel.app").replace(/\/$/, "");
export const MCP_URL = `${API_BASE}/mcp`;

const TOOLS = ["verify_report", "diagnose_slop", "rebuild_page"];

function cursorLink(url: string): string {
  const config = btoa(JSON.stringify({ url }));
  return `cursor://anysphere.cursor-deeplink/mcp/install?name=slopgate&config=${config}`;
}

function vscodeLink(url: string): string {
  return `vscode:mcp/install?${encodeURIComponent(JSON.stringify({ name: "slopgate", type: "http", url }))}`;
}

async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

function CopyRow({ label, value, wrap = false }: { label: string; value: string; wrap?: boolean }) {
  const [done, setDone] = useState(false);
  return (
    <div className="flex items-center gap-2 rounded-xl border border-gate/25 bg-black/50 py-1.5 pl-4 pr-1.5">
      <code className={`min-w-0 flex-1 font-mono text-[13px] text-cream ${wrap ? "break-all py-1.5 text-[12px] leading-snug" : "truncate"}`} title={value}>
        {value}
      </code>
      <button
        type="button"
        onClick={async () => {
          setDone(await copyText(value));
          window.setTimeout(() => setDone(false), 1800);
        }}
        aria-label={`Copy ${label}`}
        className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-gate px-3 py-2 text-[12px] font-semibold text-black transition-colors hover:bg-cream"
      >
        {done ? <Check weight="bold" className="h-3.5 w-3.5" /> : <Copy weight="bold" className="h-3.5 w-3.5" />}
        {done ? "Copied" : "Copy"}
      </button>
    </div>
  );
}

/** Brand marks are shown only to say the link works with these tools; they belong to their owners. */
export function Logo({ name, size = 22 }: { name: string; size?: number }) {
  return <Image src={`/logos/${name}.svg`} alt="" width={size} height={size} unoptimized className="shrink-0" />;
}

function Step({ name, logo, children }: { name: string; logo?: string; children: React.ReactNode }) {
  return (
    <li className="flex gap-4 border-t border-gate/15 py-3.5 first:border-t-0">
      <span className="flex w-[88px] shrink-0 flex-col items-start gap-1.5 font-mono text-[11px] uppercase tracking-[0.14em] text-gate">
        {logo ? <Logo name={logo} /> : null}
        {name}
      </span>
      <span className="min-w-0 flex-1 text-[14px] leading-relaxed text-ink-soft">{children}</span>
    </li>
  );
}

export default function ConnectAgent() {
  const [open, setOpen] = useState(false);
  const [copied, setCopied] = useState<boolean | null>(null);
  const opener = useRef<HTMLButtonElement>(null);
  const closer = useRef<HTMLButtonElement>(null);

  const openPanel = useCallback(async () => {
    setOpen(true);
    setCopied(await copyText(MCP_URL));
  }, []);

  const close = useCallback(() => {
    setOpen(false);
    opener.current?.focus();
  }, []);

  useEffect(() => {
    if (!open) return;
    closer.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") close();
    };
    window.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [open, close]);

  return (
    <>
      <button
        ref={opener}
        type="button"
        onClick={openPanel}
        className="connect-btn group relative inline-flex items-center gap-3 overflow-hidden rounded-full bg-gate px-9 py-5 text-[19px] font-bold tracking-tight text-black shadow-[0_0_0_1px_rgba(255,214,10,0.6),0_18px_50px_-12px_rgba(255,214,10,0.55)] transition-transform active:scale-[0.97]"
      >
        <Plugs weight="bold" className="relative z-10 h-6 w-6" />
        <span className="relative z-10">Connect your agent</span>
      </button>

      {open && (
        <div
          className="fixed inset-0 z-[100] flex items-end justify-center bg-black/70 p-4 backdrop-blur-sm sm:items-center"
          onMouseDown={(e) => e.target === e.currentTarget && close()}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="connect-title"
            className="glass-deep max-h-[92vh] w-full max-w-[640px] overflow-y-auto rounded-3xl p-6 text-left sm:p-8"
          >
            <div className="flex items-start justify-between gap-4">
              <div>
                <h2 id="connect-title" className="font-display text-[28px] font-bold leading-tight tracking-tight text-cream">
                  Connect your agent
                </h2>
                <p className="mt-1.5 text-[14px] text-muted" aria-live="polite">
                  {copied === true
                    ? "Link copied. Paste it into your agent's connector box."
                    : "One link. Paste it into any agent that speaks MCP."}
                </p>
              </div>
              <button
                ref={closer}
                type="button"
                onClick={close}
                aria-label="Close"
                className="rounded-full border border-gate/30 p-2 text-cream transition-colors hover:bg-gate hover:text-black"
              >
                <X weight="bold" className="h-4 w-4" />
              </button>
            </div>

            <div className="mt-5">
              <CopyRow label="MCP link" value={MCP_URL} />
              <p className="mt-2 text-[12px] text-muted">
                Tools: {TOOLS.map((t) => (
                  <code key={t} className="mr-2 font-mono text-cream/80">{t}</code>
                ))}
              </p>
            </div>

            <ul className="mt-5">
              <Step name="Claude" logo="claude">
                Open Customize or Settings, find Connectors, Add custom connector, paste the link. No sign-in needed. (Menu names change; the claude.ai screens are not tested by us.)
              </Step>
              <Step name="ChatGPT" logo="chatgpt">
                Plugins, Add, Add custom MCP server. Paste the link, set Authentication to No authentication, tick the risk box, Create. Tested on a free account.
              </Step>
              <Step name="Claude Code" logo="claude-code">
                <CopyRow wrap label="Claude Code command" value={`claude mcp add --transport http slopgate ${MCP_URL}`} />
              </Step>
              <Step name="Cursor" logo="cursor">
                <a
                  href={cursorLink(MCP_URL)}
                  className="inline-flex rounded-full bg-gate px-4 py-1.5 text-[13px] font-semibold text-black transition-colors hover:bg-cream"
                >
                  Open in Cursor
                </a>
              </Step>
              <Step name="VS Code" logo="vscode">
                <a
                  href={vscodeLink(MCP_URL)}
                  className="inline-flex rounded-full bg-gate px-4 py-1.5 text-[13px] font-semibold text-black transition-colors hover:bg-cream"
                >
                  Open in VS Code
                </a>
              </Step>
              <Step name="Anything">
                Any client that supports remote MCP over HTTP: add the link as a server URL.
              </Step>
            </ul>

            <p className="mt-4 border-t border-gate/15 pt-4 text-[12px] leading-relaxed text-muted">
              Public demo: reports sent through <code className="font-mono text-cream/80">verify_report</code> are
              stored and readable by anyone, so send nothing private. Want all 18 tools on your own machine? Run it
              locally (see the repo). Logos are trademarks of their owners.
            </p>
          </div>
        </div>
      )}
    </>
  );
}
