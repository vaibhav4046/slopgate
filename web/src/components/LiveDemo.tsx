"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  ArrowRight,
  Check,
  CircleNotch,
  Copy,
  FileCode,
  Flask,
  Gavel,
  GitBranch,
  MagnifyingGlass,
  Play,
  Scales,
  ShieldCheck,
  Wrench,
} from "@phosphor-icons/react";
import { displayRepo, health, submitReport } from "@/lib/api";
import { DEMO_PRESETS } from "@/lib/mock";
import type { Report } from "@/lib/types";
import { EvidenceChecklist, VerdictStamp } from "./verdict";

const AGENTS = [
  { key: "parser", name: "Parser", icon: FileCode, note: "Extracts claims, files, functions, PoC code by regex (optional LLM gap-fill is off on hosted)", llm: false },
  { key: "evidence", name: "Evidence", icon: MagnifyingGlass, note: "Fetches repo at pinned commit · ripgrep + AST — deterministic, no LLM", llm: false },
  { key: "reproducer", name: "Reproducer", icon: Flask, note: "Runs the PoC in a sandbox · 20s timeout · no network", llm: false },
  { key: "dedup", name: "Dedup", icon: GitBranch, note: "TF-IDF similarity over past reports (pgvector when Postgres is set)", llm: false },
  { key: "fixer", name: "Fixer", icon: Wrench, note: "Minimal guard patch + regression test, fixed rules — only if reproduced", llm: false },
  { key: "judge", name: "Judge + Receipt", icon: Scales, note: "Decision table over evidence → verdict · Ed25519-signed receipt", llm: false },
] as const;

/**
 * Seeded demo repos. They have no public remote to clone, so the demo
 * posts `repo_path` (a checkout on the demo machine) and the backend
 * checks that instead — see docs/API.md. `url` stays the display
 * identifier. Commits are the real pinned HEADs (backend/tests/
 * conftest.py); a fake commit would fail the commit-existence check.
 */
const REPOS = [
  { id: "py-buggy", label: "py-buggy", url: "github.com/slopgate-demo/py-buggy", localPath: "demo-repos/py-buggy", commit: "393209fa839db43fb88263b689a10e903e029846", lang: "Python" },
  { id: "ts-buggy", label: "ts-buggy", url: "github.com/slopgate-demo/ts-buggy", localPath: "demo-repos/ts-buggy", commit: "393209fa839db43fb88263b689a10e903e029846", lang: "TypeScript" },
] as const;

type Stage = "idle" | "running" | "done";

