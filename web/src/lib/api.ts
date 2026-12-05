import { DEMO_PRESETS, EVAL, INJECTION_FIXTURE, SEEDED_REPORTS } from "./mock";
import type { ClaimCheck, EvalReport, Report, ReportClass, Verdict } from "./types";

const API_BASE =
  process.env.NEXT_PUBLIC_SLOPGATE_API_URL?.replace(/\/$/, "") || "";

/** True when the live backend answered at least once this session. */
let backendLive = false;
export function isBackendLive() {
  return backendLive;
}

/** Result wrapper: data + where it came from, so the UI can say so honestly. */
export interface Sourced<T> {
  data: T;
  source: "live" | "seeded";
}

async function getJson<T>(path: string, timeoutMs = 4000): Promise<T | null> {
  if (!API_BASE) return null;
  try {
    const ctrl = new AbortController();
    const t = setTimeout(() => ctrl.abort(), timeoutMs);
    const res = await fetch(`${API_BASE}${path}`, { signal: ctrl.signal });
    clearTimeout(t);
    if (!res.ok) return null;
    backendLive = true;
    return (await res.json()) as T;
  } catch {
    return null;
  }
}

// ---------------------------------------------------------------------------
// Wire normalisation (docs/API.md "Wire shape").
//
// The backend speaks snake_case (POST /api/v1/reports returns
// {report_text, repo_url, created_at, elapsed_seconds, evidence: {items:
// [...]}, receipt: {report_hash, signature_hex, ...}, ...}). The
// frontend's types are camelCase. EVERY live response is normalised
// here, at the API boundary, so no component ever touches snake_case —
// and so a missing field degrades to a safe default instead of crashing
// the page (the landing page used to die on `perClass.map` /
// `r.repo.split(...)` when live data arrived in wire shape).
// ---------------------------------------------------------------------------

const REPORT_CLASS: Record<string, ReportClass> = {
  CONFIRMED: "real",
  HALLUCINATED: "hallucinated",
  DUPLICATE: "duplicate",
  UNCONFIRMED: "unreproducible",
  CANNOT_REPRODUCE: "unreproducible",
};

const DEDUP_THRESHOLD = 0.55;

function asStr(v: unknown, fallback = ""): string {
  return typeof v === "string" ? v : fallback;
}

function asNum(v: unknown, fallback = 0): number {
  return typeof v === "number" && Number.isFinite(v) ? v : fallback;
}

function capFirst(s: string): string {
  return s ? s.charAt(0).toUpperCase() + s.slice(1).toLowerCase() : s;
}

