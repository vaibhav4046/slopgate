"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import Image from "next/image";
import { Check, Copy, Plugs, X } from "@phosphor-icons/react";
import { API_BASE } from "@/lib/api";
import { copyText } from "@/lib/clipboard";

/** The remote MCP endpoint of the broker (POST /mcp, Streamable HTTP, no sign-in). */
export const MCP_URL = `${API_BASE}/mcp`;

/** The nav fires this on the home page; from other pages it links to /#connect instead. */
export const OPEN_CONNECT_EVENT = "polira:open-connect";
const CONNECT_HASH = "#connect";

function cursorLink(url: string): string {
  const config = btoa(JSON.stringify({ url }));
  return `cursor://anysphere.cursor-deeplink/mcp/install?name=polira&config=${config}`;
}

function vscodeLink(url: string): string {
  return `vscode:mcp/install?${encodeURIComponent(JSON.stringify({ name: "polira", type: "http", url }))}`;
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
  const [missing, setMissing] = useState(false);
  if (missing) return null; // a row still works without its logo file
  return <Image src={`/logos/${name}.svg`} alt="" width={size} height={size} unoptimized className="shrink-0" onError={() => setMissing(true)} />;
}

function Step({ name, logo, children }: { name: string; logo?: string; children: React.ReactNode }) {
  return (
    <li className="flex flex-col gap-2 border-t border-gate/15 py-3.5 first:border-t-0 sm:flex-row sm:gap-4">
      <span className="flex shrink-0 flex-row items-center gap-2 font-mono text-[11px] uppercase tracking-[0.14em] text-gate sm:w-[100px] sm:flex-col sm:items-start sm:gap-1.5">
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
  const dialog = useRef<HTMLDivElement>(null);

  const openPanel = useCallback(async () => {
    setOpen(true);
    setCopied(await copyText(MCP_URL));
  }, []);

  const close = useCallback(() => {
    setOpen(false);
    if (window.location.hash === CONNECT_HASH) {
      window.history.replaceState(null, "", window.location.pathname + window.location.search);
    }
    opener.current?.focus();
  }, []);

  // Open from the nav (same page), or from a /#connect link (another page).
  useEffect(() => {
    const show = () => void openPanel();
    const onHash = () => {
      if (window.location.hash === CONNECT_HASH) show();
    };
    window.addEventListener(OPEN_CONNECT_EVENT, show);
    window.addEventListener("hashchange", onHash);
    onHash();
    return () => {
      window.removeEventListener(OPEN_CONNECT_EVENT, show);
      window.removeEventListener("hashchange", onHash);
    };
  }, [openPanel]);

  useEffect(() => {
    if (!open) return;
    closer.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") close();
      if (e.key !== "Tab" || !dialog.current) return;
      // Keep Tab inside the dialog.
      const items = dialog.current.querySelectorAll<HTMLElement>("a[href], button:not([disabled])");
      const first = items[0];
      const last = items[items.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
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
        aria-haspopup="dialog"
        className="connect-btn group relative inline-flex items-center gap-3 overflow-hidden rounded-full border border-gate/60 bg-black/50 px-8 py-4 text-[18px] font-bold tracking-tight text-gate transition-colors hover:bg-gate hover:text-black active:scale-[0.97]"
      >
        <Plugs weight="bold" className="relative z-10 h-6 w-6" />
        <span className="relative z-10">Connect your agent</span>
      </button>

      {/* Portal: the home section is an isolated stacking context, so without it the sticky nav paints over the dialog. */}
      {open && createPortal(
        <div
          className="fixed inset-0 z-[100] flex items-end justify-center bg-black/70 p-4 backdrop-blur-sm sm:items-center"
          onMouseDown={(e) => e.target === e.currentTarget && close()}
        >
          <div
            ref={dialog}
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
                    : "One link. Paste it into your agent's connector box."}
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
              <p className="mt-2 text-[13px] text-muted">Then ask your agent to build a page and to use Polira&apos;s design_brief and check_site tools.</p>
            </div>

            <ul className="mt-5">
              <Step name="Claude" logo="claude">
                Open Customize or Settings, find Connectors, Add custom connector, paste the link. No sign-in needed. (Menu names change; the claude.ai screens are not tested by us.)
              </Step>
              <Step name="ChatGPT" logo="chatgpt">
                Plugins, Add, Add custom MCP server. Paste the link, set Authentication to No authentication, tick the risk box, Create. Tested on a free account.
              </Step>
              <Step name="Claude Code" logo="claude-code">
                <CopyRow wrap label="Claude Code command" value={`claude mcp add --transport http polira ${MCP_URL}`} />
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
              <Step name="Hermes" logo="hermes">
                <span className="block">Nous Research. Run this, and answer no when it asks about authentication:</span>
                <span className="mt-2 block">
                  <CopyRow wrap label="Hermes command" value={`hermes mcp add polira --url ${MCP_URL}`} />
                </span>
                <span className="mt-2 block">Then check it:</span>
                <span className="mt-2 block">
                  <CopyRow wrap label="Hermes check command" value="hermes mcp test polira" />
                </span>
                <span className="mt-2 block">
                  In a chat that is already open, type <code className="font-mono text-cream/90">/reload mcp</code>.
                </span>
              </Step>
              <Step name="OpenClaw" logo="openclaw">
                <CopyRow wrap label="OpenClaw command" value={`openclaw mcp add polira --url ${MCP_URL} --transport streamable-http`} />
                <span className="mt-2 block">Then check it:</span>
                <span className="mt-2 block">
                  <CopyRow wrap label="OpenClaw check command" value="openclaw mcp doctor polira --probe" />
                </span>
                <span className="mt-2 block text-[13px] text-muted">
                  Keep <code className="font-mono text-cream/80">--transport streamable-http</code>. Without it OpenClaw tries the older SSE transport.
                </span>
              </Step>
              <Step name="Antigravity" logo="antigravity">
                <span className="block">
                  Open the Agent panel, then the &hellip; menu, then MCP Servers, Manage MCP Servers, View raw config. Add this inside mcpServers:
                </span>
                <span className="mt-2 block">
                  <CopyRow wrap label="Antigravity config" value={`"polira": { "serverUrl": "${MCP_URL}" }`} />
                </span>
              </Step>
              <Step name="Anything">
                Any client that supports remote MCP over HTTP: add the link as a server URL.
              </Step>
            </ul>

            <p className="mt-4 border-t border-gate/15 pt-4 text-[12px] leading-relaxed text-muted">
              check_site does not keep your page; it stores pass counts and scores for the brief. The older fix_site tool on the same link stores the pages it rebuilds where anyone with the preview link can read them, so send nothing private there. You
              can also run Polira on your own machine (see the repo). Logos belong to their owners and only show which tools this works with.
            </p>
          </div>
        </div>,
        document.body,
      )}
    </>
  );
}
