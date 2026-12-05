"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { Check, Copy, FileCode, MagnifyingGlass } from "@phosphor-icons/react";
import { displayRepo, getReport, listReports } from "@/lib/api";
import type { Report, Verdict } from "@/lib/types";
import { EvidenceChecklist, VerdictBadge, VerdictStamp } from "@/components/verdict";

const ORDER: Record<Verdict, number> = {
  CONFIRMED: 0,
  HALLUCINATED: 1,
  UNCONFIRMED: 2,
  DUPLICATE: 3,
  CANNOT_REPRODUCE: 2,
};

const FILTERS: (Verdict | "ALL")[] = ["ALL", "CONFIRMED", "HALLUCINATED", "UNCONFIRMED", "DUPLICATE"];

/** ISO timestamp -> "2026-12-03 20:16 UTC"; unparseable input passes through. */
function formatSigned(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : `${d.toISOString().slice(0, 16).replace("T", " ")} UTC`;
}

export default function Dashboard() {
  const [reports, setReports] = useState<Report[]>([]);
  const [source, setSource] = useState<"live" | "seeded">("seeded");
  const [filter, setFilter] = useState<Verdict | "ALL">("ALL");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<Report | null>(null);
  const [copied, setCopied] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    listReports().then((r) => {
      setReports(r.data);
      setSource(r.source);
      setLoading(false);
      if (r.data.length > 0) setSelectedId(r.data[0].id);
    });
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    getReport(selectedId).then((r) => setDetail(r.data));
  }, [selectedId]);

  const visible = useMemo(
    () =>
      [...reports]
        .filter((r) => filter === "ALL" || r.verdict === filter)
        .sort((a, b) => ORDER[a.verdict] - ORDER[b.verdict] || a.id.localeCompare(b.id)),
    [reports, filter]
  );

  const counts = useMemo(() => {
    const c: Record<string, number> = { ALL: reports.length };
    for (const r of reports) c[r.verdict] = (c[r.verdict] ?? 0) + 1;
    return c;
  }, [reports]);

  const copyComment = async () => {
    if (!detail) return;
    const md = `## SlopGate verdict: ${detail.verdict}\n\n${detail.explanation}\n\n**Evidence**\n${detail.evidence.checks.map((c) => `- ${c.passed ? "✓" : "✗"} ${c.label} — ${c.detail}`).join("\n")}\n\n**Receipt:** \`${detail.receipt.reportHash}\` · signature \`${detail.receipt.signature.slice(0, 24)}…\` · chain \`${detail.receipt.chainHash}\`\n\nVerify offline: \`slopgate verify ${detail.receipt.reportHash}\``;
    await navigator.clipboard.writeText(md);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="mx-auto max-w-7xl px-5 py-10 sm:px-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-muted">
            Inbox queue · sorted by verdict
          </p>
          <h1 className="mt-3 font-display text-4xl font-semibold tracking-tight sm:text-5xl">
            The queue
          </h1>
          <p className="mt-2 max-w-xl text-[15px] leading-relaxed text-muted">
            Every report that came in, with its verdict, its evidence and its receipt.
            Confirmed first — those need a fix. Duplicates stay visible, linked to the
            original, never deleted.
          </p>
        </div>
        <span className="rounded-full border border-line glass px-3 py-1.5 font-mono text-[11px] uppercase tracking-[0.14em] text-muted">
          {loading ? "○ connecting…" : source === "live" ? "● live backend" : "○ backend not connected"}
        </span>
      </div>

      <div className="mt-8 flex flex-wrap gap-2" role="group" aria-label="Filter by verdict">
        {FILTERS.map((f) => (
          <button
            key={f}
            onClick={() => setFilter(f)}
            aria-pressed={filter === f}
            className={`rounded-full border px-3.5 py-1.5 text-[13px] font-medium transition-all active:scale-[0.97] ${
              filter === f ? "border-gate bg-gate text-black" : "border-line glass hover:border-ink"
            }`}
          >
            {f === "ALL" ? "All" : f.charAt(0) + f.slice(1).toLowerCase()} · {counts[f] ?? 0}
          </button>
        ))}
      </div>

      {loading ? (
        <p className="mt-10 font-mono text-[13px] text-muted">Loading queue…</p>
      ) : reports.length === 0 ? (
        <div className="mt-6 rounded-2xl border border-line glass p-6">
          <p className="text-[15px] font-medium">The queue is empty — the live backend is not connected.</p>
          <p className="mt-2 max-w-xl text-[14px] leading-relaxed text-muted">
            Reports only enter this queue from the live broker, so nothing is shown
            rather than invented.{" "}
            <Link href="/about#demo" className="text-gate hover:underline">
              Run a preset in the live demo
            </Link>{" "}
            to see a scripted walkthrough, or connect the backend (docs/DEPLOY.md) to fill
            the queue with real verdicts.
          </p>
        </div>
      ) : (
        <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
          {/* queue */}
          <div className="border-t border-ink">
            {visible.map((r) => (
              <button
                key={r.id}
                onClick={() => setSelectedId(r.id)}
                className={`block w-full border-b border-line px-5 py-4 text-left transition-colors last:border-0 hover:bg-cream/5 ${
                  selectedId === r.id ? "bg-cream/[0.07] shadow-[inset_3px_0_0_var(--color-gate)]" : ""
                }`}
              >
                <span className="flex items-center justify-between gap-3">
                  <span className="min-w-0 truncate font-mono text-[11px] text-muted" title={`${r.repo}@${r.commit}`}>
                    {r.id} · {r.repo.split("/").pop()}@{r.commit.slice(0, 8)}
                  </span>
                  <VerdictBadge verdict={r.verdict} size="sm" />
                </span>
                <span className="mt-1.5 block text-[15px] font-medium leading-snug">{r.title}</span>
                <span className="mt-1 block font-mono text-[11px] text-muted">
                  {r.severity} · {new Date(r.submittedAt).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}
                </span>
              </button>
            ))}
            {visible.length === 0 && (
              <p className="px-5 py-8 text-[14px] text-muted">No reports with this verdict.</p>
            )}
          </div>

          {/* detail */}
          <div className="glass-deep rounded-2xl p-6 text-cream">
            {!detail ? (
              <p className="text-cream/70">Select a report from the queue.</p>
            ) : (
              <>
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div>
                    <p className="break-all font-mono text-[11px] text-cream/70">
                      {detail.id} · {displayRepo(detail.repo).label}@{detail.commit}
                    </p>
                    <h2 className="mt-2 max-w-lg font-display text-2xl font-semibold leading-tight">
                      {detail.title}
                    </h2>
                  </div>
                  <VerdictStamp verdict={detail.verdict} className="!text-lg" />
                </div>

                <p className="mt-4 text-[15px] leading-relaxed text-cream/80 [overflow-wrap:anywhere]">{detail.explanation}</p>

                <div className="mt-5 rounded-xl bg-cream/5 p-4">
                  <EvidenceChecklist checks={detail.evidence.checks} compact />
                </div>

                {detail.evidence.stdout && (
                  <pre className="codeblock thin-scroll mt-4 max-h-32 overflow-auto rounded-xl bg-black/40 p-4 text-[12px] text-cream/70">
                    {detail.evidence.stdout}
                  </pre>
                )}

                {detail.fix && (
                  <div className="mt-4 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4">
                    <p className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.16em] text-emerald-300">
                      <FileCode className="h-3.5 w-3.5" /> Fix drafted — {detail.fix.file}
                    </p>
                    <pre className="codeblock thin-scroll mt-3 overflow-auto whitespace-pre-wrap text-[12px] text-cream/80">
                      {detail.fix.diff}
                    </pre>
                    <p className="mt-2 font-mono text-[11px] text-cream/70">
                      {detail.fix.testCommand} — {detail.fix.testResult}
                    </p>
                  </div>
                )}

                <div className="rule-dark mt-5 pt-4">
                  <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-cream/70">
                    Receipt — Ed25519-signed, hash-chained
                  </p>
                  <dl className="mt-2 space-y-1 font-mono text-[12px] text-cream/75">
                    <div className="flex gap-2"><dt className="w-24 shrink-0 text-cream/70">report</dt><dd className="min-w-0 break-all">{detail.receipt.reportHash}</dd></div>
                    <div className="flex gap-2"><dt className="w-24 shrink-0 text-cream/70">signature</dt><dd className="min-w-0 break-all">{detail.receipt.signature}</dd></div>
                    <div className="flex gap-2"><dt className="w-24 shrink-0 text-cream/70">chain</dt><dd className="min-w-0 break-all">{detail.receipt.chainHash}</dd></div>
                    <div className="flex gap-2"><dt className="w-24 shrink-0 text-cream/70">signed</dt><dd>{formatSigned(detail.receipt.signedAt)}</dd></div>
                  </dl>
                  <p className="mt-3 flex items-start gap-2 text-[13px] text-cream/70">
                    <MagnifyingGlass className="mt-0.5 h-4 w-4 shrink-0" />
                    Verify offline: <code className="rounded bg-cream/10 px-1.5 py-0.5 font-mono text-[12px]">slopgate verify {detail.receipt.reportHash.slice(0, 12)}…</code>
                  </p>
                </div>

                <div className="mt-5 flex flex-wrap gap-3">
                  <button
                    onClick={copyComment}
                    className="inline-flex items-center gap-2 rounded-full bg-gate px-4 py-2 text-[13px] font-semibold text-black transition-all hover:bg-cream active:scale-[0.97]"
                  >
                    {copied ? <Check weight="bold" className="h-4 w-4" /> : <Copy className="h-4 w-4" />}
                    {copied ? "Copied" : "Export as GitHub comment"}
                  </button>
                  <Link href="/about#demo" className="inline-flex items-center gap-2 rounded-full border border-cream/30 px-4 py-2 text-[13px] font-medium transition-all hover:bg-paper hover:text-ink active:scale-[0.97]">
                    Run a new report
                  </Link>
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
