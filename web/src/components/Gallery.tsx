import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import BeforeAfterSlider from "@/components/BeforeAfterSlider";

interface Entry {
  id: string;
  title: string;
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

function readEntries(): Entry[] {
  let raw: unknown;
  try {
    raw = JSON.parse(readFileSync(MANIFEST, "utf8"));
  } catch {
    return [];
  }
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
        <BeforeAfterSlider title={entry.title} before={entry.beforeImg} after={entry.afterImg} />
      )}
      <h3 className="mt-4 font-display text-[20px] font-semibold tracking-tight text-cream">{entry.title}</h3>
      <p className="mt-1 text-[14px] text-ink-soft">
        {entry.madeWith && <>Made with {entry.madeWith}. </>}
        {entry.date && <>{formatDate(entry.date)}.</>}
      </p>
      {scores && (
        <p className="mt-1 text-[14px] text-ink-soft">
          Design score: {entry.designBefore ?? "n/a"} before, {entry.designAfter ?? "n/a"} after.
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

/** Before and after examples. Everything shown comes from public/gallery/manifest.json; no entries, no section. */
export default function Gallery() {
  const entries = readEntries();
  if (entries.length === 0) return null;
  return (
    <section aria-labelledby="gallery-title" className="relative mx-auto mt-16 max-w-5xl border-t border-gate/20 pt-12 text-center">
      <h2 id="gallery-title" className="font-display text-[28px] font-bold tracking-tight text-cream sm:text-[34px]">
        Before and after
      </h2>
      <p className="mx-auto mt-2 max-w-lg text-[16px] text-ink-soft">Drag the line to compare. Each card says what it was made with.</p>
      <ul className="mt-8 grid gap-5 sm:grid-cols-2">
        {entries.map((e) => (
          <Card key={e.id} entry={e} />
        ))}
      </ul>
    </section>
  );
}
