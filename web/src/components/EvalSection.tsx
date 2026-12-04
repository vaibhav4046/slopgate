"use client";

import { useEffect, useState } from "react";
import { getEval } from "@/lib/api";
import type { EvalReport } from "@/lib/types";

/**
 * Honest numbers. Per-class results, frozen ground-truth labels, the named
 * miss(es) with failure mode — never a bare "11/12 correct".
 * Wired to GET /api/v1/eval; until the backend publishes its measured run,
 * clearly-labelled placeholders are shown.
 */
export default function EvalSection() {
  const [evalData, setEvalData] = useState<EvalReport | null>(null);
  const [source, setSource] = useState<"live" | "seeded">("seeded");

  useEffect(() => {
    getEval().then((r) => {
      setEvalData(r.data);
      setSource(r.source);
    });
  }, []);

  if (!evalData) {
    return <p className="font-mono text-[13px] text-muted">Loading eval…</p>;
  }

  const pending = evalData.status === "pending";
  const total = evalData.total;
  const correct = evalData.correct;

  return (
    <div>
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <p className="max-w-2xl text-[17px] leading-relaxed text-muted">
          One blended accuracy number would be a vibe check with a denominator. So here is
          the eval the way a researcher would want it: the suite, the per-class results,
          the frozen labels, and the misses — named, with their failure mode.
        </p>
        <span
          className={`rounded-full border px-3 py-1 font-mono text-[11px] uppercase tracking-[0.14em] ${
            pending
              ? "border-verdict-unconfirmed/50 bg-verdict-unconfirmed/10 text-verdict-unconfirmed"
              : "border-verdict-confirmed/50 bg-verdict-confirmed/10 text-verdict-confirmed"
          }`}
        >
          {pending ? "Adversarial suite: pending" : "Measured run · live"}
        </span>
      </div>

      {/* per-class table */}
      <div className="mt-8 overflow-hidden rounded-2xl border border-line bg-white/60">
        <table className="w-full text-left text-[14px]">
          <thead>
            <tr className="border-b border-line font-mono text-[11px] uppercase tracking-[0.14em] text-muted">
              <th className="px-5 py-3.5 font-medium">Class</th>
              <th className="px-5 py-3.5 font-medium">Cases</th>
              <th className="px-5 py-3.5 font-medium">Correct</th>
              <th className="hidden px-5 py-3.5 font-medium sm:table-cell">Misses — named, with failure mode</th>
            </tr>
          </thead>
          <tbody>
            {evalData.perClass.map((c) => (
              <tr key={c.class} className="border-b border-line last:border-0">
                <td className="px-5 py-4 font-medium">{c.label}</td>
                <td className="px-5 py-4 font-mono text-muted">{c.total}</td>
                <td className="px-5 py-4 font-mono">
                  {pending ? (
                    <span className="text-verdict-unconfirmed">pending</span>
                  ) : (
                    <>
                      {c.correct}/{c.total}
                    </>
                  )}
                </td>
                <td className="hidden px-5 py-4 text-muted sm:table-cell">
                  {pending
                    ? "—"
                    : c.misses.length === 0
                      ? "None."
                      : c.misses.map((m) => `${m.id}: ${m.failureMode}`).join("; ")}
                </td>
              </tr>
            ))}
            <tr className="bg-paper-dim/60">
              <td className="px-5 py-4 font-display font-semibold">Total</td>
              <td className="px-5 py-4 font-mono">{total}</td>
              <td className="px-5 py-4 font-mono font-semibold">
                {pending ? (
                  <span className="text-verdict-unconfirmed">pending — no number claimed</span>
                ) : (
                  `${correct}/${total}`
                )}
              </td>
              <td className="hidden px-5 py-4 text-muted sm:table-cell">
                {pending
                  ? "The measured run is published by the backend; this table updates automatically when it lands."
                  : ""}
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      {/* labelling + taxonomy */}
      <div className="mt-6 grid gap-6 md:grid-cols-2">
        <div className="rounded-2xl border border-line bg-white/60 p-5 sm:p-6">
          <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-muted">
            How the labels work
          </p>
          <ul className="mt-3 space-y-2 text-[14px] leading-relaxed text-ink-soft">
            <li>· Suite: <span className="font-mono text-[13px]">{evalData.suite}</span></li>
            <li>
              · Ground-truth labels:{" "}
              {evalData.labelsFrozenAt
                ? `frozen ${evalData.labelsFrozenAt} — committed before the final run, never edited to match outputs.`
                : "frozen in the repo before the final eval run — labels are never edited to match outputs."}
            </li>
            <li>· Ground truth per class: hallucinated = cited symbol absent at the pinned commit, verified by ripgrep; duplicate = similarity above threshold to an earlier report; unreproducible = PoC cannot run in the sandbox.</li>
            <li>· Reproduce it: <code className="rounded bg-paper-dim px-1.5 py-0.5 font-mono text-[12px]">pytest backend/tests/adversarial</code></li>
          </ul>
        </div>
        <div className="rounded-2xl border border-line bg-white/60 p-5 sm:p-6">
          <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-muted">
            Failure taxonomy — the ways this system actually fails
          </p>
          <ul className="mt-3 space-y-2 text-[14px] leading-relaxed text-ink-soft">
            {evalData.failureTaxonomy.map((f) => (
              <li key={f.code}>
                <span className="font-mono text-[12px] font-bold text-gate">{f.code}</span>{" "}
                {f.name} — caught by {f.caughtBy}, verdict {f.verdict}.
              </li>
            ))}
          </ul>
        </div>
      </div>

      <ul className="mt-6 space-y-1.5 text-[13.5px] leading-relaxed text-muted">
        {evalData.notes.map((n, i) => (
          <li key={i}>· {n}</li>
        ))}
        <li>
          · Source of this section&rsquo;s wiring:{" "}
          <code className="rounded bg-paper-dim px-1.5 py-0.5 font-mono text-[12px]">GET /api/v1/eval</code>{" "}
          {source === "live" ? "(live backend)" : "— no measured run reachable from this page, so results show as pending"}.
        </li>
      </ul>
    </div>
  );
}
