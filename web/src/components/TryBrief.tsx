"use client";

import { useState } from "react";
import { ApiError, requestBrief, type Brief } from "@/lib/api";

/** Style keys and labels from backend/slopgate/design/styles.py (STYLES). Keep in step with it. */
const STYLES: [string, string][] = [
  ["pixel", "Pixel"], ["neon", "Neon"], ["y2k", "Y2K"], ["vaporwave", "Vaporwave"], ["retro-hifi", "Retro hi-fi"],
  ["brutalist", "Brutalist"], ["swiss", "Swiss grid"], ["editorial", "Editorial"], ["art-deco", "Art deco"],
  ["bauhaus", "Bauhaus"], ["memphis", "Memphis"], ["risograph", "Risograph"], ["glass", "Glass"],
  ["claymorphism", "Clay"], ["terminal", "Terminal"], ["cyberpunk", "Cyberpunk"], ["solarpunk", "Solarpunk"],
  ["organic", "Organic"], ["dark-luxury", "Dark luxury"], ["light-luxury", "Light luxury"], ["kawaii", "Kawaii"],
  ["newspaper", "Newspaper"], ["dark-academia", "Dark academia"], ["cottagecore", "Cottagecore"],
  ["space-age", "Space age"], ["scandinavian", "Scandinavian"], ["mid-century", "Mid-century"], ["grunge", "Grunge"],
  ["acid", "Acid graphics"], ["blueprint", "Blueprint"], ["handmade", "Handmade"], ["botanical", "Botanical"],
  ["athletic", "Athletic"], ["gaming-hud", "Gaming HUD"], ["playful-kids", "Playful kids"],
  ["calm-medical", "Calm medical"], ["fintech", "Precise fintech"],
];

const field =
  "h-[50px] w-full rounded-xl border border-gate/30 bg-black/60 px-4 text-[16px] text-cream placeholder:text-muted transition-colors focus:border-gate";

