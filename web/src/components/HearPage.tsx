"use client";

import { useEffect, useRef, useState } from "react";
import { ApiError, requestHearing, type Hearing } from "@/lib/api";

/**
 * "Hear your page": a sample page Claude Haiku built (alone, or with Polira) in a sandboxed frame, and beside
 * it what a screen reader would announce, from POST /api/v1/hear. The frame has sandbox="" (no scripts, no
 * forms, no top navigation). Speech only ever starts from a click on Listen.
 */

const SAMPLES = [
  { id: "spokechain", name: "Spoke & Chain", prompt: "Build a landing page for a bike repair shop called Spoke & Chain." },
  { id: "emberoak", name: "Ember & Oak", prompt: "Build a homepage for a specialty coffee roaster called Ember & Oak." },
] as const;
type SampleId = (typeof SAMPLES)[number]["id"];

const MODES = [
  { id: "alone", label: "Haiku alone" },
  { id: "polira", label: "With Polira" },
] as const;
type Mode = (typeof MODES)[number]["id"];

/** Filter ids match the <filter> elements in VisionFilters below; "blur" is a plain CSS blur. */
const VISIONS = [
  { id: "none", label: "Typical vision", css: "none" },
  { id: "protan", label: "Protanopia (no red cones)", css: "url(#cvd-protan)" },
  { id: "deutan", label: "Deuteranopia (no green cones)", css: "url(#cvd-deutan)" },
  { id: "tritan", label: "Tritanopia (no blue cones)", css: "url(#cvd-tritan)" },
  { id: "achroma", label: "Achromatopsia (no colour)", css: "url(#cvd-achroma)" },
  { id: "blur", label: "Low vision (blur)", css: "blur(2.5px)" },
] as const;
type Vision = (typeof VISIONS)[number]["id"];

/** Lines arrive one after another, as if read; past this many the rest appear together. */
const READ_STEP_MS = 70;
const READ_MAX_STAGGER = 40;

/**
 * Colour-vision deficiency simulation, severity 1.0, from Machado, Oliveira and Fernandes (2009),
 * "A Physiologically-based Model for Simulation of Color Vision Deficiency", IEEE TVCG 15(6), table of
 * matrices at https://www.inf.ufrgs.br/~oliveira/pubs_files/CVD_Simulation/CVD_Simulation.html.
 * The matrices apply to linear RGB, which is SVG's default color-interpolation-filters. Achromatopsia uses
 * Rec. 709 luminance weights. These are simulations, not a substitute for testing with people.
 */
const CVD: Record<string, string> = {
  "cvd-protan": "0.152286 1.052583 -0.204868 0 0  0.114503 0.786281 0.099216 0 0  -0.003882 -0.048116 1.051998 0 0  0 0 0 1 0",
  "cvd-deutan": "0.367322 0.860646 -0.227968 0 0  0.280085 0.672501 0.047413 0 0  -0.011820 0.042940 0.968881 0 0  0 0 0 1 0",
  "cvd-tritan": "1.255528 -0.076749 -0.178779 0 0  -0.078411 0.930809 0.147602 0 0  0.004733 0.691367 0.303900 0 0  0 0 0 1 0",
  "cvd-achroma": "0.2126 0.7152 0.0722 0 0  0.2126 0.7152 0.0722 0 0  0.2126 0.7152 0.0722 0 0  0 0 0 1 0",
};

function VisionFilters() {
  return (
    <svg aria-hidden width="0" height="0" className="absolute">
      {Object.entries(CVD).map(([id, values]) => (
        <filter key={id} id={id} colorInterpolationFilters="linearRGB">
          <feColorMatrix type="matrix" values={values} />
        </filter>
      ))}
    </svg>
  );
}

