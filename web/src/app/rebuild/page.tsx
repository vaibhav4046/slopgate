"use client";
// slopgate: ignore-file (SAMPLE_HTML below is a deliberate slop fixture for the rebuild demo)

import { useMemo, useState } from "react";
import { CircleNotch, DownloadSimple, Play } from "@phosphor-icons/react";

/** A fictional slop page with real facts buried in it: what a rebuild should keep vs drop. */
const SAMPLE_HTML = `<!doctype html>
<html><head><title>Ledgerly | The #1 AI-powered finance platform</title></head>
<body style="background:linear-gradient(135deg,#7c3aed,#a855f7)">
  <nav><a href="#">Features</a> <a href="#">Pricing</a> <button>Get started</button></nav>
  <h1>Ledgerly matches bank lines to invoices for small agencies</h1>
  <p>Unlock the power of AI and supercharge your finances in today's fast-paced world.</p>
  <p>Trusted by 10,000+ businesses. 99.9% uptime. 10x faster closes.</p>
  <h2>How it works</h2>
  <p>Connect a bank feed. Ledgerly suggests a match for each line, and you approve it.</p>
  <p>Unmatched lines stay in a review queue until someone assigns them.</p>
  <h2>Exports</h2>
  <ul><li>Exports a CSV that Xero and QuickBooks import.</li><li>🚀 Blazing fast and seamless!</li></ul>
  <blockquote>"Ledgerly changed everything for us!" — Sarah K.</blockquote>
  <a href="#">Learn more</a> <a href="https://ledgerly.example/docs">Docs</a>
</body></html>`;

const API_BASE = process.env.NEXT_PUBLIC_SLOPGATE_API_URL?.replace(/\/$/, "") || "";

interface Rebuild {
  name: string;
  layout: string;
  html: string;
  assets: Record<string, string>;
  direction: { fonts: { display: string; body: string }; palette: Record<string, string> };
  kept: { headline: string | null; sections: { title: string | null; items: string[] }[] };
  removed: { text: string; reason: string }[];
  fixed: string[];
  needs_human: string[];
  before: { slop_score: number; markers: string[] };
  after: { slop_score: number; markers: string[] };
}

async function rebuild(input: { url?: string; html?: string }): Promise<Rebuild> {
  if (!API_BASE) throw new Error("SlopGate backend is not connected. See docs/DEPLOY.md.");
  const ctrl = new AbortController();
  const t = setTimeout(() => ctrl.abort(), 30000);
  try {
    const res = await fetch(`${API_BASE}/api/v1/rebuild`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
      signal: ctrl.signal,
    });
    if (!res.ok) {
      const detail = await res.json().then((j) => j.detail).catch(() => null);
      throw new Error(detail ? `Rebuild refused: ${detail}` : `Rebuild failed: backend returned ${res.status}.`);
    }
    return await res.json();
  } catch (e) {
    if (e instanceof Error && e.message.startsWith("Rebuild")) throw e;
    throw new Error("SlopGate backend is not reachable right now.");
  } finally {
    clearTimeout(t);
  }
}

function download(name: string, body: string, type: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([body], { type }));
  a.download = name;
  a.click();
  URL.revokeObjectURL(a.href);
}

const tab = (on: boolean) =>
  `rounded-full px-3.5 py-1.5 text-[13px] font-medium transition-all active:scale-[0.97] ${
    on ? "bg-ink text-paper" : "border border-line text-ink-soft hover:border-ink"
  }`;

