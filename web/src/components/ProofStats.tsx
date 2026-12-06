import { readFileSync } from "node:fs";
import path from "node:path";

/** PROOF NUMBERS: read from public/gallery/stats.json only. Update that file, not this component. */
interface Row {
  label: string;
  alone: string;
  polira: string;
}

const s = (v: unknown): string => (typeof v === "string" ? v : "");

function readStats(): { rows: Row[]; limits: string; source: string } {
  try {
    const raw = JSON.parse(readFileSync(path.join(process.cwd(), "public", "gallery", "stats.json"), "utf8"));
    const list: unknown[] = Array.isArray(raw?.stats) ? raw.stats : [];
    const rows = list
      .map((o) => {
        const r = (o ?? {}) as Record<string, unknown>;
        return { label: s(r.label), alone: s(r.alone), polira: s(r.polira) };
      })
      .filter((r) => r.label && r.polira);
    return { rows, limits: s(raw?.limits), source: s(raw?.source) };
  } catch {
    return { rows: [], limits: "", source: "" };
  }
}

export default function ProofStats() {
  const { rows, limits, source } = readStats();
  if (rows.length === 0) return null;
  return (
    <div className="mt-10">
      <table className="w-full border-collapse text-left">
        <caption className="sr-only">Claude Haiku alone compared with Claude Haiku using Polira</caption>
        <thead>
          <tr className="border-b border-gate/30 text-[13px] text-muted">
            <th scope="col" className="py-3 pr-4 font-medium">Measure</th>
            <th scope="col" className="py-3 pr-4 text-right font-medium">Haiku alone</th>
            <th scope="col" className="py-3 text-right font-medium text-gate">With Polira</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.label} className="border-b border-gate/10">
              <th scope="row" className="py-4 pr-4 text-[15px] font-normal leading-snug text-ink-soft">{r.label}</th>
              <td className="py-4 pr-4 text-right font-mono text-[16px] text-muted">{r.alone || "n/a"}</td>
              <td className="py-4 text-right font-display text-[26px] font-bold tracking-[-0.03em] text-gate">{r.polira}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {limits && (
        <p className="mt-5 max-w-[60ch] text-pretty text-[14px] leading-relaxed text-muted">
          <strong className="font-semibold text-cream">Limits.</strong> {limits} {source && <>Source: {source}.</>}
        </p>
      )}
    </div>
  );
}
