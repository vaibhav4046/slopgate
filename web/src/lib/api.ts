/** Client for the Polira broker: POST /api/v1/brief and POST /api/v1/hear. */

export const API_BASE = (
  process.env.NEXT_PUBLIC_POLIRA_API ||
  process.env.NEXT_PUBLIC_SLOPGATE_API_URL ||
  "https://slopgate-api.vercel.app"
).replace(/\/$/, "");

/** A brief is built on the server in a second or two; photo search can add a few more. */
const BRIEF_TIMEOUT_MS = 45_000;

/** A failure the UI can show as is: the message is always safe to display. */
export class ApiError extends Error {
  constructor(message: string, readonly kind: "input" | "busy" | "server" | "network" | "reply") {
    super(message);
  }
}

const str = (v: unknown): string => (typeof v === "string" ? v : "");
const num = (v: unknown): number => (typeof v === "number" && Number.isFinite(v) ? v : 0);
const obj = (v: unknown): Record<string, unknown> => (v && typeof v === "object" && !Array.isArray(v) ? (v as Record<string, unknown>) : {});

export interface Photo {
  url: string;
  width: number;
  height: number;
  /** Plain-text credit line, tags removed. */
  credit: string;
  /** The photo's source page, when the credit names one. */
  source: string;
}

export interface Brief {
  genomeId: string;
  direction: string;
  concept: string;
  axes: [string, string][];
  palette: [string, string][];
  dark: boolean;
  fonts: { display: string; body: string; url: string; weight: string };
  photos: Photo[];
  /** Inline SVG art from the brief, shown only through an <img> data URL so it cannot run script. */
  svg: string;
  notes: string[];
  raw: unknown;
}

const HEX = /^#[0-9a-f]{3,8}$/i;

function httpsUrl(raw: string): string {
  try {
    const u = new URL(raw);
    return u.protocol === "https:" ? u.href : "";
  } catch {
    return "";
  }
}

function photo(raw: unknown): Photo | null {
  const o = obj(raw);
  const url = httpsUrl(str(o.url));
  if (!url) return null;
  const html = str(o.credit_html);
  return {
    url,
    width: num(o.width),
    height: num(o.height),
    credit: html.replace(/<[^>]*>/g, "").replace(/&amp;/g, "&").trim(),
    source: httpsUrl(/href="([^"]+)"/.exec(html)?.[1] ?? ""),
  };
}

export function normalizeBrief(raw: unknown): Brief {
  const o = obj(raw);
  const genomeId = str(o.genome_id);
  if (!genomeId) throw new ApiError("The reply from Polira was incomplete. Please try again.", "reply");
  const fonts = obj(o.fonts);
  const fontUrl = str(fonts.url);
  return {
    genomeId,
    direction: str(o.direction),
    concept: str(o.concept),
    axes: Object.entries(obj(o.axes)).map(([k, v]) => [k, str(v)] as [string, string]).filter(([, v]) => v),
    palette: Object.entries(obj(o.palette)).map(([k, v]) => [k, str(v)] as [string, string]).filter(([, v]) => HEX.test(v)),
    dark: o.dark === true,
    fonts: {
      display: str(fonts.display),
      body: str(fonts.body),
      url: fontUrl.startsWith("https://fonts.googleapis.com/") ? fontUrl : "",
      weight: str(fonts.display_weight) || "700",
    },
    photos: (Array.isArray(obj(o.photos).found) ? (obj(o.photos).found as unknown[]) : []).map(photo).filter((p): p is Photo => p !== null),
    svg: str(o.svg).trim().startsWith("<svg") ? str(o.svg) : "",
    notes: Array.isArray(o.notes) ? o.notes.filter((n): n is string => typeof n === "string") : [],
    raw,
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
    return new ApiError("You have asked for a lot of briefs this hour. Wait a while and try again.", "busy");
  }
  if (res.status >= 400 && res.status < 500) {
    return new ApiError(detail || "Polira could not use that. Describe the page in 2 to 300 characters.", "input");
  }
  return new ApiError("Something went wrong on our side. Please try again in a moment.", "server");
}

/* ---- hear_page: POST /api/v1/hear returns what a screen reader would announce ---- */

export const HEAR_KINDS = ["title", "landmark", "heading", "link", "button", "image", "field", "list", "text", "region"] as const;
export type HearKind = (typeof HEAR_KINDS)[number];

export interface HearLine {
  kind: HearKind;
  spoken: string;
  issue: string | null;
  wcag: string | null;
}

export interface Hearing {
  lines: HearLine[];
  issues: number;
  summary: string;
  spokenText: string;
  lang: string | null;
  title: string | null;
}

/** Reading a page can mean fetching it first, so allow longer than a brief. */
const HEAR_TIMEOUT_MS = 60_000;
const MAX_LINES = 400;
const orNull = (v: unknown): string | null => (typeof v === "string" && v.trim() ? v : null);

export function normalizeHearing(raw: unknown): Hearing {
  const o = obj(raw);
  if (!Array.isArray(o.lines)) throw new ApiError("The reply from Polira was incomplete. Please try again.", "reply");
  const lines = (o.lines as unknown[]).slice(0, MAX_LINES).map((l): HearLine => {
    const r = obj(l);
    const kind = HEAR_KINDS.includes(r.kind as HearKind) ? (r.kind as HearKind) : "text";
    return { kind, spoken: str(r.spoken), issue: orNull(r.issue), wcag: orNull(r.wcag) };
  });
  return {
    lines,
    issues: typeof o.issues === "number" && Number.isFinite(o.issues) ? o.issues : lines.filter((l) => l.issue).length,
    summary: str(o.summary),
    spokenText: str(o.spoken_text),
    lang: orNull(o.lang),
    title: orNull(o.title),
  };
}

export async function requestHearing(input: { html: string } | { url: string }): Promise<Hearing> {
  const res = await post("/api/v1/hear", input, HEAR_TIMEOUT_MS);
  if (!res.ok) {
    if (res.status === 404) throw new ApiError("The listening service is not live yet. Please try again later.", "server");
    if (res.status === 429) throw new ApiError("Lots of pages have been read this hour. Wait a while and try again.", "busy");
    if (res.status >= 400 && res.status < 500) {
      throw new ApiError((await detailOf(res)) || "Polira could not read that page. Check the address and try again.", "input");
    }
    throw new ApiError("Something went wrong on our side. Please try again in a moment.", "server");
  }
  let json: unknown;
  try {
    json = await res.json();
  } catch {
    throw new ApiError("The reply from Polira was incomplete. Please try again.", "reply");
  }
  return normalizeHearing(json);
}

export async function requestBrief(product: string, style: string): Promise<Brief> {
  const res = await post("/api/v1/brief", { product, ...(style ? { style } : {}) }, BRIEF_TIMEOUT_MS);
  if (!res.ok) throw await failure(res);
  let json: unknown;
  try {
    json = await res.json();
  } catch {
    throw new ApiError("The reply from Polira was incomplete. Please try again.", "reply");
  }
  return normalizeBrief(json);
}
