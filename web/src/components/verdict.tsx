import { Check, Minus, X } from "@phosphor-icons/react";
import type { ClaimCheck, Verdict } from "@/lib/types";

export const VERDICT_META: Record<
  Verdict,
  { label: string; color: string; bg: string; border: string; blurb: string }
> = {
  CONFIRMED: {
    label: "Confirmed",
    color: "text-verdict-confirmed",
    bg: "bg-verdict-confirmed/10",
    border: "border-verdict-confirmed",
    blurb: "The proof of concept crashed the cited code in the sandbox. Not a verdict on exploitability.",
  },
  UNCONFIRMED: {
    label: "Unconfirmed",
    color: "text-verdict-unconfirmed",
    bg: "bg-verdict-unconfirmed/10",
    border: "border-verdict-unconfirmed",
    blurb: "Could not be proved or disproved. Stays in the human queue.",
  },
  HALLUCINATED: {
    label: "Hallucinated",
    color: "text-verdict-hallucinated",
    bg: "bg-verdict-hallucinated/10",
    border: "border-verdict-hallucinated",
    blurb: "Deterministically disproved — cited code or commit does not exist.",
  },
  DUPLICATE: {
    label: "Duplicate",
    color: "text-verdict-duplicate",
    bg: "bg-verdict-duplicate/10",
    border: "border-verdict-duplicate",
    blurb: "Same bug as an earlier report. Linked, never deleted.",
  },
  CANNOT_REPRODUCE: {
    label: "Cannot reproduce",
    color: "text-verdict-unconfirmed",
    bg: "bg-verdict-unconfirmed/10",
    border: "border-verdict-unconfirmed",
    blurb: "PoC could not run in the sandbox. Human review required.",
  },
};

export function VerdictBadge({ verdict, size = "md" }: { verdict: Verdict; size?: "sm" | "md" }) {
  const m = VERDICT_META[verdict];
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border font-mono uppercase tracking-[0.12em] ${m.color} ${m.bg} ${m.border} ${
        size === "sm" ? "px-2 py-0.5 text-[10px]" : "px-2.5 py-1 text-[11px]"
      }`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${m.color.replace("text-", "bg-")}`} />
      {m.label}
    </span>
  );
}

/** Rubber-stamp verdict — the visual centrepiece of the demo. */
export function VerdictStamp({ verdict, className = "" }: { verdict: Verdict; className?: string }) {
  const m = VERDICT_META[verdict];
  return (
    <span className={`stamp text-xl font-bold sm:text-2xl ${m.color} ${className}`}>
      {m.label}
    </span>
  );
}

/** Evidence checklist: checks passed / total, never a fake percentage. */
export function EvidenceChecklist({ checks, compact = false }: { checks: ClaimCheck[]; compact?: boolean }) {
  const passed = checks.filter((c) => c.passed).length;
  return (
    <div>
      <div className="flex items-baseline justify-between gap-4">
        <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-paper/70">
          Evidence checklist
        </p>
        <p className="font-mono text-[11px] text-paper/70">
          {passed}/{checks.length} checks passed
        </p>
      </div>
      <ul className={`mt-3 space-y-2.5 ${compact ? "text-[13px]" : "text-sm"}`}>
        {checks.map((c, i) => (
          <li key={i} className="flex items-start gap-2.5">
            {c.passed ? (
              <Check weight="bold" className="mt-0.5 h-4 w-4 shrink-0 text-verdict-confirmed" />
            ) : (
              <X weight="bold" className="mt-0.5 h-4 w-4 shrink-0 text-verdict-hallucinated" />
            )}
            <span className="min-w-0 [overflow-wrap:anywhere]">
              <span className="font-medium">{c.label}</span>
              <span className="text-paper/70"> — {c.detail}</span>
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function MinusIcon() {
  return <Minus weight="bold" className="h-4 w-4" />;
}