/** A segmented control built on native radios, so arrow keys, focus and checked state come from the browser. */
function Segmented<T extends string>({ legend, name, value, options, onChange }: {
  legend: string;
  name: string;
  value: T;
  options: readonly { id: T; label: string }[];
  onChange: (v: T) => void;
}) {
  return (
    <fieldset className="min-w-0">
      <legend className="mb-2 font-mono text-[11px] uppercase tracking-[0.14em] text-gate">{legend}</legend>
      <div className="inline-flex rounded-full border border-gate/30 bg-black/40 p-1">
        {options.map((o) => (
          <label key={o.id} className="relative">
            <input type="radio" name={name} value={o.id} checked={value === o.id} onChange={() => onChange(o.id)} className="peer sr-only" />
            <span className="seg-option block cursor-pointer rounded-full px-4 py-2 text-[14px] font-semibold text-ink-soft transition-colors peer-checked:bg-gate peer-checked:text-black hover:text-cream peer-checked:hover:text-black">
              {o.label}
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

/** The sample at the pane's own width (its responsive layout), with the chosen vision filter on the frame. */
function Preview({ src, title, vision }: { src: string; title: string; vision: Vision }) {
  const css = VISIONS.find((v) => v.id === vision)?.css ?? "none";
  return (
    <div className="h-[460px] overflow-hidden rounded-2xl border border-gate/25 bg-white sm:h-[560px]">
      <iframe key={src} src={src} title={title} sandbox="" referrerPolicy="no-referrer" className="block h-full w-full border-0" style={{ filter: css }} />
    </div>
  );
}

type Status = { state: "idle" | "loading" } | { state: "done"; data: Hearing; source: string } | { state: "error"; message: string };

function Transcript({ status }: { status: Status }) {
  if (status.state === "error") {
    return (
      <p role="alert" className="rounded-xl border border-verdict-unconfirmed/50 bg-black/40 p-4 text-[15px] leading-relaxed text-cream">
        {status.message}
      </p>
    );
  }
  if (status.state !== "done") {
    return (
      <div className="space-y-2" aria-hidden>
        {[90, 70, 82, 55, 76, 64].map((w, i) => (
          <div key={i} className="skeleton h-4 rounded" style={{ width: `${w}%` }} />
        ))}
      </div>
    );
  }
  const { data } = status;
  if (data.lines.length === 0) return <p className="text-[15px] text-ink-soft">A screen reader found nothing to announce on this page.</p>;
  return (
    <ol className="space-y-1.5 font-mono text-[13px] leading-relaxed">
      {data.lines.map((l, i) => (
        <li
          key={i}
          className={`hear-line rounded-md px-2.5 py-1.5 ${l.issue ? "border-l-2 border-verdict-unconfirmed bg-verdict-unconfirmed/10" : ""}`}
          style={{ animationDelay: `${Math.min(i, READ_MAX_STAGGER) * READ_STEP_MS}ms` }}
        >
          <span className="mr-2 inline-block min-w-[5.5rem] text-[11px] uppercase tracking-[0.12em] text-muted">{l.kind}</span>
          <span className="text-cream">{l.spoken || "(nothing announced)"}</span>
          {l.issue && (
            <span className="mt-1 block font-sans text-[13px] text-verdict-unconfirmed">
              {l.wcag && <span className="mr-2 font-mono font-semibold">WCAG {l.wcag}</span>}
              {l.issue}
            </span>
          )}
        </li>
      ))}
    </ol>
  );
}

/**
 * Rendered only once a transcript exists (never on the server), keyed by it so a new transcript starts fresh.
 * Built-in samples carry a pre-recorded natural voice (scripts/gen_sample_voice.py); anything else, or a file
 * that fails to play, uses the browser's own speech.
 */
function ListenButtons({ text, lang, audio }: { text: string; lang: string | null; audio?: string }) {
  const [speaking, setSpeaking] = useState(false);
  const [canSpeak] = useState(() => typeof window !== "undefined" && "speechSynthesis" in window);
  const player = useRef<HTMLAudioElement | null>(null);
  useEffect(() => {
    const a = player.current;
    if (canSpeak) window.speechSynthesis.cancel(); // a new transcript stops the old one
    return () => {
      a?.pause();
      if (canSpeak) window.speechSynthesis.cancel();
    };
  }, [canSpeak]);
  if ((!canSpeak && !audio) || !text) return null;
  const speakWithBrowser = () => {
    if (!canSpeak) return setSpeaking(false);
    const synth = window.speechSynthesis;
    synth.cancel();
    const u = new SpeechSynthesisUtterance(text);
    if (lang) u.lang = lang;
    u.onend = () => setSpeaking(false);
    u.onerror = () => setSpeaking(false);
    synth.speak(u);
    setSpeaking(true);
  };
  const listen = () => {
    const a = player.current;
    if (!audio || !a) return speakWithBrowser();
    setSpeaking(true);
    a.play().catch(speakWithBrowser);
  };
  const stop = () => {
    player.current?.pause();
    player.current?.load(); // back to the start for the next Listen
    if (canSpeak) window.speechSynthesis.cancel();
    setSpeaking(false);
  };
  return (
    <div className="flex flex-col items-end gap-1">
    <div className="flex items-center gap-2">
      <button type="button" onClick={listen} disabled={speaking} className="btn-press rounded-full bg-gate px-4 py-2 text-[14px] font-bold text-black hover:bg-cream disabled:opacity-60">
        Listen
      </button>
      <button type="button" onClick={stop} disabled={!speaking} className="btn-press rounded-full border border-gate/50 px-4 py-2 text-[14px] font-semibold text-gate hover:border-gate disabled:opacity-60">
        Stop
      </button>
    </div>
    {audio && (
      <>
        <audio ref={player} src={audio} preload="none" onEnded={() => setSpeaking(false)} onError={speakWithBrowser} />
        <p className="text-[12px] text-muted">Natural voice (ElevenLabs) reads the top of the page.</p>
      </>
    )}
    </div>
  );
}

function errorText(e: unknown): string {
  return e instanceof ApiError ? e.message : "Something went wrong. Please try again.";
}

type Entry = { ok: true; data: Hearing } | { ok: false; message: string };
const BAD_URL = "Enter a full address that starts with https://";

async function hearSample(src: string): Promise<Hearing> {
  const res = await fetch(src);
  if (!res.ok) throw new ApiError("The sample page could not be loaded.", "network");
  return requestHearing({ html: await res.text() });
}

export default function HearPage() {
  const [sample, setSample] = useState<SampleId>("spokechain");
  const [mode, setMode] = useState<Mode>("alone");
  const [vision, setVision] = useState<Vision>("none");
  const [url, setUrl] = useState("");
  /** Answers by key (sample path or "url:..."). Failed answers are dropped when the reader moves on, so they are asked again. */
  const [results, setResults] = useState<Record<string, Entry>>({});
  const [own, setOwn] = useState<{ key: string; source: string } | null>(null);
  const [urlError, setUrlError] = useState<string | null>(null);
  /** Keys asked for or answered: each page is posted once per visit. */
  const asked = useRef(new Set<string>());

  const current = SAMPLES.find((s) => s.id === sample)!;
  const src = `/samples/${sample}-${mode}.html`;
  const who = mode === "alone" ? "Claude Haiku alone" : "Claude Haiku with Polira";
  const sampleSource = `${current.name}, built by ${who}`;

  const load = (key: string, fn: () => Promise<Hearing>) => {
    if (asked.current.has(key)) return;
    asked.current.add(key);
    fn().then(
      (data) => setResults((r) => ({ ...r, [key]: { ok: true, data } })),
      (e: unknown) => {
        asked.current.delete(key); // allow a retry
        setResults((r) => ({ ...r, [key]: { ok: false, message: errorText(e) } }));
      },
    );
  };

  useEffect(() => {
    load(src, () => hearSample(src));
  }, [src]);

  const dropFailures = (r: Record<string, Entry>) => Object.fromEntries(Object.entries(r).filter(([, e]) => e.ok));
  const pick = <T,>(set: (v: T) => void) => (v: T) => {
    setOwn(null);
    setUrlError(null);
    setResults(dropFailures);
    set(v);
  };

  const submitUrl = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    let parsed: URL | null = null;
    try {
      parsed = new URL(url.trim());
    } catch {
      parsed = null;
    }
    if (!parsed || (parsed.protocol !== "https:" && parsed.protocol !== "http:")) return setUrlError(BAD_URL);
    const href = parsed.href;
    const key = `url:${href}`;
    setUrlError(null);
    setResults(dropFailures);
    setOwn({ key, source: `Your page: ${parsed.host}` });
    load(key, () => requestHearing({ url: href }));
  };

  const entry = results[own?.key ?? src];
  const status: Status = urlError
    ? { state: "error", message: urlError }
    : !entry
      ? { state: "loading" }
      : entry.ok
        ? { state: "done", data: entry.data, source: own?.source ?? sampleSource }
        : { state: "error", message: entry.message };
  const done = status.state === "done" ? status : null;
  const announce =
    status.state === "loading" ? "Reading the page." : done ? `Transcript ready: ${done.data.issues} ${done.data.issues === 1 ? "problem" : "problems"} found.` : "";

  return (
    <section id="hear" aria-labelledby="hear-title" className="mx-auto max-w-6xl scroll-mt-24 px-5 pb-24">
      <VisionFilters />
      <h2 id="hear-title" className="display-wide max-w-3xl font-display text-[34px] font-extrabold leading-[1] tracking-[-0.04em] text-cream sm:text-[52px]">
        Hear your <span className="text-gate">page.</span>
      </h2>
      <p className="mt-4 max-w-[62ch] text-pretty text-[17px] leading-relaxed text-ink-soft">
        Left, a page Claude Haiku built from one sentence. Right, what a screen reader says on it, line by line, with every place a blind visitor gets stuck. Switch to
        the page it built with Polira and listen again.
      </p>

      <div className="mt-8 flex flex-wrap items-end gap-x-8 gap-y-5">
        <Segmented legend="Request" name="hear-sample" value={sample} options={SAMPLES.map((s) => ({ id: s.id, label: s.name }))} onChange={pick(setSample)} />
        <Segmented legend="Built by" name="hear-mode" value={mode} options={MODES} onChange={pick(setMode)} />
        <div className="min-w-0">
          <label htmlFor="hear-vision" className="mb-2 block font-mono text-[11px] uppercase tracking-[0.14em] text-gate">
            See it their way (simulation)
          </label>
          <select
            id="hear-vision"
            value={vision}
            onChange={(e) => setVision(e.target.value as Vision)}
            className="rounded-full border border-gate/30 bg-black/60 px-4 py-2.5 text-[14px] font-semibold text-cream hover:border-gate/60"
          >
            {VISIONS.map((v) => (
              <option key={v.id} value={v.id}>{v.label}</option>
            ))}
          </select>
        </div>
      </div>
      <p className="mt-4 text-[14px] text-muted">
        Request: <q className="text-ink-soft">{current.prompt}</q>
      </p>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <div>
          <Preview src={src} title={`Preview of the ${sampleSource} (static, scripts off)`} vision={vision} />
          <p className="mt-2 text-[13px] leading-relaxed text-muted">
            Static copy, scripts off.{vision !== "none" && " Colours are simulated with the Machado et al. (2009) model; real vision varies."}
          </p>
        </div>

        <div className="glass flex min-w-0 flex-col rounded-2xl p-5">
          <div className="flex flex-wrap items-start justify-between gap-4 border-b border-gate/15 pb-4">
            <div className="min-w-0">
              <p className="text-[13px] text-muted">{done ? done.source : status.state === "error" ? "No transcript" : "Reading the page..."}</p>
              {done && (
                <p className="mt-1 flex items-baseline gap-3">
                  <span className={`font-display text-[44px] font-extrabold leading-none tracking-[-0.04em] ${done.data.issues > 0 ? "text-verdict-unconfirmed" : "text-verdict-confirmed"}`}>
                    {done.data.issues}
                  </span>
                  <span className="text-[15px] text-cream">{done.data.issues === 1 ? "place a screen reader user gets stuck" : "places a screen reader user gets stuck"}</span>
                </p>
              )}
            </div>
            {done && <ListenButtons key={done.source} text={done.data.spokenText} lang={done.data.lang} audio={own ? undefined : `/samples/voice/${sample}-${mode}.mp3`} />}
          </div>
          {done?.data.summary && <p className="mt-3 text-pretty text-[14px] leading-relaxed text-ink-soft">{done.data.summary}</p>}
          <div tabIndex={0} role="region" aria-label="Screen reader transcript" className="hear-scroll mt-4 max-h-[420px] min-h-[200px] flex-1 overflow-y-auto pr-1">
            <Transcript key={done ? `${done.source}-${done.data.lines.length}` : status.state} status={status} />
          </div>
          <p className="sr-only" aria-live="polite">{announce}</p>
        </div>
      </div>

      <form onSubmit={submitUrl} className="mt-8 flex max-w-2xl flex-col gap-3 sm:flex-row sm:items-end">
        <div className="min-w-0 flex-1">
          <label htmlFor="hear-url" className="mb-2 block text-[15px] font-semibold text-cream">Or hear a page of your own</label>
          <input
            id="hear-url"
            type="url"
            inputMode="url"
            autoComplete="url"
            placeholder="https://example.com"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            className="w-full rounded-full border border-gate/30 bg-black/60 px-5 py-3 text-[16px] text-cream placeholder:text-muted hover:border-gate/60"
          />
        </div>
        <button type="submit" disabled={own !== null && status.state === "loading"} className="btn-press rounded-full border border-gate/60 px-6 py-3 text-[16px] font-bold text-gate hover:bg-gate hover:text-black disabled:opacity-60">
          Hear it
        </button>
      </form>
      <p className="mt-2 text-[13px] text-muted">The transcript appears above. Only public pages can be read.</p>
    </section>
  );
}
