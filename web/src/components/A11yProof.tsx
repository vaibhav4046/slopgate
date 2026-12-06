import { readFileSync } from "node:fs";
import path from "node:path";

/**
 * PROOF NUMBERS: read at build time from public/gallery/a11y-stats.json (accessibility) and
 * public/gallery/stats.json (cost row). Update those files, not this component. Missing fields hide.
 */

const BASE_LIMIT = "Automated tools catch only part of WCAG; a clean axe run is not full conformance.";
const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);
const str = (v: unknown): string => (typeof v === "string" ? v : "");
const obj = (v: unknown): Record<string, unknown> => (v && typeof v === "object" && !Array.isArray(v) ? (v as Record<string, unknown>) : {});

function readJson(file: string): Record<string, unknown> {
  try {
    return obj(JSON.parse(readFileSync(path.join(process.cwd(), "public", "gallery", file), "utf8")));
  } catch {
    return {};
  }
}

interface Arm {
  key: string;
  label: string;
  note: string;
  clean: number;
  elements: number;
}

const ARMS: [string, string, string][] = [
  ["alone", "Haiku alone", "builds the page once"],
  ["asked", "Haiku, asked for WCAG AA", "told to meet WCAG 2.2 AA"],
  ["polira", "Haiku with Polira", "same ask, plus Polira's checks"],
];

function readA11y() {
  const raw = readJson("a11y-stats.json");
  const pages = num(raw.pages);
  const arms: Arm[] = ARMS.flatMap(([key, label, note]) => {
    const a = obj(raw[key]);
    const clean = num(a.clean_pages), elements = num(a.failing_elements_per_page);
    return clean === null || elements === null ? [] : [{ key, label, note, clean, elements }];
  });
  const top = obj(raw.top_failure_alone);
  const cost = obj(raw.cost_per_page);
  const h = obj(raw.heldout);
  const r8 = obj(raw.round8);
  const round8 = ["requests", "axe_clean_loop", "axe_clean_polira", "unverifiable_pages_loop", "unverifiable_pages_polira", "unverifiable_pages_loop_shown", "p"].every((k) => num(r8[k]) !== null)
    ? { n: num(r8.requests)!, loopClean: num(r8.axe_clean_loop)!, polClean: num(r8.axe_clean_polira)!, loopUnv: num(r8.unverifiable_pages_loop)!, polUnv: num(r8.unverifiable_pages_polira)!, shownUnv: num(r8.unverifiable_pages_loop_shown)!, p: num(r8.p)! }
    : null;
  const heldout = ["requests", "asked_clean", "axe_loop_clean", "polira_clean", "polira_fixed_clean", "cost_axe_loop", "cost_polira"].every((k) => num(h[k]) !== null)
    ? { n: num(h.requests)!, asked: num(h.asked_clean)!, loop: num(h.axe_loop_clean)!, polira: num(h.polira_clean)!, fixed: num(h.polira_fixed_clean)!, costLoop: num(h.cost_axe_loop)!, costPolira: num(h.cost_polira)! }
    : null;
  return {
    heldout,
    round8,
    pages,
    arms,
    round: num(raw.round),
    measuredWith: str(raw.measured_with),
    limits: str(raw.limits),
    top: str(top.label) && num(top.pages) !== null ? { label: str(top.label), pages: num(top.pages)!, contrast: str(top.rule) === "color-contrast" } : null,
    cost: (num(cost.asked) ?? 0) > 0 && (num(cost.polira) ?? 0) > 0 ? { asked: num(cost.asked)!, polira: num(cost.polira)! } : null,
  };
}

/** One dot per page, lit gold when the page had no serious or critical violation: the hero's dot matrix, as data. */
function PageDots({ clean, pages, highlight }: { clean: number; pages: number; highlight: boolean }) {
  return (
    <div aria-hidden className="grid w-max grid-cols-12 gap-1.5">
      {Array.from({ length: pages }, (_, i) => (
        <span key={i} className={`h-2.5 w-2.5 rounded-full ${i < clean ? (highlight ? "bg-gate" : "bg-cream") : "border border-muted/60"}`} />
      ))}
    </div>
  );
}