export default function LiveDemo() {
  const [text, setText] = useState(DEMO_PRESETS[0].reportText);
  const [repoId, setRepoId] = useState<"py-buggy" | "ts-buggy">("py-buggy");
  const [customUrl, setCustomUrl] = useState("");
  const [stage, setStage] = useState<Stage>("idle");
  const [agentIdx, setAgentIdx] = useState(-1);
  const [report, setReport] = useState<Report | null>(null);
  const [source, setSource] = useState<"live" | "seeded">("seeded");
  const [copied, setCopied] = useState(false);
  /** null = not probed yet; true = backend unreachable. Free-text
   *  submission is disabled while the backend is down (judge C5):
   *  only the four fixed presets run, as a static walkthrough. */
  const [backendDown, setBackendDown] = useState<boolean | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const timers = useRef<ReturnType<typeof setTimeout>[]>([]);

  useEffect(() => {
    let cancelled = false;
    health().then((ok) => {
      if (!cancelled) setBackendDown(!ok);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  /** Is this run one of the four fixed presets against its demo repo —
   *  the only submissions the static walkthrough serves? */
  const activePreset =
    customUrl.trim().length === 0
      ? DEMO_PRESETS.find((p) => p.reportText === text && p.repo === repoId)?.key ?? null
      : null;
  const isWalkthroughRun = activePreset !== null;
  const needsBackend = backendDown === true && !isWalkthroughRun && text.trim().length > 0;
  const runDisabled =
    stage === "running" || !text.trim() || (backendDown === true && !isWalkthroughRun);

  const clearTimers = () => {
    timers.current.forEach(clearTimeout);
    timers.current = [];
  };

  const pickPreset = (key: string) => {
    const p = DEMO_PRESETS.find((d) => d.key === key);
    if (!p) return;
    setText(p.reportText);
    setRepoId(p.repo);
    setReport(null);
    setSubmitError(null);
    setStage("idle");
    setAgentIdx(-1);
  };

  /** Input changed: a result shown for the old input would be stale. */
  const clearResult = () => {
    if (stage === "running") return;
    setReport(null);
    setSubmitError(null);
    setStage("idle");
    setAgentIdx(-1);
  };

  const run = useCallback(async () => {
    clearTimers();
    setSubmitError(null);
    setStage("running");
    setAgentIdx(0);
    setReport(null);
    const repo = REPOS.find((r) => r.id === repoId)!;
    const url = customUrl.trim();
    const promise = url
      ? submitReport({ reportText: text, repoUrl: url, commit: "" })
      : submitReport({ reportText: text, repoUrl: repo.url, commit: repo.commit, repoPath: repo.localPath });
    // Stage the six agents for the demo beat (~4s), then reveal the verdict.
    AGENTS.forEach((_, i) => {
      timers.current.push(setTimeout(() => setAgentIdx(i), 650 * (i + 1)));
    });
    let result;
    try {
      result = await promise;
    } catch (err) {
      // Backend unreachable and not a preset walkthrough: no verdict
      // is invented for the pasted text (judge C5).
      clearTimers();
      setStage("idle");
      setAgentIdx(-1);
      setSubmitError(err instanceof Error ? err.message : "Backend unreachable.");
      return;
    }
    timers.current.push(
      setTimeout(() => {
        setReport(result.data);
        setSource(result.source);
        setStage("done");
        setAgentIdx(AGENTS.length);
      }, 650 * AGENTS.length + 500)
    );
  }, [text, repoId, customUrl]);

  const copyComment = async () => {
    if (!report) return;
    const md = `## SlopGate verdict: ${report.verdict}\n\n${report.explanation}\n\n**Evidence**\n${report.evidence.checks.map((c) => `- ${c.passed ? "✓" : "✗"} ${c.label} — ${c.detail}`).join("\n")}\n\n**Receipt:** \`${report.receipt.reportHash}\` · signature \`${report.receipt.signature.slice(0, 24)}…\` · chain \`${report.receipt.chainHash}\`\n\nVerify offline: \`slopgate verify ${report.receipt.reportHash}\``;
    await navigator.clipboard.writeText(md);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const repoView = report ? displayRepo(report.repo) : null;

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
      {/* ---- input side ---- */}
      <div className="border-t border-ink pt-5">
        <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Demo presets">
          {DEMO_PRESETS.map((p) => (
            <button
              key={p.key}
              onClick={() => pickPreset(p.key)}
              aria-pressed={activePreset === p.key}
              className={`rounded-full border px-3 py-1.5 text-[13px] font-medium transition-all active:scale-[0.97] ${
                activePreset === p.key
                  ? "border-ink bg-ink text-paper"
                  : "border-line bg-paper text-ink-soft hover:border-ink"
              }`}
            >
              {p.label}
            </button>
          ))}
        </div>

        <label htmlFor="demo-report" className="mt-5 block font-mono text-[11px] uppercase tracking-[0.16em] text-muted">
          Paste a vulnerability / bug report
        </label>
        <textarea
          id="demo-report"
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            clearResult();
          }}
          rows={11}
          spellCheck={false}
          className="codeblock thin-scroll mt-2 w-full resize-y rounded-xl border border-line bg-paper p-4 text-ink outline-none focus:border-ink"
        />

        <div className="mt-4 flex flex-wrap items-center gap-3">
          <label className="font-mono text-[11px] uppercase tracking-[0.16em] text-muted" htmlFor="demo-repo">
            Repo
          </label>
          <select
            id="demo-repo"
            value={repoId}
            onChange={(e) => {
              setRepoId(e.target.value as "py-buggy" | "ts-buggy");
              clearResult();
            }}
            disabled={customUrl.trim().length > 0}
            className="max-w-full rounded-lg border border-line bg-paper px-3 py-2 font-mono text-[13px] outline-none focus:border-ink disabled:opacity-50"
          >
            {REPOS.map((r) => (
              <option key={r.id} value={r.id}>
                {r.label} · {r.lang} · {r.commit.slice(0, 7)} · local demo repo
              </option>
            ))}
          </select>
          <button
            onClick={run}
            disabled={runDisabled}
            aria-describedby={needsBackend ? "run-disabled-reason" : undefined}
            className="ml-auto inline-flex items-center gap-2 rounded-full bg-gate px-5 py-2.5 text-[14px] font-medium text-paper transition-all hover:bg-gate-deep active:scale-[0.97] disabled:opacity-50"
          >
            {stage === "running" ? (
              <>
                <CircleNotch className="h-4 w-4 animate-spin" /> Running the gate…
              </>
            ) : (
              <>
                <Play weight="fill" className="h-4 w-4" /> Run the gate
              </>
            )}
          </button>
        </div>
        {needsBackend && (
          <p id="run-disabled-reason" className="mt-2 text-right text-[13px] leading-relaxed text-ink-soft">
            Free text needs the live backend; presets run as scripted walkthroughs.
          </p>
        )}
        {backendDown === true && (
          <p className="mt-3 rounded-lg border border-verdict-unconfirmed/40 bg-verdict-unconfirmed/10 px-3 py-2 text-[13px] leading-relaxed text-ink-soft">
            Live backend not reachable — paste your own report only with the backend up
            (see docs/DEPLOY.md). The four presets above still run as a scripted walkthrough.
          </p>
        )}
        {submitError && (
          <p className="mt-3 rounded-lg border border-verdict-hallucinated/40 bg-verdict-hallucinated/10 px-3 py-2 text-[13px] leading-relaxed text-ink-soft" role="alert">
            {submitError}
          </p>
        )}
        <div className="mt-3">
          <label className="font-mono text-[11px] uppercase tracking-[0.16em] text-muted" htmlFor="demo-custom-url">
            Or any public repo URL
          </label>
          <input
            id="demo-custom-url"
            type="text"
            value={customUrl}
            onChange={(e) => {
              setCustomUrl(e.target.value);
              clearResult();
            }}
            placeholder="https://github.com/owner/repo"
            spellCheck={false}
            className="mt-1.5 w-full rounded-lg border border-line bg-paper px-3 py-2 font-mono text-[13px] outline-none focus:border-ink"
          />
        </div>
        <p className="mt-3 text-[13px] leading-relaxed text-muted">
          The seeded repos live in this project&rsquo;s repo under demo-repos/ and
          are checked against a local checkout, not cloned. The
          hallucinated preset cites a function that does not exist. Watch the Evidence
          stage kill it in seconds — no model decides the verdict, the checks do.
        </p>
      </div>

      {/* ---- pipeline + verdict side ---- */}
      <div className="rounded-2xl border border-line bg-ink p-5 text-paper sm:p-6">
        <div className="flex items-center justify-between">
          <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-paper/50">
            Pipeline · six checking stages, no model sets the verdict
          </p>
          <span className="font-mono text-[11px] text-paper/50">
            {source === "live" ? "● live backend" : "○ scripted walkthrough"}
          </span>
        </div>

        <ol className="mt-5 space-y-1">
          {AGENTS.map((a, i) => {
            const active = stage === "running" && agentIdx === i;
            const done = agentIdx > i || stage === "done";
            const Icon = a.icon;
            return (
              <li
                key={a.key}
                className={`flex items-center gap-3 rounded-lg px-3 py-2.5 transition-colors ${
                  active ? "bg-paper/10" : ""
                }`}
              >
                <span
                  className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full border ${
                    done
                      ? "border-verdict-confirmed bg-verdict-confirmed/20 text-emerald-300"
                      : active
                        ? "border-gate bg-gate/20 text-orange-300"
                        : "border-line-dark text-paper/40"
                  }`}
                >
                  {done ? (
                    <Check weight="bold" className="h-4 w-4" />
                  ) : active ? (
                    <CircleNotch className="h-4 w-4 animate-spin" />
                  ) : (
                    <Icon className="h-4 w-4" />
                  )}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="flex items-center gap-2">
                    <span className="font-display text-[15px] font-semibold">{a.name}</span>
                    <span
                      className={`rounded-full border px-1.5 py-px font-mono text-[9px] uppercase tracking-wider ${
                        a.llm ? "border-line-dark text-paper/50" : "border-emerald-500/50 text-emerald-300"
                      }`}
                    >
                      {a.llm ? "LLM · contained" : "deterministic"}
                    </span>
                  </span>
                  <span className="block truncate text-[12.5px] text-paper/55">{a.note}</span>
                </span>
                {active && <span className="animate-caret font-mono text-gate">▌</span>}
              </li>
            );
          })}
        </ol>

        <div className="rule-dark mt-5 pt-5">
          <AnimatePresence mode="wait">
            {stage === "done" && report ? (
              <motion.div
                key={report.id}
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.35, ease: [0.23, 1, 0.32, 1] }}
              >
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <motion.div
                    initial={{ scale: 2.4, opacity: 0, rotate: -14 }}
                    animate={{ scale: 1, opacity: 1, rotate: -2.5 }}
                    transition={{ type: "spring", stiffness: 260, damping: 17 }}
                  >
                    <VerdictStamp verdict={report.verdict} />
                  </motion.div>
                  <p className="font-mono text-[11px] text-paper/50">
                    {report.id}
                    {source === "live" && ` · ${(report.durationMs / 1000).toFixed(1)}s`}
                    <br />
                    {repoView?.href ? (
                      <a href={repoView.href} target="_blank" rel="noopener noreferrer" className="underline hover:text-paper">
                        {repoView.label}
                      </a>
                    ) : (
                      repoView?.label
                    )}
                    @{report.commit.slice(0, 7)}
                  </p>
                </div>

                <p className="mt-4 text-[15px] leading-relaxed text-paper/80 [overflow-wrap:anywhere]">{report.explanation}</p>

                <div className="mt-5 rounded-xl bg-paper/5 p-4">
                  <EvidenceChecklist checks={report.evidence.checks} compact />
                </div>

                {report.evidence.stdout && (
                  <pre className="codeblock thin-scroll mt-4 max-h-32 overflow-auto rounded-xl bg-black/40 p-4 text-[12px] text-paper/70">
                    {report.evidence.stdout}
                  </pre>
                )}

                {report.fix && (
                  <div className="mt-4 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4">
                    <p className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.16em] text-emerald-300">
                      <Wrench className="h-3.5 w-3.5" /> Fix drafted — for human review, never auto-applied
                    </p>
                    <pre className="codeblock thin-scroll mt-3 overflow-auto whitespace-pre-wrap text-[12px] text-paper/80">
                      {report.fix.diff}
                    </pre>
                    <p className="mt-2 font-mono text-[11px] text-paper/50">
                      {report.fix.testCommand} — {report.fix.testResult}
                    </p>
                  </div>
                )}

                <div className="mt-4 flex flex-wrap items-center gap-3">
                  <button
                    onClick={copyComment}
                    className="inline-flex items-center gap-2 rounded-full border border-paper/30 px-4 py-2 text-[13px] font-medium transition-all hover:bg-paper hover:text-ink active:scale-[0.97]"
                  >
                    {copied ? <Check weight="bold" className="h-4 w-4" /> : <Copy className="h-4 w-4" />}
                    {copied ? "Copied" : "Export as GitHub comment"}
                  </button>
                  <span className="font-mono text-[11px] text-paper/50">
                    receipt {report.receipt.reportHash.slice(0, 16)}… ·{" "}
                    {source === "live"
                      ? "live verdict"
                      : "scripted walkthrough — not computed by the pipeline"}
                  </span>
                  <a href="/dashboard" className="ml-auto inline-flex items-center gap-1 text-[13px] font-medium text-paper/80 hover:text-paper">
                    Open in dashboard <ArrowRight className="h-3.5 w-3.5" />
                  </a>
                </div>
              </motion.div>
            ) : (
              <motion.div
                key="empty"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                className="flex items-start gap-3 py-2 text-paper/55"
              >
                <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-paper/40" />
                <p className="text-[14px] leading-relaxed">
                  {stage === "running"
                    ? "The pipeline is running. The verdict is computed from the evidence checklist — no language model sets it."
                    : "Pick a preset and run the gate. The hallucinated report dies at the Evidence stage: the function it cites does not exist."}
                </p>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>
    </div>
  );
}