function Result({ brief, product }: { brief: Brief; product: string }) {
  const bg = brief.palette.find(([k]) => k === "bg")?.[1] ?? "#ffffff";
  const ink = brief.palette.find(([k]) => k === "heading")?.[1] ?? brief.palette.find(([k]) => k === "ink")?.[1] ?? "#000000";
  const accent = brief.palette.find(([k]) => k === "accent")?.[1] ?? ink;
  return (
    <div className="result-in mt-10 border-t border-gate/20 pt-8" aria-live="polite">
      {brief.fonts.url && <link rel="stylesheet" href={brief.fonts.url} precedence="default" />}
      <p className="font-mono text-[13px] text-gate">genome {brief.genomeId}</p>
      <h3 className="mt-2 font-display text-[24px] font-semibold leading-tight tracking-tight text-cream">{brief.direction}</h3>

      <div className="mt-6 overflow-hidden rounded-2xl p-7 sm:p-10" style={{ background: bg, color: ink }}>
        <p
          className="text-[28px] leading-[1.05] [overflow-wrap:anywhere] sm:text-[52px]"
          style={{ fontFamily: `"${brief.fonts.display}", serif`, fontWeight: Number(brief.fonts.weight) || 700 }}
        >
          {product}
        </p>
        <p className="mt-4 max-w-xl text-[17px] leading-relaxed" style={{ fontFamily: `"${brief.fonts.body}", sans-serif` }}>
          Set in {brief.fonts.display} and {brief.fonts.body}, on this brief&apos;s own ground.
        </p>
        <span className="mt-5 block h-1.5 w-20" style={{ background: accent }} />
      </div>

      <div className="mt-8 grid gap-8 lg:grid-cols-[1.2fr_1fr]">
        <div>
          <h4 className="text-[15px] font-semibold text-cream">The idea</h4>
          <p className="mt-2 text-pretty text-[16px] leading-relaxed text-ink-soft">{brief.concept}</p>
          {brief.notes.map((n) => (
            <p key={n} className="mt-3 text-[14px] leading-relaxed text-muted">{n}</p>
          ))}
        </div>
        <dl className="grid grid-cols-2 gap-x-6 gap-y-3 self-start">
          {brief.axes.map(([k, v]) => (
            <div key={k}>
              <dt className="font-mono text-[12px] text-gate">{k}</dt>
              <dd className="mt-0.5 text-[14px] leading-snug text-cream">{v}</dd>
            </div>
          ))}
        </dl>
      </div>

      <h4 className="mt-10 text-[15px] font-semibold text-cream">Palette, checked for contrast</h4>
      <ul className="mt-3 grid grid-cols-3 gap-3 sm:grid-cols-6">
        {brief.palette.map(([k, v], i) => (
          <li key={k} className="swatch-in" style={{ animationDelay: `${200 + i * 70}ms` }}>
            <span className="block h-14 rounded-lg border border-white/10" style={{ background: v }} />
            <span className="mt-1.5 block font-mono text-[12px] text-ink-soft">{k}</span>
            <span className="block font-mono text-[12px] text-muted">{v}</span>
          </li>
        ))}
      </ul>

      {(brief.photos.length > 0 || brief.svg) && (
        <>
          <h4 className="mt-10 text-[15px] font-semibold text-cream">{brief.photos.length > 0 ? "Photos for this page" : "Art from the brief"}</h4>
          <ul className="mt-3 grid gap-4 sm:grid-cols-2">
            {brief.photos.map((p) => (
              <li key={p.url}>
                {/* eslint-disable-next-line @next/next/no-img-element -- remote photo, any host */}
                <img src={p.url} alt={`Photo suggested for ${product}`} width={p.width || 1200} height={p.height || 800} loading="lazy" className="aspect-[3/2] w-full rounded-xl object-cover" />
                <p className="mt-1.5 text-[12px] text-muted">
                  {p.source ? (
                    <a href={p.source} target="_blank" rel="noopener noreferrer" className="link-quiet">
                      {p.credit}<span className="sr-only"> (opens in a new tab)</span>
                    </a>
                  ) : (
                    p.credit
                  )}
                </p>
              </li>
            ))}
            {brief.photos.length === 0 && brief.svg && (
              <li className="rounded-xl p-6" style={{ background: bg }}>
                {/* eslint-disable-next-line @next/next/no-img-element -- data URL keeps the brief's SVG from running script */}
                <img src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(brief.svg)}`} alt="SVG art from the brief" width={600} height={400} className="h-auto w-full" />
              </li>
            )}
          </ul>
        </>
      )}

      <details className="mt-10 rounded-xl border border-gate/20 bg-black/40">
        <summary className="cursor-pointer px-4 py-3 text-[15px] font-medium text-cream transition-colors hover:text-gate">Full brief for your agent (JSON)</summary>
        <pre className="max-h-[28rem] overflow-auto border-t border-gate/15 p-4 font-mono text-[12px] leading-relaxed whitespace-pre-wrap break-words text-ink-soft">
          {JSON.stringify(brief.raw, null, 2)}
        </pre>
      </details>
    </div>
  );
}

export default function TryBrief() {
  const [product, setProduct] = useState("");
  const [style, setStyle] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<{ brief: Brief; product: string } | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const text = product.trim();
    if (text.length < 2) {
      setError("Say what the page is for, in a few words.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      setResult({ brief: await requestBrief(text, style), product: text });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section id="try" aria-labelledby="try-title" className="mx-auto max-w-6xl scroll-mt-24 px-5 pb-24">
      <div className="glass-deep rounded-3xl p-6 sm:p-10">
        <h2 id="try-title" className="display-wide font-display text-[30px] font-extrabold leading-[1] tracking-[-0.04em] text-cream sm:text-[44px]">
          Try a brief
        </h2>
        <p className="mt-3 max-w-2xl text-[17px] leading-relaxed text-ink-soft">
          This is what your agent gets before it writes a line. Nothing to install.
        </p>
        <form onSubmit={submit} className="mt-7 grid gap-4 md:grid-cols-[1fr_15rem_auto] md:items-end">
          <label className="block">
            <span className="mb-2 block text-[14px] font-medium text-cream">What is the page for?</span>
            <input
              value={product}
              onChange={(e) => setProduct(e.target.value)}
              maxLength={300}
              placeholder="A sourdough bakery in Leeds"
              className={field}
            />
          </label>
          <label className="block">
            <span className="mb-2 block text-[14px] font-medium text-cream">Style</span>
            <select value={style} onChange={(e) => setStyle(e.target.value)} className={field}>
              <option value="">Let Polira pick</option>
              {STYLES.map(([k, label]) => (
                <option key={k} value={k}>{label}</option>
              ))}
            </select>
          </label>
          <button
            type="submit"
            disabled={busy}
            className="btn-press h-[50px] rounded-xl bg-gate px-6 text-[16px] font-bold text-black hover:bg-cream disabled:opacity-60"
          >
            {busy ? "Writing the brief…" : "Get a brief"}
          </button>
        </form>
        {error && <p role="alert" className="mt-4 text-[15px] text-verdict-hallucinated">{error}</p>}
        {result && <Result key={result.brief.genomeId} brief={result.brief} product={result.product} />}
      </div>
    </section>
  );
}
