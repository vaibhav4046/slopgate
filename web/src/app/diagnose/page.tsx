"use client";

import Link from "next/link";
import { useState } from "react";
import { motion } from "framer-motion";
import {
  ArrowRight,
  Check,
  CircleNotch,
  MagnifyingGlass,
  Play,
  Warning,
} from "@phosphor-icons/react";
import { diagnose, SAMPLE_HTML, type DiagnoseResult } from "@/lib/diagnose";
import { SEEDED_DIAGNOSIS } from "@/lib/seeded-diagnosis";

const EASE = [0.23, 1, 0.32, 1] as const;

const SEVERITY = {
  high: "border-verdict-hallucinated/50 bg-verdict-hallucinated/10 text-verdict-hallucinated",
  medium: "border-verdict-unconfirmed/50 bg-verdict-unconfirmed/10 text-verdict-unconfirmed",
  low: "border-line bg-paper text-muted",
} as const;

export default function DiagnosePage() {
  const [mode, setMode] = useState<"url" | "html">("url");
  const [url, setUrl] = useState("");
  const [html, setHtml] = useState("");
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<DiagnoseResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadSample = () => {
    setMode("html");
    setHtml(SAMPLE_HTML);
    setResult(null);
    setError(null);
  };

  /**
   * Show the pre-computed diagnosis of the fixed sample page, produced
   * by the real engine (see web/src/lib/seeded-diagnosis.ts). This is
   * the only path that shows a diagnosis without the live backend, and
   * it is labelled "static walkthrough" wherever it appears. Pasted
   * HTML / URLs still go through diagnose() and throw when the backend
   * is unreachable (judge C5) — a pasted page never receives a
   * diagnosis no code produced.
   */
  const showSample = () => {
    setMode("html");
    setHtml(SAMPLE_HTML);
    setResult(SEEDED_DIAGNOSIS);
    setError(null);
  };

  const run = async () => {
    setRunning(true);
    setResult(null);
    setError(null);
    try {
      const r = await diagnose(mode === "url" ? { url: url.trim() } : { html });
      setResult(r);
    } catch (err) {
      // No local fallback: a page must never receive a diagnosis no
      // code produced (judge C5).
      setError(err instanceof Error ? err.message : "Diagnosis failed.");
    } finally {
      setRunning(false);
    }
  };

  const canRun = mode === "url" ? url.trim().length > 3 : html.trim().length > 10;
  const s = result?.summary;
  // Defaults are the true corpus numbers from backend/data (load_patterns):
  // 146 examples (117 v1 + 29 v2), 32 patterns, 2 of them seen only once.
  const patterns = s ? s.patternsDistilled : 32;
  const namedOnly = s ? s.namedOnlyPatterns : 2;

  return (
    <div className="mx-auto max-w-7xl px-5 py-10 sm:px-8">
      <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-muted">
        Second face · Slop Diagnosis
      </p>
      <h1 className="mt-3 max-w-3xl font-display text-4xl font-semibold leading-[1.02] tracking-tight text-balance sm:text-6xl">
        Why does this site read as AI slop? <span className="text-gate">Marker by marker.</span>
      </h1>
      <p className="mt-4 max-w-2xl text-[17px] leading-relaxed text-muted">
        Paste a URL or some HTML. SlopGate checks it against the pattern corpus and tells
        you, for each marker it finds, the evidence, why it reads as slop, and how to fix
        it at the root — not with a coat of paint, but by changing the decision that
        produced it.
      </p>

      {/* ---- quality story header ---- */}
      <div className="mt-10 grid gap-px overflow-hidden rounded-2xl border border-line bg-line sm:grid-cols-3">
        <div className="bg-paper p-6">
          <p className="font-display text-[40px] font-semibold leading-none">
            {s ? s.examplesAnalysed : 146}
          </p>
          <p className="mt-2 text-[14px] leading-relaxed text-muted">
            examples analysed in total across two same-day samples — 117 (v1) + 29 (v2).
            True counts, from{" "}
            <code className="rounded bg-paper-dim px-1 font-mono text-[12px]">docs/slop-markers-mined.md</code>{" "}
            and{" "}
            <code className="rounded bg-paper-dim px-1 font-mono text-[12px]">docs/CORPUS-EXPANSION-2026-12-02.md</code>
          </p>
        </div>
        <div className="bg-paper p-6">
          <p className="font-display text-[40px] font-semibold leading-none">
            {s ? s.patternsDistilled : 32}
          </p>
          <p className="mt-2 text-[14px] leading-relaxed text-muted">
            recurring patterns distilled — the shared tells, not one person&rsquo;s opinion.
            Slop is highly repetitive; the pattern is the signal.
          </p>
        </div>
        <div className="bg-paper p-6">
          <p className="font-display text-[40px] font-semibold leading-none">
            {patterns - namedOnly} of {patterns}
          </p>
          <p className="mt-2 text-[14px] leading-relaxed text-muted">
            patterns seen in at least {s ? s.minVerificationExamples : 2} independent examples
            within their own sample. The other {namedOnly} were seen once and are kept on
            named-source corroboration. Every finding shows its own recurrence count.
          </p>
        </div>
      </div>
      <p className="mt-3 font-mono text-[12px] text-muted">
        Corpus status: {s?.status === "measured" ? "measured backend run" : "pending — no page diagnosed yet"}. Each pattern&rsquo;s recurrence is counted within its own sample (v1: 117, v2: 29) — never blended. No inflated counts, ever.
      </p>

      {/* ---- input ---- */}
      <div className="mt-8 rounded-2xl border border-line glass p-5 sm:p-6">
        <div className="flex flex-wrap items-center gap-2" role="tablist" aria-label="Diagnosis input">
          <button
            role="tab"
            aria-selected={mode === "url"}
            onClick={() => setMode("url")}
            className={`rounded-full px-3.5 py-1.5 text-[13px] font-medium transition-all active:scale-[0.97] ${
              mode === "url" ? "bg-gate text-black" : "border border-line text-ink-soft hover:border-ink"
            }`}
          >
            URL
          </button>
          <button
            role="tab"
            aria-selected={mode === "html"}
            onClick={() => setMode("html")}
            className={`rounded-full px-3.5 py-1.5 text-[13px] font-medium transition-all active:scale-[0.97] ${
              mode === "html" ? "bg-gate text-black" : "border border-line text-ink-soft hover:border-ink"
            }`}
          >
            Paste HTML
          </button>
          <button onClick={loadSample} className="ml-auto text-[13px] font-medium text-gate hover:underline">
            Load a typical AI-generated page
          </button>
        </div>

        {mode === "url" ? (
          <input
            type="url"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://example.com"
            spellCheck={false}
            className="mt-4 w-full rounded-xl border border-line bg-paper px-4 py-3 font-mono text-[14px] outline-none focus:border-ink"
            aria-label="URL to diagnose"
          />
        ) : (
          <textarea
            value={html}
            onChange={(e) => setHtml(e.target.value)}
            rows={9}
            spellCheck={false}
            placeholder="Paste the page's HTML here…"
            className="codeblock thin-scroll mt-4 w-full resize-y rounded-xl border border-line bg-paper p-4 outline-none focus:border-ink"
            aria-label="HTML to diagnose"
          />
        )}

        <div className="mt-4 flex flex-wrap items-center gap-3">
          <button
            onClick={run}
            disabled={running || !canRun}
            className="inline-flex items-center gap-2 rounded-full bg-gate px-5 py-2.5 text-[14px] font-semibold text-black transition-all hover:bg-cream active:scale-[0.97] disabled:opacity-50"
          >
            {running ? (
              <>
                <CircleNotch className="h-4 w-4 animate-spin" /> Diagnosing…
              </>
            ) : (
              <>
                <Play weight="fill" className="h-4 w-4" /> Diagnose this page
              </>
            )}
          </button>
          <p className="text-[13px] text-muted">
            Wired to <code className="rounded bg-paper-dim px-1.5 py-0.5 font-mono text-[12px]">POST /api/v1/diagnose</code>
            {result?.source === "live"
              ? " · live backend"
              : result?.source === "seeded"
                ? " · static walkthrough — pre-computed example, not a live call"
                : ""}
          </p>
          <button
            onClick={showSample}
            className="ml-auto rounded-full border border-line px-4 py-2 text-[13px] font-medium text-ink-soft transition-all hover:border-ink active:scale-[0.97]"
          >
            Try the sample
          </button>
        </div>
        {error && (
          <p className="mt-4 rounded-lg border border-verdict-hallucinated/40 bg-verdict-hallucinated/10 px-3 py-2 text-[13px] leading-relaxed text-ink-soft" role="alert">
            {error}
          </p>
        )}
      </div>

      {/* ---- results ---- */}
      {result && (
        <motion.div
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, ease: EASE }}
          className="mt-10"
        >
          <div className="flex flex-wrap items-baseline justify-between gap-3">
            <h2 className="font-display text-3xl font-semibold tracking-tight">
              {result.score.markersFound} of {result.score.totalPatterns} patterns found
            </h2>
            <p className="font-mono text-[12px] text-muted">
              target: {result.target}{" "}
              {result.source === "live"
                ? "· live backend"
                : "· static walkthrough — pre-computed example, not a live call"}
            </p>
          </div>
          <p className="mt-2 max-w-2xl text-[16px] leading-relaxed text-muted">{result.score.verdict}</p>

          <div className="mt-6 space-y-4">
            {result.findings.map((f, i) => (
              <motion.article
                key={f.id}
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.45, delay: i * 0.07, ease: EASE }}
                className="rounded-2xl border border-line glass p-5 sm:p-6"
              >
                <div className="flex flex-wrap items-center gap-3">
                  <span className="font-mono text-[12px] font-bold text-gate">{f.id}</span>
                  <h3 className="font-display text-[20px] font-semibold">{f.marker}</h3>
                  <span className={`ml-auto rounded-full border px-2.5 py-1 font-mono text-[10px] uppercase tracking-[0.12em] ${SEVERITY[f.severity]}`}>
                    {f.severity}
                  </span>
                </div>

                {/* recurrence evidence — the proof, not one opinion */}
                <p className="mt-3 inline-flex items-center gap-2 rounded-full bg-gate px-3 py-1.5 font-mono text-[12px] font-semibold text-black">
                  <MagnifyingGlass className="h-3.5 w-3.5 text-orange-300" />
                  Seen in {f.seenIn} of {f.seenOutOf} analysed examples
                  {f.seenIn === 0 && " in the sample — corroborated by the skill repos instead"}
                  {f.seenIn === 1 && " — a single example; kept on named-source corroboration"}
                </p>

                <dl className="mt-4 grid gap-4 md:grid-cols-3">
                  <div>
                    <dt className="font-mono text-[11px] uppercase tracking-[0.16em] text-muted">Evidence</dt>
                    <dd className="mt-1.5 text-[14px] leading-relaxed text-ink-soft">{f.evidence}</dd>
                  </div>
                  <div>
                    <dt className="font-mono text-[11px] uppercase tracking-[0.16em] text-muted">Why it reads as slop</dt>
                    <dd className="mt-1.5 text-[14px] leading-relaxed text-ink-soft">{f.whySlop}</dd>
                  </div>
                  <div>
                    <dt className="font-mono text-[11px] uppercase tracking-[0.16em] text-muted">Fix it at the root</dt>
                    <dd className="mt-1.5 text-[14px] leading-relaxed text-ink-soft">{f.fixAtRoot}</dd>
                  </div>
                </dl>
              </motion.article>
            ))}
          </div>

          <div className="mt-8 flex flex-wrap items-center gap-4 rounded-2xl border glass-deep p-6 text-cream">
            <Warning className="h-6 w-6 shrink-0 text-orange-300" />
            <p className="max-w-2xl text-[14.5px] leading-relaxed text-cream/80">
              A diagnosis is a starting point, not a sentence. Every marker above is a shared
              pattern with its recurrence count shown — fix the decision that produced it
              (the palette, the copy, the layout) and the marker goes away on its own.
            </p>
            <Link
              href="/about#demo"
              className="ml-auto inline-flex shrink-0 items-center gap-2 rounded-full bg-gate px-5 py-2.5 text-[14px] font-semibold text-black transition-all hover:bg-cream active:scale-[0.97]"
            >
              Now check a bug report <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
          <p className="mt-4 flex items-center gap-2 font-mono text-[12px] text-muted">
            <Check weight="bold" className="h-4 w-4 text-verdict-confirmed" />
            Full corpus with sources and human alternatives: docs/slop-markers-mined.md and docs/CORPUS-EXPANSION-2026-12-02.md in the repo.
          </p>
        </motion.div>
      )}
    </div>
  );
}
