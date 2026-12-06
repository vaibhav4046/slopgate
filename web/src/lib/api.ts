/** Client for the Polira broker: POST /api/v1/fix and POST /api/v1/feedback. */

export const API_BASE = (process.env.NEXT_PUBLIC_SLOPGATE_API_URL || "https://slopgate-api.vercel.app").replace(/\/$/, "");

/** Longest we wait for a rebuild before telling the person it timed out. */
const FIX_TIMEOUT_MS = 150_000;
const FEEDBACK_TIMEOUT_MS = 20_000;

export type FixInput = { url: string; html?: never } | { html: string; url?: never };

/** Where the page came from, so the result can offer a fair before view. */
export type Source = { kind: "url"; address: string } | { kind: "html" };

export interface RemovedItem {
  text: string;
  reason: string;
}

export interface FixResult {
  id: string;
  previewUrl: string;
  downloadUrl: string;
  /** The original page as the broker stored it. Used when the person pasted the page. */
  beforeUrl: string;
  name: string;
  direction: { key: string; label: string; mood: string };
  before: { slopScore: number | null; designScore: number | null };
  after: { slopScore: number | null; designScore: number | null };
  removed: RemovedItem[];
  needsHuman: string[];
  fixed: string[];
  variation: number;
  /** keep = same layout, restyled; new = rebuilt from the page's own words. */
  mode: "keep" | "new";
  /** Short code that carries this look to the next site. Empty when the broker sends none. */
  style: string;
}

/** A failure the UI can show as is: the message is always safe to display. */
export class ApiError extends Error {
  constructor(message: string, readonly kind: "input" | "busy" | "server" | "network" | "reply") {
    super(message);
  }
}

const str = (v: unknown, fallback = ""): string => (typeof v === "string" ? v : fallback);
const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);
const strList = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === "string" && x.trim() !== "") : []);
const obj = (v: unknown): Record<string, unknown> => (v && typeof v === "object" && !Array.isArray(v) ? (v as Record<string, unknown>) : {});

function removedItem(raw: unknown): RemovedItem | null {
  if (typeof raw === "string") return raw.trim() ? { text: raw, reason: "" } : null;
  const o = obj(raw);
  const text = str(o.text) || str(o.claim) || str(o.line) || str(o.message);
  return text ? { text, reason: str(o.reason) || str(o.why) } : null;
}

/** Only http(s) addresses may reach an iframe or a link. */
function safeHttpUrl(raw: string): URL | null {
  try {
    const u = new URL(raw);
    return u.protocol === "https:" || u.protocol === "http:" ? u : null;
  } catch {
    return null;
  }
}

export function normalizeFix(raw: unknown): FixResult {
  const o = obj(raw);
  const preview = safeHttpUrl(str(o.preview_url));
  const id = str(o.id);
  if (!preview || !id) throw new ApiError("The reply from Polira was incomplete. Please try again.", "reply");
  const sibling = (suffix: string): string => {
    const u = new URL(preview.href);
    u.pathname = `${u.pathname.replace(/\/$/, "")}/${suffix}`;
    return u.href;
  };
  const dir = obj(o.direction);
  const before = obj(o.before);
  const after = obj(o.after);
  return {
    id,
    previewUrl: preview.href,
    downloadUrl: sibling("download"),
    beforeUrl: sibling("before"),
    name: str(o.name, "Your page"),
    direction: { key: str(dir.key), label: str(dir.label), mood: str(dir.mood) },
    before: { slopScore: num(before.slop_score), designScore: num(before.design_score) },
    after: { slopScore: num(after.slop_score), designScore: num(after.design_score) },
    removed: (Array.isArray(o.removed) ? o.removed : []).map(removedItem).filter((x): x is RemovedItem => x !== null),
    needsHuman: strList(o.needs_human),
    fixed: strList(o.fixed),
    variation: Math.max(0, Math.trunc(num(o.variation) ?? 0)),
    mode: o.mode === "keep" ? "keep" : "new",
    style: str(o.style),
  };
}

