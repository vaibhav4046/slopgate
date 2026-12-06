"use client";

import { useState } from "react";
import { Check, Copy, Shuffle } from "@phosphor-icons/react";
import { copyText } from "@/lib/clipboard";
import type { FixResult as Fix, Source } from "@/lib/api";
import Humanize from "@/components/Humanize";
import PreviewCompare from "@/components/PreviewCompare";
import Rating from "@/components/Rating";

const BUTTON_QUIET =
  "inline-flex items-center justify-center gap-2 rounded-full border border-gate/40 px-5 py-3 text-[15px] font-semibold text-cream transition-colors hover:bg-gate hover:text-black active:scale-[0.98] disabled:opacity-50";

function StyleCode({ code }: { code: string }) {
  const [done, setDone] = useState(false);
  return (
    <section aria-labelledby="style-title" className="glass mt-8 rounded-2xl p-5">
      <h3 id="style-title" className="font-display text-[20px] font-semibold tracking-tight text-cream">
        Your style code: <span className="font-mono tracking-widest text-gate">{code}</span>
      </h3>
      <p className="mt-1 text-[15px] leading-relaxed text-ink-soft">Give it to Polira on your next site to keep this look.</p>
      <button
        type="button"
        onClick={async () => {
          setDone(await copyText(code));
          window.setTimeout(() => setDone(false), 1800);
        }}
        className="mt-3 inline-flex items-center gap-2 rounded-full border border-gate/40 px-4 py-2 text-[14px] font-semibold text-cream transition-colors hover:bg-gate hover:text-black"
      >
        {done ? <Check weight="bold" className="h-4 w-4" aria-hidden /> : <Copy weight="bold" className="h-4 w-4" aria-hidden />}
        {done ? "Copied" : "Copy the style code"}
      </button>
      <span role="status" className="sr-only">
        {done ? "Style code copied" : ""}
      </span>
    </section>
  );
}

function ScoreCard({
  label,
  before,
  after,
  meaning,
}: {
  label: string;
  before: number | null;
  after: number | null;
  meaning: string;
}) {
  const bar = (v: number | null, tone: string) => (
    <span className="block h-1.5 overflow-hidden rounded-full bg-white/10">
      <span className={`block h-full rounded-full ${tone}`} style={{ width: `${Math.min(100, Math.max(0, v ?? 0))}%` }} />
    </span>
  );
  return (
    <div className="glass rounded-2xl p-5">
      <h3 className="text-[15px] font-semibold text-cream">{label}</h3>
      <p className="mt-3 flex items-baseline gap-3 font-display tracking-tight">
        <span className="text-[22px] text-muted">
          <span className="sr-only">Before: </span>
          {before ?? "n/a"}
        </span>
        <span aria-hidden className="text-[18px] text-muted">to</span>
        <span className="sr-only">After: </span>
        <span className="text-[44px] font-bold leading-none text-gate">{after ?? "n/a"}</span>
        <span className="text-[14px] text-muted">out of 100</span>
      </p>
      <div aria-hidden className="mt-3 space-y-1.5">
        {bar(before, "bg-cream/40")}
        {bar(after, "bg-gate")}
      </div>
      <p className="mt-3 text-[14px] leading-relaxed text-ink-soft">{meaning}</p>
    </div>
  );
}