export default function A11yProof() {
  const { pages, arms, round, measuredWith, limits, top, cost, heldout, round8 } = readA11y();
  if (!pages || arms.length === 0) return null;
  const maxElements = Math.max(...arms.map((a) => a.elements));
  return (
    <section id="proof" aria-labelledby="proof-title" className="mx-auto max-w-6xl scroll-mt-24 px-5 pb-24">
      <h2 id="proof-title" className="display-wide max-w-3xl font-display text-[34px] font-extrabold leading-[1] tracking-[-0.04em] text-cream sm:text-[52px]">
        Measured, <span className="text-gate">not claimed.</span>
      </h2>
      <p className="mt-4 max-w-[62ch] text-pretty text-[17px] leading-relaxed text-ink-soft">
        Claude Haiku built {pages} pages from {pages} one-line requests (shops, apps, a charity, a conference, a CLI tool). We checked every page with axe-core by Deque, a tool we did not write, at desktop
        and phone sizes. A page counts as clean when axe finds no serious or critical WCAG violation.
      </p>

      <table className="mt-10 w-full border-collapse text-left">
        <caption className="sr-only">Accessibility of {pages} pages built by Claude Haiku: alone, on a second pass, and with Polira{round ? `, round ${round}` : ""}</caption>
        <thead>
          <tr className="border-b border-gate/30 text-[13px] text-muted">
            <th scope="col" className="py-3 pr-4 font-medium">Who built it</th>
            <th scope="col" className="py-3 pr-4 font-medium">Clean pages, of {pages}</th>
            <th scope="col" className="py-3 text-right font-medium sm:text-left">Failing elements per page</th>
          </tr>
        </thead>
        <tbody>
          {arms.map((a) => {
            const best = a.key === "polira";
            return (
              <tr key={a.key} className="border-b border-gate/10 align-top">
                <th scope="row" className="py-5 pr-4 font-normal">
                  <span className={`block text-[16px] font-semibold ${best ? "text-gate" : "text-cream"}`}>{a.label}</span>
                  <span className="mt-0.5 block text-[13px] text-muted">{a.note}</span>
                </th>
                <td className="py-5 pr-4">
                  <span className={`font-display text-[34px] font-extrabold leading-none tracking-[-0.04em] ${best ? "text-gate" : "text-cream"}`}>{a.clean}</span>
                  <span className="ml-1.5 text-[14px] text-muted">of {pages}</span>
                  <div className="mt-3 hidden sm:block">
                    <PageDots clean={a.clean} pages={pages} highlight={best} />
                  </div>
                </td>
                <td className="py-5 text-right sm:text-left">
                  <span className={`font-mono text-[20px] ${best ? "text-gate" : "text-ink-soft"}`}>{a.elements}</span>
                  <div aria-hidden className="mt-3 hidden h-1.5 w-full max-w-[240px] rounded-full bg-white/5 sm:block">
                    <div className={`h-full rounded-full ${best ? "bg-gate" : "bg-muted"}`} style={{ width: `${(a.elements / maxElements) * 100}%` }} />
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>

      <div className="mt-8 grid gap-6 sm:grid-cols-2">
        {top && (
          <p className="text-pretty text-[15px] leading-relaxed text-ink-soft">
            <strong className="font-semibold text-cream">Most common failure</strong> on the pages Haiku built alone: {top.label}, on {top.pages} of {pages}.
            {top.contrast && " That is text too faint for someone with low vision to read."}
          </p>
        )}
        {cost && (
          <p className="text-pretty text-[15px] leading-relaxed text-ink-soft">
            <strong className="font-semibold text-cream">It costs more.</strong> About ${cost.polira.toFixed(2)} per page with Polira against ${cost.asked.toFixed(3)} for
            Haiku asked for WCAG AA on its own, because the agent builds, checks and fixes.
          </p>
        )}
      </div>
      {heldout && (
        <p className="mt-8 max-w-[70ch] text-pretty text-[15px] leading-relaxed text-ink-soft">
          <strong className="font-semibold text-cream">On new requests, a plain checker loop did as well or better.</strong> We tuned Polira on the {pages} requests above, so we also ran {heldout.n} requests written beforehand. Asked for WCAG AA, Haiku left {heldout.asked} pages clean. With a plain axe-core loop, {heldout.loop}. With Polira, {heldout.polira} ({heldout.fixed} after we fixed a fade our own motion code caused; that run is no longer held-out). The axe-core loop cost ${heldout.costLoop.toFixed(3)} a page against ${heldout.costPolira.toFixed(3)} for Polira, and blind design judging showed no preference. Polira&rsquo;s case is one hosted URL with nothing to install, the screen-reader readout and a design direction, not a higher score. Details: docs/AB-RESULTS.md, round 7.
        </p>
      )}
      {round8 && (
        <p className="mt-6 max-w-[70ch] text-pretty text-[15px] leading-relaxed text-ink-soft">
          <strong className="font-semibold text-cream">One more test, plan fixed before the run.</strong> On {round8.n} fresh requests the axe-core loop and Polira both left {round8.loopClean === round8.polClean ? `all ${round8.loopClean}` : `${round8.loopClean} and ${round8.polClean}`} pages with no serious violation. Polira&rsquo;s pages left less contrast that axe-core could not check by itself ({round8.polUnv} of {round8.n} pages had some, against {round8.loopUnv} for the loop). p = {round8.p.toFixed(3)} misses the 0.05 bar we set, and when we showed the axe loop those items too, only {round8.shownUnv} of {round8.n} of its pages had any, at about a third of Polira&rsquo;s cost. So we claim no accuracy edge here. Details: docs/AB-RESULTS.md, round 8.
        </p>
      )}
      <p className="mt-6 max-w-[70ch] text-pretty text-[14px] leading-relaxed text-muted">
        <strong className="font-semibold text-cream">Limits.</strong> {limits.includes("not full conformance") ? limits : `${BASE_LIMIT} ${limits}`.trim()} Judged
        on {pages} pages{round ? ` (round ${round})` : ""}. {measuredWith && <>Measured with {measuredWith}.</>} Numbers from web/public/gallery/a11y-stats.json; the script is benchmarks/ab/axe_measure.py.
      </p>
    </section>
  );
}
