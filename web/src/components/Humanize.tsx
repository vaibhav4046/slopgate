"use client";

import { useEffect, useId, useState } from "react";
import { CircleNotch } from "@phosphor-icons/react";
import { ApiError, humanizeAvailable, humanizeText, type Humanized } from "@/lib/api";

/** "Fix the writing too". Shown only when the broker has the writing tool (the check hides it on a 404). */
export default function Humanize() {
  const [available, setAvailable] = useState(false);
  const [text, setText] = useState("");
  const [isBusy, setIsBusy] = useState(false);
  const [out, setOut] = useState<Humanized | null>(null);
  const [error, setError] = useState("");
  const id = useId();

  useEffect(() => {
    let live = true;
    void humanizeAvailable().then((ok) => live && setAvailable(ok));
    return () => {
      live = false;
    };
  }, []);

  if (!available) return null;

  async function run(e: React.FormEvent) {
    e.preventDefault();
    if (!text.trim() || isBusy) return;
    setIsBusy(true);
    setError("");
    try {
      setOut(await humanizeText(text));
    } catch (err) {
      setOut(null);
      setError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
    } finally {
      setIsBusy(false);
    }
  }

  const read = out?.readability;
  return (
    <section aria-labelledby={`${id}-title`} className="mt-10">
      <h3 id={`${id}-title`} className="font-display text-[22px] font-semibold tracking-tight text-cream">
        Fix the writing too
      </h3>
      <p className="mt-1 text-[15px] text-ink-soft">Paste any words from your site. We reword them to read more plainly. Check every change before you use it.</p>
      <form onSubmit={run} className="glass mt-3 rounded-2xl p-5">
        <label htmlFor={`${id}-text`} className="block text-[15px] font-semibold text-cream">
          Your words
        </label>
        <textarea
          id={`${id}-text`}
          rows={5}
          value={text}
          onChange={(e) => setText(e.target.value)}
          className="mt-2 w-full rounded-2xl border border-gate/30 bg-black/60 p-3 text-[15px] text-cream"
        />
        <button
          type="submit"
          disabled={isBusy || !text.trim()}
          className="mt-3 inline-flex items-center gap-2 rounded-full border border-gate/40 px-5 py-3 text-[15px] font-semibold text-cream transition-colors hover:bg-gate hover:text-black disabled:opacity-50"
        >
          {isBusy && <CircleNotch weight="bold" className="spin h-5 w-5" aria-hidden />}
          {isBusy ? "Working" : "Tidy my writing"}
        </button>
        <div role="status" aria-live="polite" className="sr-only">
          {isBusy ? "Working on your words" : ""}
        </div>
        {error && (
          <p role="alert" className="mt-3 text-[14px] font-medium text-verdict-hallucinated">
            {error}
          </p>
        )}
      </form>

      {out && (
        <div className="glass mt-4 rounded-2xl p-5">
          <h4 className="text-[14px] font-semibold text-gate">Your words, tidied</h4>
          <p className="mt-2 whitespace-pre-wrap text-[16px] leading-relaxed text-cream">{out.text}</p>
          {read && (read.before !== null || read.after !== null) && (
            <p className="mt-3 text-[14px] text-ink-soft">
              Reading ease: {read.before ?? "n/a"} before, {read.after ?? "n/a"} after (higher is easier to read).
            </p>
          )}
          {out.changes.length > 0 ? (
            <ul className="mt-4 space-y-3">
              {out.changes.map((c, i) => (
                <li key={i} className="border-l-2 border-gate/40 pl-3 text-[15px] leading-relaxed">
                  <span className="block text-muted line-through decoration-muted/60">{c.before}</span>
                  <span className="block text-cream">{c.after}</span>
                  {c.reason && <span className="mt-0.5 block text-[14px] text-muted">Why: {c.reason}</span>}
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-4 text-[15px] text-ink-soft">Nothing needed changing.</p>
          )}
          {out.flags.length > 0 && (
            <div className="mt-5">
              <h5 className="text-[14px] font-semibold text-gate">Worth rewriting yourself</h5>
              <p className="mt-1 text-[14px] text-ink-soft">We left these as they were, because a plainer version would need words only you can choose.</p>
              <ul className="mt-2 space-y-2">
                {out.flags.map((f, i) => (
                  <li key={i} className="border-l-2 border-gate/20 pl-3 text-[15px] leading-relaxed">
                    <span className="block text-cream">&ldquo;{f.text}&rdquo;</span>
                    {f.note && <span className="block text-[14px] text-muted">{f.note}</span>}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
