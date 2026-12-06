"use client";

import { useEffect, useId, useRef, useState } from "react";
import { ArrowRight, CircleNotch, WarningCircle } from "@phosphor-icons/react";
import { ApiError, requestFix, type FixInput, type FixResult as Fix, type Source } from "@/lib/api";
import FixResult from "@/components/FixResult";

/** The broker accepts variation 0 to 50. */
const MAX_VARIATION = 50;
const STYLE_CODE_LENGTH = 8;
const SCHEME = /^[a-z][a-z0-9+.-]*:\/\//i;

/** "mysite.com" becomes "https://mysite.com/". Returns null when it cannot be a public address. */
function toAddress(raw: string): string | null {
  const text = raw.trim();
  if (!text || /\s/.test(text)) return null;
  try {
    const u = new URL(SCHEME.test(text) ? text : `https://${text}`);
    const webScheme = u.protocol === "http:" || u.protocol === "https:";
    return webScheme && u.hostname.includes(".") ? u.href : null;
  } catch {
    return null;
  }
}

function prefersReducedMotion(): boolean {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

function Skeleton() {
  return (
    <div className="mx-auto w-full max-w-5xl" aria-hidden>
      <span className="skeleton block h-9 w-1/2 rounded-lg" />
      <span className="skeleton mt-3 block h-4 w-1/3 rounded" />
      <span className="skeleton mt-6 block h-[46svh] min-h-[280px] w-full rounded-2xl" />
      <div className="mt-6 grid gap-4 sm:grid-cols-2">
        <span className="skeleton block h-36 rounded-2xl" />
        <span className="skeleton block h-36 rounded-2xl" />
      </div>
    </div>
  );
}

export default function FixSite() {
  const [address, setAddress] = useState("");
  const [pasted, setPasted] = useState("");
  const [style, setStyle] = useState("");
  const [fieldError, setFieldError] = useState("");
  const [isBusy, setIsBusy] = useState(false);
  const [looks, setLooks] = useState<Fix[]>([]);
  const [activeId, setActiveId] = useState("");
  const [source, setSource] = useState<Source>({ kind: "html" });
  const [error, setError] = useState("");
  const lastRequest = useRef<{ input: FixInput; source: Source } | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const status = useRef<HTMLDivElement>(null);
  const addressField = useRef<HTMLInputElement>(null);
  const fieldId = useId();
  const errorId = `${fieldId}-error`;
  const pasteId = `${fieldId}-paste`;
  const styleId = `${fieldId}-style`;

  const result = looks.find((l) => l.id === activeId) ?? null;
  useEffect(() => {
    if (!activeId) return;
    const behavior = prefersReducedMotion() ? "auto" : "smooth";
    heading.current?.focus({ preventScroll: true });
    heading.current?.scrollIntoView({ behavior, block: "start" });
  }, [activeId]);

  async function run(input: FixInput, from: Source, variation: number, styleCode = "") {
    lastRequest.current = { input, source: from };
    setIsBusy(true);
    setError("");
    if (variation === 0) setLooks([]);
    try {
      const fix = await requestFix(input, variation, styleCode);
      setLooks((prev) => (variation === 0 ? [fix] : [...prev.filter((l) => l.id !== fix.id), fix]));
      setSource(from);
      setActiveId(fix.id);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Something went wrong. Please try again.");
    } finally {
      setIsBusy(false);
    }
  }

  // After the busy state starts, bring the status line into view so the wait is visible on phones.
  useEffect(() => {
    if (isBusy) status.current?.scrollIntoView({ behavior: prefersReducedMotion() ? "auto" : "smooth", block: "center" });
  }, [isBusy]);

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (isBusy) return;
    setFieldError("");
    setError("");
    const code = style.trim();
    if (code && code.length !== STYLE_CODE_LENGTH) {
      setFieldError(`A style code has ${STYLE_CODE_LENGTH} characters. Check the code, or clear that box.`);
      return;
    }
    if (address.trim()) {
      const url = toAddress(address);
      if (!url) {
        setFieldError("That does not look like a web address. Try something like mysite.com.");
        return;
      }
      void run({ url }, { kind: "url", address: url }, 0, code);
    } else if (pasted.trim()) {
      void run({ html: pasted }, { kind: "html" }, 0, code);
    } else {
      setFieldError("Enter your site's address, or paste the page below.");
    }
  }

  function handleAnother() {
    const last = lastRequest.current;
    if (!last || isBusy) return;
    const next = Math.min(MAX_VARIATION, Math.max(...looks.map((l) => l.variation), 0) + 1);
    void run(last.input, last.source, next);
  }

  function handleReset() {
    setLooks([]);
    setActiveId("");
    setError("");
    window.scrollTo({ top: 0, behavior: prefersReducedMotion() ? "auto" : "smooth" });
    addressField.current?.focus({ preventScroll: true });
  }

  return (
    <>
      <form onSubmit={handleSubmit} noValidate className="glass-deep mx-auto w-full max-w-2xl rounded-3xl p-4 text-left sm:p-5">
        <label htmlFor={fieldId} className="block px-1 text-[15px] font-semibold text-cream">
          Your site&rsquo;s address
        </label>
        <div className="mt-2 flex flex-col gap-3 sm:flex-row">
          <input
            ref={addressField}
            id={fieldId}
            type="text"
            inputMode="url"
            autoComplete="url"
            autoCapitalize="none"
            spellCheck={false}
            placeholder="yourbusiness.com"
            value={address}
            onChange={(e) => setAddress(e.target.value)}
            aria-invalid={fieldError ? true : undefined}
            aria-describedby={fieldError ? errorId : undefined}
            className="min-h-[56px] min-w-0 flex-1 rounded-2xl border border-gate/30 bg-black/60 px-4 text-[18px] text-cream placeholder:text-muted/70"
          />
          <button
            type="submit"
            disabled={isBusy}
            className="inline-flex min-h-[56px] items-center justify-center gap-2 rounded-2xl bg-gate px-7 text-[18px] font-bold text-black shadow-[0_0_0_1px_rgba(255,214,10,0.6),0_14px_40px_-14px_rgba(255,214,10,0.6)] transition-colors hover:bg-cream active:scale-[0.98] disabled:opacity-70"
          >
            {isBusy ? <CircleNotch weight="bold" className="spin h-5 w-5" aria-hidden /> : null}
            {isBusy ? "Working" : "Fix my site"}
            {isBusy ? null : <ArrowRight weight="bold" className="h-5 w-5" aria-hidden />}
          </button>
        </div>
        <p id={errorId} role="alert" className={fieldError ? "mt-2 px-1 text-[14px] font-medium text-verdict-hallucinated" : "sr-only"}>
          {fieldError}
        </p>

        <details className="mt-3 px-1 text-[14px] text-muted">
          <summary className="inline-block cursor-pointer rounded text-[14px] text-ink-soft underline decoration-gate/40 underline-offset-4 hover:text-gate">
            No public address? Paste the page instead
          </summary>
          <label htmlFor={pasteId} className="mt-3 block text-[14px] font-semibold text-cream">
            The page&rsquo;s source code
          </label>
          <p className="mt-1 leading-relaxed">
            Open your page in a browser, right-click, choose View page source, select all, copy, and paste here. We use
            this only when the address box is empty.
          </p>
          <textarea
            id={pasteId}
            rows={6}
            value={pasted}
            onChange={(e) => setPasted(e.target.value)}
            spellCheck={false}
            className="mt-2 w-full rounded-2xl border border-gate/30 bg-black/60 p-3 font-mono text-[13px] text-cream"
          />
        </details>

        <details className="mt-2 px-1 text-[14px] text-muted">
          <summary className="inline-block cursor-pointer rounded text-[14px] text-ink-soft underline decoration-gate/40 underline-offset-4 hover:text-gate">
            Keep a look from before?
          </summary>
          <label htmlFor={styleId} className="mt-3 block text-[14px] font-semibold text-cream">
            Style code
          </label>
          <p className="mt-1 leading-relaxed">Every result has a style code. Paste one here to keep that look on this site.</p>
          <input
            id={styleId}
            type="text"
            value={style}
            onChange={(e) => setStyle(e.target.value)}
            maxLength={STYLE_CODE_LENGTH}
            autoComplete="off"
            autoCapitalize="none"
            spellCheck={false}
            className="mt-2 w-full max-w-[14rem] rounded-2xl border border-gate/30 bg-black/60 px-3 py-2 font-mono text-[15px] text-cream"
          />
        </details>
      </form>

      <div ref={status} role="status" aria-live="polite" className={isBusy ? "mx-auto mt-8 max-w-2xl text-center text-[16px] text-ink-soft" : "sr-only"}>
        {isBusy ? "Reading your page and building a cleaner version. This can take a minute or so." : ""}
      </div>

      {error && (
        <div role="alert" className="glass mx-auto mt-8 flex w-full max-w-2xl items-start gap-3 rounded-2xl border-verdict-hallucinated/50 p-4 text-left">
          <WarningCircle weight="fill" className="mt-0.5 h-6 w-6 shrink-0 text-verdict-hallucinated" aria-hidden />
          <div>
            <p className="text-[16px] font-semibold text-cream">That did not work</p>
            <p className="mt-1 text-[15px] leading-relaxed text-ink-soft">{error}</p>
          </div>
        </div>
      )}

      <div className="mt-10 w-full">
        {isBusy && <Skeleton />}
        {!isBusy && result && <FixResult result={result} looks={looks} source={source} onSelect={setActiveId} onAnother={handleAnother} onReset={handleReset} headingRef={heading} />}
      </div>
    </>
  );
}