async function detailOf(res: Response): Promise<string> {
  try {
    const body = obj(await res.json());
    return typeof body.detail === "string" ? body.detail : "";
  } catch {
    return "";
  }
}

async function post(path: string, body: unknown, timeoutMs: number): Promise<Response> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    return await fetch(`${API_BASE}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: ctrl.signal,
    });
  } catch (e) {
    const timedOut = e instanceof DOMException && e.name === "AbortError";
    throw new ApiError(
      timedOut
        ? "This is taking longer than expected, so we stopped. Please try again."
        : "We could not reach Polira. Check your connection and try again.",
      "network",
    );
  } finally {
    clearTimeout(timer);
  }
}

async function failure(res: Response): Promise<ApiError> {
  const detail = await detailOf(res);
  if (res.status === 429) {
    return new ApiError(detail || "Too many requests right now. Wait a minute and try again.", "busy");
  }
  if (res.status >= 400 && res.status < 500) {
    return new ApiError(detail || "We could not use that. Check the address and try again.", "input");
  }
  return new ApiError("Something went wrong on our side. Nothing was lost. Please try again in a moment.", "server");
}

export async function requestFix(input: FixInput, variation = 0, style = ""): Promise<FixResult> {
  const res = await post("/api/v1/fix", { ...input, variation, ...(style ? { style } : {}) }, FIX_TIMEOUT_MS);
  if (!res.ok) throw await failure(res);
  let json: unknown;
  try {
    json = await res.json();
  } catch {
    throw new ApiError("The reply from Polira was incomplete. Please try again.", "reply");
  }
  return normalizeFix(json);
}

export async function sendRating(buildId: string, rating: number): Promise<void> {
  const res = await post("/api/v1/feedback", { build_id: buildId, rating }, FEEDBACK_TIMEOUT_MS);
  if (!res.ok) throw await failure(res);
}

export interface HumanizeChange {
  before: string;
  after: string;
  reason: string;
}

export interface HumanizeFlag {
  text: string;
  note: string;
}

export interface Humanized {
  text: string;
  changes: HumanizeChange[];
  flags: HumanizeFlag[];
  readability: { before: number | null; after: number | null };
}

/** A reading score arrives as a number or as {flesch, ...}; show the Flesch reading ease. */
function readingScore(v: unknown): number | null {
  return typeof v === "number" ? num(v) : num(obj(v).flesch);
}

function normalizeHumanized(raw: unknown): Humanized {
  const o = obj(raw);
  const read = obj(o.readability);
  const changes = (Array.isArray(o.changes) ? o.changes : [])
    .map((c) => {
      const x = obj(c);
      return { before: str(x.before), after: str(x.after), reason: str(x.reason) };
    })
    .filter((c) => c.before || c.after);
  const flags = (Array.isArray(o.flags) ? o.flags : [])
    .map((f) => {
      const x = obj(f);
      return { text: str(x.text), note: str(x.note) };
    })
    .filter((f) => f.text);
  return {
    text: str(o.text),
    changes,
    flags,
    readability: { before: readingScore(read.before), after: readingScore(read.after) },
  };
}

let humanizeProbe: Promise<boolean> | null = null;

/** The writing tool is optional. It is shown only when the endpoint answers 200 to a tiny test sentence. */
export function humanizeAvailable(): Promise<boolean> {
  humanizeProbe ??= post("/api/v1/humanize", { text: "Check." }, 10_000).then(
    (res) => res.ok,
    () => {
      humanizeProbe = null; // a network blip should not hide the feature for the whole visit
      return false;
    },
  );
  return humanizeProbe;
}

export async function humanizeText(text: string): Promise<Humanized> {
  const res = await post("/api/v1/humanize", { text }, FIX_TIMEOUT_MS);
  if (!res.ok) throw await failure(res);
  try {
    return normalizeHumanized(await res.json());
  } catch {
    throw new ApiError("The reply from Polira was incomplete. Please try again.", "reply");
  }
}
