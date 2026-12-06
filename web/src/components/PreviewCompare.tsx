"use client";

import { useEffect, useState } from "react";
import { ArrowSquareOut, DownloadSimple } from "@phosphor-icons/react";
import type { FixResult, Source } from "@/lib/api";

/** If a frame has not loaded after this long, point people at the direct link. */
const SLOW_PREVIEW_MS = 12_000;

const BUTTON_PRIMARY =
  "inline-flex items-center justify-center gap-2 rounded-full bg-gate px-5 py-3 text-[15px] font-semibold text-black transition-colors hover:bg-cream active:scale-[0.98]";
const BUTTON_QUIET =
  "inline-flex items-center justify-center gap-2 rounded-full border border-gate/40 px-5 py-3 text-[15px] font-semibold text-cream transition-colors hover:bg-gate hover:text-black active:scale-[0.98]";

function Frame({ url, title }: { url: string; title: string }) {
  const [loaded, setLoaded] = useState(false);
  const [slow, setSlow] = useState(false);

  useEffect(() => {
    if (loaded) return;
    const t = window.setTimeout(() => setSlow(true), SLOW_PREVIEW_MS);
    return () => window.clearTimeout(t);
  }, [loaded]);

  return (
    <div className="relative h-[70svh] min-h-[420px] bg-white">
      {!loaded && (
        <div className="absolute inset-0 z-10 flex flex-col gap-4 bg-[#141413] p-6" role="status">
          <span className="sr-only">Loading the preview</span>
          <span className="skeleton h-8 w-2/5 rounded-lg" />
          <span className="skeleton h-4 w-4/5 rounded" />
          <span className="skeleton h-4 w-3/5 rounded" />
          <span className="skeleton mt-4 h-40 w-full rounded-xl" />
          {slow && <p className="text-[14px] text-ink-soft">The preview is slow to load. You can still open the page in a new tab.</p>}
        </div>
      )}
      <iframe
        src={url}
        title={title}
        sandbox="allow-same-origin"
        referrerPolicy="no-referrer"
        onLoad={() => setLoaded(true)}
        className="h-full w-full border-0"
      />
    </div>
  );
}

/** Sites often refuse to be shown inside another page, so a typed address gets a link card, not a broken frame. */
function OriginalCard({ address }: { address: string }) {
  return (
    <div className="flex h-[70svh] min-h-[420px] flex-col items-start justify-center gap-4 bg-[#141413] p-6 sm:p-10">
      <h3 className="font-display text-[24px] font-semibold tracking-tight text-cream">Your original site</h3>
      <p className="max-w-lg text-[16px] leading-relaxed text-ink-soft">
        Many sites do not allow themselves to be shown inside another page, so we cannot show it here. Open it in a new
        tab and put the two side by side.
      </p>
      <p className="max-w-full break-all font-mono text-[13px] text-muted">{address}</p>
      <a href={address} target="_blank" rel="noopener noreferrer" className={BUTTON_PRIMARY}>
        <ArrowSquareOut weight="bold" className="h-5 w-5" aria-hidden />
        Open your original site<span className="sr-only"> (opens in a new tab)</span>
      </a>
    </div>
  );
}

export default function PreviewCompare({ result, source }: { result: FixResult; source: Source }) {
  const [view, setView] = useState<"after" | "before">("after");
  const showingBefore = view === "before";
  const originalAddress = source.kind === "url" ? source.address : null;
  const shownUrl = showingBefore ? (originalAddress ?? result.beforeUrl) : result.previewUrl;

  const tab = (id: "after" | "before", label: string) => (
    <button
      type="button"
      onClick={() => setView(id)}
      aria-pressed={view === id}
      className={`rounded-full px-4 py-2 text-[14px] font-semibold transition-colors ${
        view === id ? "bg-gate text-black" : "text-cream hover:text-gate"
      }`}
    >
      {label}
    </button>
  );

  return (
    <div>
      <div className="glass-deep overflow-hidden rounded-2xl">
        <div className="flex flex-wrap items-center gap-3 border-b border-gate/20 px-3 py-2.5">
          <div role="group" aria-label="Which version to show" className="flex gap-1 rounded-full border border-gate/30 p-1">
            {tab("before", "Before")}
            {tab("after", "After")}
          </div>
          <span className="min-w-0 flex-1 truncate font-mono text-[11px] text-muted" aria-hidden>
            {shownUrl}
          </span>
        </div>
        {showingBefore && originalAddress ? (
          <OriginalCard address={originalAddress} />
        ) : (
          <Frame
            key={shownUrl}
            url={shownUrl}
            title={showingBefore ? `Your original page, ${result.name}` : `Preview of the fixed version of ${result.name}`}
          />
        )}
      </div>

      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        <section aria-labelledby="keep-original" className="glass rounded-2xl p-5">
          <h3 id="keep-original" className="font-display text-[20px] font-semibold tracking-tight text-cream">
            Keep the original
          </h3>
          <p className="mt-1 text-[15px] leading-relaxed text-ink-soft">Nothing changes. Polira never edits your live site.</p>
          <div className="mt-4">
            <a href={originalAddress ?? result.beforeUrl} target="_blank" rel="noopener noreferrer" className={BUTTON_QUIET}>
              <ArrowSquareOut weight="bold" className="h-5 w-5" aria-hidden />
              Open the original<span className="sr-only"> (opens in a new tab)</span>
            </a>
          </div>
        </section>
        <section aria-labelledby="keep-new" className="glass rounded-2xl border-gate/50 p-5">
          <h3 id="keep-new" className="font-display text-[20px] font-semibold tracking-tight text-cream">
            Keep this version
          </h3>
          <p className="mt-1 text-[15px] leading-relaxed text-ink-soft">Download the file, then put it live yourself.</p>
          <div className="mt-4 flex flex-wrap gap-3">
            <a href={result.downloadUrl} download className={BUTTON_PRIMARY}>
              <DownloadSimple weight="bold" className="h-5 w-5" aria-hidden />
              Download
            </a>
            <a href={result.previewUrl} target="_blank" rel="noopener noreferrer" className={BUTTON_QUIET}>
              <ArrowSquareOut weight="bold" className="h-5 w-5" aria-hidden />
              Open the page<span className="sr-only"> (opens in a new tab)</span>
            </a>
          </div>
        </section>
      </div>
    </div>
  );
}