export default function RebuildPage() {
  const [mode, setMode] = useState<"url" | "html">("html");
  const [url, setUrl] = useState("");
  const [html, setHtml] = useState(SAMPLE_HTML);
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<Rebuild | null>(null);
  const [error, setError] = useState<string | null>(null);

  const run = async () => {
    setRunning(true);
    setResult(null);
    setError(null);
    try {
      setResult(await rebuild(mode === "url" ? { url: url.trim() } : { html }));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Rebuild failed.");
    } finally {
      setRunning(false);
    }
  };

  const canRun = mode === "url" ? url.trim().length > 3 : html.trim().length > 10;
  const removedByReason = useMemo(() => {
    const m = new Map<string, number>();
    for (const r of result?.removed ?? []) m.set(r.reason, (m.get(r.reason) ?? 0) + 1);
    return [...m.entries()].sort((a, b) => b[1] - a[1]);
  }, [result]);

  return (
    <div className="mx-auto max-w-7xl px-5 py-10 sm:px-8">
      <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-muted">Third face · Slop to Product</p>
      <h1 className="mt-3 max-w-3xl font-display text-4xl font-semibold leading-[1.02] tracking-tight text-balance sm:text-6xl">
        Keep what is true. <span className="text-gate">Drop the rest.</span>
      </h1>
      <p className="mt-4 max-w-2xl text-[17px] leading-relaxed text-muted">
        Give it a slop page. SlopGate keeps only the concrete sentences the page already has, drops
        unsourced stats, fake quotes, superlatives and dead links, draws an original SVG mark, and rebuilds
        the page with fixed basics. It never writes new claims: anything it cannot fill is listed for a human.
      </p>

      <div className="mt-8 rounded-2xl border border-line bg-white/60 p-5 sm:p-6">
        <div className="flex flex-wrap items-center gap-2" role="tablist" aria-label="Rebuild input">
          <button role="tab" aria-selected={mode === "html"} onClick={() => setMode("html")} className={tab(mode === "html")}>
            Paste HTML
          </button>
          <button role="tab" aria-selected={mode === "url"} onClick={() => setMode("url")} className={tab(mode === "url")}>
            URL
          </button>
          <span className="ml-auto text-[12px] text-muted">Preloaded: a fictional slop page with real facts in it</span>
        </div>
        {mode === "url" ? (
          <input
            type="url"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://example.com"
            spellCheck={false}
            aria-label="URL to rebuild"
            className="mt-4 w-full rounded-xl border border-line bg-paper px-4 py-3 font-mono text-[14px] outline-none focus:border-ink"
          />
        ) : (
          <textarea
            value={html}
            onChange={(e) => setHtml(e.target.value)}
            rows={8}
            spellCheck={false}
            aria-label="HTML to rebuild"
            className="codeblock thin-scroll mt-4 w-full resize-y rounded-xl border border-line bg-paper p-4 outline-none focus:border-ink"
          />
        )}
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <button
            onClick={run}
            disabled={running || !canRun}
            className="inline-flex items-center gap-2 rounded-full bg-gate px-5 py-2.5 text-[14px] font-medium text-paper transition-all hover:bg-gate-deep active:scale-[0.97] disabled:opacity-50"
          >
            {running ? <CircleNotch className="h-4 w-4 animate-spin" /> : <Play weight="fill" className="h-4 w-4" />}
            {running ? "Rebuilding…" : "Rebuild this page"}
          </button>
          <p className="text-[13px] text-muted">
            Runs on the live backend: <code className="rounded bg-paper-dim px-1.5 py-0.5 font-mono text-[12px]">POST /api/v1/rebuild</code>
          </p>
        </div>
        {error && <p role="alert" className="mt-4 text-[14px] text-verdict-hallucinated">{error}</p>}
      </div>

      {result && (
        <section aria-label="Rebuild result" className="mt-10">
          <div className="grid gap-px overflow-hidden rounded-2xl border border-line bg-line sm:grid-cols-[1.2fr_1fr_1fr]">
            <div className="flex items-center gap-5 bg-paper p-6">
              {/* img, not innerHTML: an SVG in <img> cannot run script. next/image adds nothing for a data URI. */}
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                className="h-16 w-16 shrink-0"
                alt={`${result.name} mark`}
                src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(result.assets["mark.svg"])}`}
              />
              <div>
                <p className="font-display text-2xl font-semibold">{result.name}</p>
                <p className="mt-1 font-mono text-[12px] text-muted">
                  {result.direction.fonts.display} / {result.direction.fonts.body} · {result.layout}
                </p>
              </div>
            </div>
            <div className="bg-paper p-6">
              <p className="font-display text-[40px] font-semibold leading-none">
                {result.before.slop_score} → <span className="text-gate">{result.after.slop_score}</span>
              </p>
              <p className="mt-2 text-[14px] text-muted">slop score, before → after (same diagnose engine)</p>
            </div>
            <div className="bg-paper p-6">
              <p className="font-display text-[40px] font-semibold leading-none">{result.removed.length}</p>
              <p className="mt-2 text-[14px] text-muted">claims or dead links removed, none added</p>
            </div>
          </div>

          <div className="mt-6 grid gap-6 lg:grid-cols-[1.6fr_1fr]">
            <div className="overflow-hidden rounded-2xl border border-line bg-white">
              <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-2.5">
                <p className="mr-auto font-mono text-[12px] text-muted">Rebuilt page (sandboxed preview)</p>
                {(
                  [
                    ["index.html", result.html, "text/html"],
                    ["logo.svg", result.assets["logo.svg"], "image/svg+xml"],
                    ["og.svg", result.assets["og.svg"], "image/svg+xml"],
                  ] as const
                ).map(([n, body, type]) => (
                  <button
                    key={n}
                    onClick={() => download(n, body, type)}
                    className="inline-flex items-center gap-1 rounded-full border border-line px-2.5 py-1 text-[12px] hover:border-ink"
                  >
                    <DownloadSimple className="h-3.5 w-3.5" /> {n}
                  </button>
                ))}
              </div>
              <iframe title="Rebuilt page preview" sandbox="" srcDoc={result.html} className="h-[560px] w-full" />
            </div>

            <div className="space-y-6">
              <div className="rounded-2xl border border-line bg-paper p-5">
                <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-muted">Removed</p>
                <ul className="mt-3 space-y-1.5 text-[14px]">
                  {removedByReason.map(([reason, n]) => (
                    <li key={reason} className="flex justify-between gap-3">
                      <span>{reason}</span>
                      <span className="font-mono text-muted">{n}</span>
                    </li>
                  ))}
                  {removedByReason.length === 0 && <li className="text-muted">Nothing needed removing.</li>}
                </ul>
              </div>
              <div className="rounded-2xl border border-line bg-paper p-5">
                <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-muted">Fixed</p>
                <ul className="mt-3 list-disc space-y-1 pl-5 text-[14px]">
                  {result.fixed.map((f) => <li key={f}>{f}</li>)}
                </ul>
              </div>
              {result.needs_human.length > 0 && (
                <div className="rounded-2xl border border-verdict-unconfirmed/50 bg-verdict-unconfirmed/10 p-5">
                  <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-verdict-unconfirmed">Needs a human</p>
                  <ul className="mt-3 list-disc space-y-1 pl-5 text-[14px]">
                    {result.needs_human.map((n) => <li key={n}>{n}</li>)}
                  </ul>
                </div>
              )}
            </div>
          </div>
        </section>
      )}
    </div>
  );
}