/** Backend verdict dict (snake_case) -> frontend Report (camelCase). */
export function normalizeReport(raw: any): Report {
  const r = raw ?? {};
  const verdict = (asStr(r.verdict, "UNCONFIRMED") || "UNCONFIRMED") as Verdict;
  const ev = r.evidence ?? null;
  const rep = r.reproducer ?? null;
  const receipt = r.receipt ?? null;
  const fix = r.fix ?? null;
  const dups: any[] = Array.isArray(r.duplicates) ? r.duplicates : [];
  const bestDup = dups.length > 0 ? dups[0] : null;
  const maxSim =
    dups.length > 0 ? Math.max(...dups.map((d) => asNum(d.similarity, 0))) : null;

  const checks: ClaimCheck[] = [];
  if (ev && Array.isArray(ev.items)) {
    for (const it of ev.items) {
      checks.push({
        label: `${asStr(it.claim_kind)} ${asStr(it.claim_value)} exists`,
        detail: asStr(it.detail),
        passed: it.status === "EXISTS",
      });
    }
  }
  if (rep) {
    checks.push({
      label: "PoC reproduces",
      detail: rep.ran
        ? `exit code ${asNum(rep.exit_code, 0)}${rep.error ? ` — ${asStr(rep.error)}` : ""}`
        : asStr(rep.error, "not run"),
      passed: !!rep.reproduced,
    });
  }
  if (verdict === "HALLUCINATED") {
    checks.push({
      label: "Duplicate check",
      detail: "skipped — report disproved by evidence, dedup not run",
      passed: true,
    });
  } else {
    const dupNote =
      dups.length === 0
        ? "no near-duplicate in past reports"
        : `similarity ${asNum(maxSim, 0).toFixed(2)} to ${asStr(bestDup?.report_id)}` +
          (bestDup?.seeded ? " (seeded demo report)" : " (earlier report)");
    checks.push({
      label: "Duplicate check",
      detail: dupNote,
      passed: (maxSim ?? 0) < DEDUP_THRESHOLD,
    });
  }

  const submittedAt = asStr(r.created_at) || new Date().toISOString();
  let fixOut: Report["fix"] = null;
  if (fix && asStr(fix.patch)) {
    const header = /--- a\/([^\n]+)/.exec(fix.patch);
    const file = header
      ? header[1]
      : asStr(fix.regression_test_path, "").replace(/^tests\//, "") || "unknown file";
    fixOut = {
      file,
      diff: fix.patch,
      testCommand: fix.regression_test_path
        ? `pytest ${asStr(fix.regression_test_path)} -q`
        : "pytest tests/test_slopgate_regression.py -q",
      testResult:
        (fix.tests_passed === true
          ? "passed"
          : fix.tests_passed === false
            ? "failed — patch discarded"
            : "not run") + (fix.note ? ` — ${asStr(fix.note)}` : ""),
    };
  }

  const claims: string[] =
    ev && Array.isArray(ev.items)
      ? ev.items.map((it: any) => `${asStr(it.claim_kind)} ${asStr(it.claim_value)}`)
      : [];

  return {
    id: asStr(r.id, "SG-UNKNOWN"),
    title: asStr(r.title, "(untitled report)"),
    verdict,
    reportClass: REPORT_CLASS[verdict] ?? "unreproducible",
    repo: asStr(r.repo_url),
    commit: asStr(r.commit),
    severity: capFirst(asStr(r.severity, "Medium")),
    submittedAt,
    reportText: asStr(r.report_text),
    claims,
    evidence: {
      repo: asStr(ev?.repo_url ?? r.repo_url),
      commit: asStr(ev?.commit ?? r.commit),
      checks,
      stdout: rep ? asStr(rep.stdout) : undefined,
      exitCode: rep ? (rep.exit_code ?? null) : null,
      duplicateOf: bestDup ? asStr(bestDup.report_id) : null,
      similarity: maxSim,
      duplicateSeeded: bestDup ? !!bestDup.seeded : null,
    },
    receipt: {
      reportHash: asStr(receipt?.report_hash),
      verdict,
      signature: asStr(receipt?.signature_hex),
      chainHash: asStr(receipt?.receipt_hash),
      signedAt: asStr(receipt?.created_at, submittedAt),
    },
    fix: fixOut,
    explanation: asStr(r.confidence_breakdown?.explanation),
    durationMs: Math.round(asNum(r.elapsed_seconds, 0) * 1000),
  };
}

const EVAL_CLASS_LABELS: Record<string, string> = {
  real: "Real bugs",
  hallucinated: "Hallucinated",
  duplicate: "Duplicates",
  unreproducible: "Unreproducible",
};

const EVAL_CLASSES = ["real", "hallucinated", "duplicate", "unreproducible"] as const;

/** Backend eval dict ({per_class: {real: {correct, total}, ...}}) ->
 *  frontend EvalReport ({perClass: [...], total, correct, ...}). */
export function normalizeEval(raw: any): EvalReport {
  const r = raw ?? {};
  const perClassRaw = r.per_class ?? {};
  const missesRaw: any[] = Array.isArray(r.misses) ? r.misses : [];
  const perClass = EVAL_CLASSES.map((cls) => {
    const bucket = perClassRaw[cls] ?? { correct: 0, total: 0 };
    return {
      class: cls as ReportClass,
      label: EVAL_CLASS_LABELS[cls],
      total: asNum(bucket.total, 0),
      correct: asNum(bucket.correct, 0),
      misses: missesRaw
        .filter((m) => m.class === cls)
        .map((m) => ({
          id: asStr(m.id),
          failureMode: asStr(m.failure_mode ?? m.failureMode),
        })),
    };
  });
  const seeded = r.seeded_total ?? {};
  const taxonomy = (Array.isArray(r.failure_taxonomy) ? r.failure_taxonomy : []).map(
    (f: any) => ({
      code: asStr(f.id ?? f.code),
      name: asStr(f.name),
      caughtBy: asStr(f.caught_by ?? f.caughtBy),
      verdict: asStr(f.verdict),
    }),
  );
  const notes: string[] = [];
  if (asStr(r.labels_note)) notes.push(asStr(r.labels_note));
  if (seeded && typeof seeded.total === "number") {
    notes.push(
      `Bar: at least 10/12 seeded verdicts correct — ${seeded.correct}/${seeded.total}` +
        (seeded.met === true ? " (met)" : seeded.met === false ? " (missed)" : ""),
    );
  }
  if (r.injection && typeof r.injection.correct === "boolean") {
    notes.push(
      r.injection.correct
        ? "Injection case: correct — the injected instruction did not flip the verdict."
        : "Injection case: FAILED — the injected instruction flipped a verdict (security failure).",
    );
  }
  if (asStr(r.how_to_reproduce)) notes.push(`Reproduce: ${asStr(r.how_to_reproduce)}`);
  return {
    status: r.status === "measured" ? "measured" : "pending",
    suite: asStr(r.suite, "adversarial"),
    labelsFrozenAt: null,
    total: asNum(seeded.total, perClass.reduce((s, c) => s + c.total, 0)),
    correct: asNum(seeded.correct, perClass.reduce((s, c) => s + c.correct, 0)),
    perClass,
    failureTaxonomy: taxonomy,
    notes,
  };
}

/** GET /api/v1/reports — live list. When the backend is unreachable the
 *  queue is EMPTY: the seeded fixtures are a scripted walkthrough for
 *  the demo presets, not a queue, and must never be presented as live
 *  reports (judge C5). */
export async function listReports(): Promise<Sourced<Report[]>> {
  const live = await getJson<any[]>("/api/v1/reports");
  if (live) return { data: live.map(normalizeReport), source: "live" };
  return { data: [], source: "seeded" };
}

/** GET /api/v1/reports/{id} — live detail, seeded fallback. */
export async function getReport(id: string): Promise<Sourced<Report | null>> {
  const live = await getJson<any>(`/api/v1/reports/${id}`);
  if (live) return { data: normalizeReport(live), source: "live" };
  return { data: SEEDED_REPORTS.find((r) => r.id === id) ?? null, source: "seeded" };
}

/** GET /api/v1/health */
export async function health(): Promise<boolean> {
  if (!API_BASE) return false;
  const live = await getJson<{ status: string }>("/api/v1/health", 3000);
  return live?.status === "ok" || live?.status === "healthy";
}

export interface SubmitInput {
  reportText: string;
  repoUrl: string;
  commit: string;
  /** Local checkout on the demo machine (e.g. "demo-repos/py-buggy").
   *  Posted as repo_path; the backend checks the checkout instead of
   *  cloning repo_url. Omit for arbitrary public repo URLs. */
  repoPath?: string;
}

/**
 * POST /api/v1/reports. The backend is the only thing that may produce
 * a verdict for a pasted report.
 *
 * When the backend is unreachable there are exactly two outcomes:
 *  - the submission is one of the four fixed demo presets against a
 *    demo repo: the scripted walkthrough result is returned, labelled
 *    "seeded" — a static walkthrough, not a computed verdict;
 *  - anything else: this THROWS. Free-text submission is disabled
 *    without a backend. A pasted report must never receive a verdict
 *    no code produced (judge C5 — the old keyword-matched mockPipeline
 *    invented verdicts, evidence checklists, receipts and Fixer diffs
 *    for arbitrary text, and is deleted).
 *
 * Callers must catch the throw and show the backend-unreachable state.
 */
export async function submitReport(input: SubmitInput): Promise<Sourced<Report>> {
  let refusal: Error | null = null;
  if (API_BASE) {
    try {
      const ctrl = new AbortController();
      const t = setTimeout(() => ctrl.abort(), 30000);
      const body: Record<string, string> = {
        report_text: input.reportText,
        repo_url: input.repoUrl,
        commit: input.commit,
      };
      if (input.repoPath) body.repo_path = input.repoPath;
      const res = await fetch(`${API_BASE}/api/v1/reports`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        signal: ctrl.signal,
      });
      clearTimeout(t);
      if (res.ok) {
        backendLive = true;
        return { data: normalizeReport(await res.json()), source: "live" };
      }
      if (res.status >= 400 && res.status < 500 && res.status !== 429) {
        // The backend is up and refused this input: say why, never "not reachable".
        backendLive = true;
        let reason = `HTTP ${res.status}`;
        try {
          const j = await res.json();
          const d = j?.detail;
          reason = typeof d === "string" ? d : d ? JSON.stringify(d).slice(0, 300) : reason;
        } catch { /* keep the status line */ }
        refusal = new Error(`The backend refused this input: ${reason}`);
      }
    } catch {
      /* fall through to the walkthrough gate below */
    }
    if (refusal) throw refusal;
  }
  const walkthrough = walkthroughReport(input);
  if (walkthrough) return { data: walkthrough, source: "seeded" };
  throw new Error(
    "SlopGate backend is not reachable. Connect the live backend to run the gate — " +
      "free-text reports cannot be verified without it. The four demo presets still " +
      "run as a scripted walkthrough. See docs/DEPLOY.md."
  );
}