export default function FixResult({
  result,
  looks,
  source,
  onSelect,
  onAnother,
  onReset,
  headingRef,
}: {
  result: Fix;
  looks: Fix[];
  source: Source;
  onSelect: (id: string) => void;
  onAnother: () => void;
  onReset: () => void;
  headingRef: React.Ref<HTMLHeadingElement>;
}) {
  const { direction, removed, fixed, needsHuman } = result;
  const changeCount = removed.length + fixed.length;

  return (
    <article aria-labelledby="result-title" className="mx-auto w-full max-w-5xl text-left">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 id="result-title" ref={headingRef} tabIndex={-1} className="scroll-mt-20 font-display text-[30px] font-bold leading-tight tracking-tight text-cream sm:text-[40px]">
            {result.name}
          </h2>
          {direction.label && (
            <p className="mt-1 text-[15px] text-ink-soft">
              Look {result.variation + 1}: {direction.label}
              {direction.mood ? `. ${direction.mood}` : ""}
            </p>
          )}
          <p className="mt-1 text-[14px] text-muted">
            {result.mode === "keep"
              ? "Kept your layout and sections, then restyled them."
              : "Rebuilt from your page's own words."}
          </p>
        </div>
        <button type="button" onClick={onReset} className="text-[14px] font-medium text-ink-soft underline decoration-gate/50 underline-offset-4 hover:text-gate">
          Try a different site
        </button>
      </div>

      <p className="mt-4 rounded-xl border border-gate/30 bg-gate/10 px-4 py-3 text-[15px] font-medium text-cream">
        We only keep words that were already on your page. We never write claims for you.
      </p>

      <div className="mt-5">
        <PreviewCompare key={result.id} result={result} source={source} />
      </div>

      <section aria-labelledby="going-title" className="mt-8">
        <h3 id="going-title" className="font-display text-[22px] font-semibold tracking-tight text-cream">
          Keep going
        </h3>
        <p className="mt-1 text-[15px] text-ink-soft">Not quite right? Ask for a different look. You can go back to any look from this visit.</p>
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <button type="button" onClick={onAnother} className={BUTTON_QUIET}>
            <Shuffle weight="bold" className="h-5 w-5" aria-hidden />
            Show me another look
          </button>
        </div>
        {looks.length > 1 && (
          <ul aria-label="Looks from this visit" className="mt-4 flex flex-wrap gap-2">
            {looks.map((l) => (
              <li key={l.id}>
                <button
                  type="button"
                  onClick={() => onSelect(l.id)}
                  aria-pressed={l.id === result.id}
                  className={`rounded-xl border px-3.5 py-2 text-left text-[14px] transition-colors ${
                    l.id === result.id ? "border-gate bg-gate text-black" : "border-gate/30 text-cream hover:border-gate"
                  }`}
                >
                  <span className="block font-semibold">
                    Look {l.variation + 1}
                    {l.direction.label ? `: ${l.direction.label}` : ""}
                  </span>
                  <span className="block opacity-80">Design score {l.after.designScore ?? "n/a"}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      {result.style && <StyleCode code={result.style} />}

      <section aria-labelledby="scores-title" className="mt-10">
        <h3 id="scores-title" className="font-display text-[22px] font-semibold tracking-tight text-cream">
          Scores, before and after
        </h3>
        <div className="mt-3 grid gap-4 sm:grid-cols-2">
          <ScoreCard
            label="How well it is designed"
            before={result.before.designScore}
            after={result.after.designScore}
            meaning="Higher is better. It checks spacing, type, contrast and layout."
          />
          <ScoreCard
            label="Empty-claims score"
            before={result.before.slopScore}
            after={result.after.slopScore}
            meaning="Lower is better. It counts vague boasts and filler that say nothing."
          />
        </div>
      </section>

      <section aria-labelledby="changed-title" className="mt-10">
        <h3 id="changed-title" className="font-display text-[22px] font-semibold tracking-tight text-cream">
          What we changed
        </h3>
        {changeCount === 0 ? (
          <p className="mt-2 text-[15px] text-ink-soft">We did not remove any of your words.</p>
        ) : (
          <details className="glass mt-3 rounded-2xl p-5">
            <summary className="cursor-pointer text-[15px] font-semibold text-cream">
              Show the {changeCount === 1 ? "1 change" : `${changeCount} changes`}
            </summary>
            {removed.length > 0 && (
              <div className="mt-4">
                <h4 className="text-[14px] font-semibold text-gate">Removed from your page</h4>
                <ul className="mt-2 space-y-3">
                  {removed.map((r, i) => (
                    <li key={i} className="border-l-2 border-gate/40 pl-3 text-[15px] leading-relaxed">
                      <span className="text-cream">&ldquo;{r.text}&rdquo;</span>
                      {r.reason && <span className="mt-0.5 block text-[14px] text-muted">Why: {r.reason}</span>}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {fixed.length > 0 && (
              <div className="mt-5">
                <h4 className="text-[14px] font-semibold text-gate">Fixed</h4>
                <ul className="mt-2 list-disc space-y-1.5 pl-5 text-[15px] leading-relaxed text-ink-soft marker:text-gate">
                  {fixed.map((f, i) => (
                    <li key={i}>{f}</li>
                  ))}
                </ul>
              </div>
            )}
          </details>
        )}
      </section>

      {needsHuman.length > 0 && (
        <section aria-labelledby="questions-title" className="mt-10">
          <h3 id="questions-title" className="font-display text-[22px] font-semibold tracking-tight text-cream">
            Questions only you can answer
          </h3>
          <p className="mt-1 text-[15px] text-ink-soft">We cannot answer these for you. Add your own answers before you publish.</p>
          <ol className="mt-3 space-y-2">
            {needsHuman.map((q, i) => (
              <li key={i} className="glass rounded-xl px-4 py-3 text-[15px] leading-relaxed text-cream">
                {q}
              </li>
            ))}
          </ol>
        </section>
      )}

      <div className="mt-10">
        <Rating key={result.id} buildId={result.id} />
      </div>

      <Humanize />
    </article>
  );
}
