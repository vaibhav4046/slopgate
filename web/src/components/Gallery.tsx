import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import BeforeAfterSlider from "@/components/BeforeAfterSlider";
import ProofStats from "@/components/ProofStats";

/** The home page leads with accessibility; the design pairs are condensed to a few. */
const SHOWN = 6;

interface Entry {
  id: string;
  title: string;
  prompt: string;
  beforeLabel: string;
  afterLabel: string;
  madeWith: string;
  beforeImg: string;
  afterImg: string;
  video: string;
  previewUrl: string;
  designBefore: number | null;
  designAfter: number | null;
  date: string;
}

const PUBLIC_DIR = path.join(process.cwd(), "public");
const MANIFEST = path.join(PUBLIC_DIR, "gallery", "manifest.json");

const str = (v: unknown): string => (typeof v === "string" ? v : "");
const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);

/** Only paths inside public/ count, and only when the file is really there. */
function fileExists(rel: string): boolean {
  if (!rel.startsWith("/") || rel.includes("..")) return false;
  return existsSync(path.join(PUBLIC_DIR, rel));
}

function readManifest(): unknown {
  try {
    return JSON.parse(readFileSync(MANIFEST, "utf8"));
  } catch {
    return null;
  }
}

function readEntries(raw: unknown): Entry[] {
  const list = Array.isArray(raw) ? raw : raw && typeof raw === "object" && Array.isArray((raw as { entries?: unknown }).entries) ? (raw as { entries: unknown[] }).entries : [];
  const isProduction = process.env.NODE_ENV === "production";
  const entries: Entry[] = [];
  for (const item of list) {
    if (!item || typeof item !== "object") continue;
    const o = item as Record<string, unknown>;
    if (o.draft === true && isProduction) continue;
    const entry: Entry = {
      id: str(o.id),
      title: str(o.title),
      prompt: str(o.prompt),
      beforeLabel: str(o.before_label) || "Before",
      afterLabel: str(o.after_label) || "After",
      madeWith: str(o.made_with),
      beforeImg: str(o.before_img),
      afterImg: str(o.after_img),
      video: str(o.video),
      previewUrl: str(o.preview_url),
      designBefore: num(o.design_before),
      designAfter: num(o.design_after),
      date: str(o.date),
    };
    if (entry.id && entry.title && fileExists(entry.beforeImg) && fileExists(entry.afterImg)) entries.push(entry);
  }
  return entries;
}

function formatDate(date: string): string {
  const d = new Date(date);
  return Number.isNaN(d.getTime()) ? date : d.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
}

function safeLink(url: string): string | null {
  try {
    const u = new URL(url);
    return u.protocol === "https:" || u.protocol === "http:" ? u.href : null;
  } catch {
    return null;
  }
}

function Card({ entry }: { entry: Entry }) {
  const link = safeLink(entry.previewUrl);
  const hasVideo = fileExists(entry.video);
  const scores = entry.designBefore !== null || entry.designAfter !== null;
  return (
    <li className="glass flex flex-col rounded-2xl p-4 text-left">
      {hasVideo ? (
        <video
          className="aspect-[16/10] w-full rounded-xl bg-black object-cover"
          controls
          muted
          playsInline
          preload="none"
          poster={entry.afterImg}
          aria-label={`Video of the rebuild: ${entry.title}`}
        >
          <source src={entry.video} />
        </video>
      ) : (
        <BeforeAfterSlider title={entry.title} before={entry.beforeImg} after={entry.afterImg} beforeLabel={entry.beforeLabel} afterLabel={entry.afterLabel} />
      )}
      <h3 className="mt-4 font-display text-[20px] font-semibold tracking-tight text-cream">{entry.title}</h3>
      {entry.prompt && <p className="mt-1 text-pretty font-mono text-[12px] leading-relaxed text-muted">&ldquo;{entry.prompt}&rdquo;</p>}
      <p className="mt-1 text-[14px] text-ink-soft">
        {entry.madeWith && <>Made with {entry.madeWith}. </>}
        {entry.date && <>{formatDate(entry.date)}.</>}
      </p>
      {scores && (
        <p className="mt-1 text-[14px] text-ink-soft">
          Design score: {entry.designBefore ?? "n/a"} → {entry.designAfter ?? "n/a"}.
        </p>
      )}
      {link && (
        <a href={link} target="_blank" rel="noopener noreferrer" className="mt-3 text-[14px] font-medium text-gate underline decoration-gate/40 underline-offset-4 hover:decoration-gate">
          See the live page<span className="sr-only"> (opens in a new tab)</span>
        </a>
      )}
    </li>
  );
}

/** Proof: same model, same request, without and with Polira. Everything shown comes from public/gallery/manifest.json; no entries, no section. */
export default function Gallery() {
  const raw = readManifest();
  const entries = readEntries(raw);
  if (entries.length === 0) return null;
  return (
    <section id="design-results" aria-labelledby="gallery-title" className="relative mx-auto max-w-6xl scroll-mt-24 px-5 pb-24">
      <h2 id="gallery-title" className="display-wide max-w-3xl font-display text-[30px] font-extrabold leading-[1] tracking-[-0.04em] text-cream sm:text-[44px]">
        It also stops them <span className="text-gate">looking the same.</span>
      </h2>
      <p className="mt-4 max-w-[62ch] text-pretty text-[17px] leading-relaxed text-ink-soft">
        The design side, measured on the same 24 requests: Claude Haiku built each page on its own, then redesigned it with Polira. Drag the line to compare. The method and every number are in docs/AB-RESULTS.md.
      </p>
      <ProofStats />
      <ul className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
        {entries.slice(0, SHOWN).map((e) => (
          <Card key={e.id} entry={e} />
        ))}
      </ul>
      {entries.length > SHOWN && (
        <p className="mt-6 text-[14px] text-muted">
          {SHOWN} of {entries.length} pairs shown here. The method and full results are in{" "}
          <a className="link-quiet text-ink-soft" href="https://github.com/vaibhav4046/slopgate/blob/main/docs/AB-RESULTS.md" target="_blank" rel="noopener noreferrer">
            docs/AB-RESULTS.md<span className="sr-only"> (opens in a new tab)</span>
          </a>
          .
        </p>
      )}
    </section>
  );
}