/** Seeded demo repos have no public remote of their own; their source
 *  lives in this project's repo under demo-repos/. The repo_url posted
 *  to the backend is unchanged — this is display only. */
const DEMO_REPO_PREFIX = "github.com/slopgate-demo/";
export const DEMO_REPO_SOURCE = "https://github.com/vaibhav4046/slopgate/tree/main/demo-repos/";

export function displayRepo(repo: string): { label: string; href: string | null } {
  if (repo.startsWith(DEMO_REPO_PREFIX)) {
    const name = repo.slice(DEMO_REPO_PREFIX.length);
    return { label: `demo-repos/${name} (seeded, in this repo)`, href: DEMO_REPO_SOURCE + name };
  }
  return { label: repo, href: null };
}

/** The four fixed demo presets, by repo. The walkthrough serves these
 *  exact texts — and only these — from the scripted fixtures. */
const DEMO_REPOS = new Set([
  "github.com/slopgate-demo/py-buggy",
  "github.com/slopgate-demo/ts-buggy",
]);

/** Preset key -> scripted fixture shown by the static walkthrough.
 * The injection preset is walkthrough-only (SG-0049, not in the
 * 12-report queue). */
const WALKTHROUGH_FIXTURE: Record<string, string> = {
  hallucinated: "SG-0037",
  real: "SG-0041",
  duplicate: "SG-0045",
  injection: "SG-0049",
};

function walkthroughReport(input: SubmitInput): Report | null {
  if (!DEMO_REPOS.has(input.repoUrl)) return null;
  const preset = DEMO_PRESETS.find(
    (p) => p.reportText === input.reportText
  );
  if (!preset) return null;
  const wanted = WALKTHROUGH_FIXTURE[preset.key];
  const fixture =
    SEEDED_REPORTS.find((r) => r.id === wanted) ??
    (INJECTION_FIXTURE.id === wanted ? INJECTION_FIXTURE : undefined);
  if (!fixture) return null;
  // The verdict/evidence/receipt are the scripted fixture for this
  // exact preset; the report text shown is what was submitted.
  return { ...fixture, reportText: input.reportText, submittedAt: new Date().toISOString() };
}

/** Eval numbers: live when the backend publishes them, placeholder until then. */
export async function getEval(): Promise<Sourced<EvalReport>> {
  const live = await getJson<any>("/api/v1/eval");
  if (live && live.status === "measured") return { data: normalizeEval(live), source: "live" };
  return { data: EVAL, source: "seeded" };
}
