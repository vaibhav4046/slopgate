"use client";

import Link from "next/link";
import { motion } from "framer-motion";
import {
  ArrowDown,
  ArrowRight,
  ArrowUpRight,
  FileCode,
  Flask,
  GitBranch,
  MagnifyingGlass,
  Scales,
  ShieldCheck,
  Wrench,
} from "@phosphor-icons/react";
import LiveDemo from "@/components/LiveDemo";
import McpSetup from "@/components/McpSetup";
import EvalSection from "@/components/EvalSection";
import { GateEvidence } from "@/components/GateEvidence";
import { SectionHead } from "@/components/chrome";
import { VerdictBadge } from "@/components/verdict";
import { SEEDED_REPORTS } from "@/lib/mock";

const EASE = [0.23, 1, 0.32, 1] as const;

function HeroWords({ words, delay = 0 }: { words: string[]; delay?: number }) {
  return (
    <span>
      {words.map((w, i) => (
        <motion.span
          key={i}
          className="inline-block will-change-transform"
          initial={{ opacity: 0, y: "0.55em", rotate: 2 }}
          animate={{ opacity: 1, y: 0, rotate: 0 }}
          transition={{ duration: 0.7, delay: delay + i * 0.045, ease: EASE }}
        >
          {w}
          {i < words.length - 1 ? "\u00A0" : ""}
        </motion.span>
      ))}
    </span>
  );
}

const PAIN = [
  {
    stat: "<1 in 20",
    label: "of curl's vulnerability reports in 2025 were confirmed real — fewer than one in twenty",
    source: "Daniel Stenberg, curl — Jan 2026",
    href: "https://daniel.haxx.se/blog/2026/01/26/the-end-of-the-curl-bug-bounty/",
  },
  {
    stat: "+388%",
    label: "median rise in Bugcrowd triage queue volume, driven by unverified AI submissions",
    source: "Bugcrowd — 8 Oct 2026",
    href: "https://www.bugcrowd.com/blog/evolving-our-submission-accuracy-and-throttling-controls-to-protect-triage-speed/",
  },
  {
    stat: "29,439 → 516",
    label: "candidate vulnerabilities Anthropic's models found between Nov 2025 and Oct 2026; only 516 patched upstream",
    source: "Anthropic CVD dashboard — 2 Oct 2026",
    href: "https://venturebeat.com/security/anthropics-cyber-mission-starts-with-6-157-findings-reported-to-maintainers-and-516-patched",
  },
  {
    stat: "30 sec / 30 min",
    label: "to generate a fake report vs. to disprove one — because the cited function may not even exist",
    source: "Foundra — 17 Jul 2026 (rule of thumb, not measured)",
    href: "https://www.foundra.ai/key-reads/ai-slop-startup-inbox-triage-2026-founder-playbook",
  },
];

const PIPELINE = [
  { icon: FileCode, name: "Parser", role: "Reads the report, extracts structured claims: files, functions, version, steps, severity, PoC.", kind: "LLM · contained", det: false },
  { icon: MagnifyingGlass, name: "Evidence", role: "Clones the repo at the pinned commit. Checks every claim with ripgrep + AST. This is the kill step — and it uses no LLM at all.", kind: "Deterministic", det: true },
  { icon: Flask, name: "Reproducer", role: "Runs the PoC in a sandbox: 20s timeout, no network, temp dir only. Records exit code and stdout.", kind: "Deterministic", det: true },
  { icon: GitBranch, name: "Dedup", role: "pgvector embeddings over past reports. Flags near-duplicates and already-fixed issues.", kind: "Deterministic", det: true },
  { icon: Wrench, name: "Fixer", role: "Only if reproduced: drafts a minimal patch + regression test, runs the suite on the changed files.", kind: "LLM · contained", det: false },
  { icon: Scales, name: "Judge + Receipt", role: "Combines the evidence into a verdict with a decision table — then signs it. Ed25519 receipt, hash-chained log.", kind: "Deterministic", det: true },
];

const DECISION_TABLE = [
  { condition: "Cited symbol or commit does not exist at the pinned commit", verdict: "HALLUCINATED" as const },
  { condition: "PoC reproduces in the sandbox, no duplicate found", verdict: "CONFIRMED" as const },
  { condition: "Similarity above threshold to an earlier report", verdict: "DUPLICATE" as const },
  { condition: "Anything else — ambiguous, unreproducible, environment failure", verdict: "UNCONFIRMED" as const },
];

export default function Home() {
  return (
    <div>
      {/* ============ HERO ============ */}
      <section className="mx-auto max-w-7xl px-5 pb-16 pt-14 sm:px-8 sm:pt-20">
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, ease: EASE }}
          className="flex flex-wrap items-center gap-2 font-mono text-[11px] uppercase tracking-[0.18em]"
        >
          <span className="rounded-full border border-gate/60 bg-gate/10 px-3 py-1 text-gate">
            MCP server first · SaaS second
          </span>
          <span className="text-muted">Zyrelyx Global AI Hackathon · 1–7 Dec 2026</span>
        </motion.div>

        <h1 className="mt-8 max-w-5xl font-display text-[52px] font-semibold leading-[0.98] tracking-tight text-balance sm:text-[84px]">
          <HeroWords words={["AI", "writes", "the", "bug", "reports", "now."]} />
          <br />
          <HeroWords words={["Somebody", "has", "to", "check", "them."]} delay={0.3} />
          <br />
          <span className="text-gate">
            <HeroWords words={["This", "is", "the", "checker."]} delay={0.55} />
          </span>
        </h1>

        <motion.div
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6, delay: 0.85, ease: EASE }}
          className="mt-8 flex flex-col gap-8 lg:flex-row lg:items-end lg:justify-between"
        >
          <p className="max-w-xl text-[18px] leading-relaxed text-muted">
            SlopGate is an autonomous verifier that proves or kills AI-generated
            vulnerability and bug reports against the actual code — before a human
            wastes their time on a fake. Paste a report. Get a verdict with the
            evidence and a signed receipt.
          </p>
          <div className="flex flex-wrap gap-3">
            <Link
              href="/#demo"
              className="inline-flex items-center gap-2 rounded-full bg-ink px-6 py-3 text-[15px] font-medium text-paper transition-all hover:bg-gate active:scale-[0.97]"
            >
              Kill a fake report <ArrowDown className="h-4 w-4" />
            </Link>
            <Link
              href="/#mcp"
              className="inline-flex items-center gap-2 rounded-full border border-ink px-6 py-3 text-[15px] font-medium transition-all hover:bg-ink hover:text-paper active:scale-[0.97]"
            >
              Connect to Claude
            </Link>
          </div>
        </motion.div>

        {/* verdict ticker */}
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ duration: 0.6, delay: 1.05 }}
          className="rule mt-14 overflow-hidden pt-4"
          aria-label="Recent seeded verdicts"
        >
          <div className="flex flex-wrap gap-x-10 gap-y-3">
            {SEEDED_REPORTS.slice(0, 5).map((r) => (
              <span key={r.id} className="flex min-w-0 items-center gap-2.5">
                <VerdictBadge verdict={r.verdict} size="sm" />
                <span className="font-mono text-[12px] text-muted">{r.id}</span>
                <span className="max-w-56 truncate text-[13px] text-ink-soft">{r.title}</span>
              </span>
            ))}
          </div>
          <p className="mt-3 font-mono text-[11px] text-muted">
            Seeded demo queue — 12 adversarial reports. Live verdicts appear here when the backend is connected.
          </p>
        </motion.div>
      </section>

      {/* ============ THE PROBLEM ============ */}
      <section id="problem" className="scroll-mt-20 border-t border-line bg-paper-dim/50">
        <div className="mx-auto max-w-7xl px-5 py-20 sm:px-8">
          <SectionHead
            index="01"
            eyebrow="The problem"
            title="Maintainers are drowning in reports nobody verified."
            intro="In 2026, generating a plausible-looking vulnerability report costs almost nothing. Disproving one still costs a human who understands the code. The inboxes closed first."
          />
          <div className="grid grid-cols-1 gap-px overflow-hidden rounded-2xl border border-line bg-line sm:grid-cols-2 lg:grid-cols-4">
            {PAIN.map((p) => (
              <a
                key={p.stat}
                href={p.href}
                target="_blank"
                rel="noreferrer"
                className="group bg-paper p-6 transition-colors hover:bg-white"
              >
                <p className="font-display text-[40px] font-semibold leading-none tracking-tight text-ink">
                  {p.stat}
                </p>
                <p className="mt-3 text-[14.5px] leading-relaxed text-ink-soft">{p.label}</p>
                <p className="mt-4 flex items-center gap-1 font-mono text-[11px] uppercase tracking-[0.12em] text-muted group-hover:text-gate">
                  {p.source} <ArrowUpRight className="h-3.5 w-3.5" />
                </p>
              </a>
            ))}
          </div>
          <p className="mt-6 max-w-3xl text-[15px] leading-relaxed text-muted">
            <a className="text-gate hover:underline" href="http://thehackernews.com/2026/10/google-pauses-oss-product-bug-bounty.html">Google paused new product-vulnerability submissions to its OSS Vulnerability Reward Program on 1 Oct 2026.</a>{" "}
            <a className="text-gate hover:underline" href="https://daniel.haxx.se/blog/2026/06/15/curl-summer-of-bliss/">curl refused all vulnerability reports for July 2026</a>{" "}
            and pushed a release back two weeks.{" "}
            <a className="text-gate hover:underline" href="https://www-cs-faculty.stanford.edu/~knuth/moratorium.html">Donald Knuth stopped accepting new error reports for his books after 25 Nov 2026</a>,
            writing that LLM-boosted submissions now arrive faster than he can read them and his available time is &ldquo;less than zero&rdquo;. The bottleneck
            is human validation — not finding.
          </p>
          <p className="mt-4 max-w-3xl rounded-xl border border-line bg-white/60 p-5 text-[15px] leading-relaxed text-ink-soft">
            <strong className="text-ink">The flood is dated, not current.</strong> The Jan 2026
            picture above is history: on 20 Oct 2026 Stenberg wrote that &ldquo;since spring 2026
            the slop reports are practically gone&rdquo; and the reports arriving now are
            &ldquo;typically accurate and correct, even if much too wordy&rdquo; —{" "}
            <a className="text-gate hover:underline" href="https://hackernoon.com/ai-is-finding-more-software-vulnerabilities-than-humans-can-verify">HackerNoon, 6 Nov 2026, quoting Stenberg</a>.
            So the problem SlopGate solves today is not &ldquo;AI wrote it, therefore slop&rdquo; —
            AI involvement is not a slop signal. It is that every AI-assisted report still has
            to be checked claim by claim before a human trusts it, and triage volume is still
            up. SlopGate judges the evidence, never the authorship.
          </p>
        </div>
      </section>

      {/* ============ NOVELTY ============ */}
      <section id="novelty" className="mx-auto max-w-7xl scroll-mt-20 px-5 py-20 sm:px-8">
        <SectionHead
          index="02"
          eyebrow="Why this is different"
          title="Everyone else generates more reports. SlopGate verifies the ones that already exist."
        />
        <div className="grid grid-cols-1 gap-10 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
          <div className="space-y-5 text-[17px] leading-relaxed text-ink-soft">
            <p>
              GitHub and Microsoft&rsquo;s{" "}
              <a className="text-gate hover:underline" href="https://blog.github.com/open-source/maintainers/maintainers-dont-need-more-ai-bug-reports-they-need-fixes/"><strong className="text-ink">MDASH</strong></a>{" "}
              pilot (Nov 2026) proved the need and proved nobody has productised it: an AI triage agent
              removed duplicates and checked validity, sending 99 private reports to 6 projects
              — but it took 7 Microsoft researchers spending about 2 days per project by hand.
              GitHub notes six projects is a small sample — read them as early lessons.
            </p>
            <p>
              The <strong className="text-ink">Anthropic OSS Scanner</strong> (Oct 2026) creates{" "}
              <em>more</em> reports — fully model-generated, sent without human review — and only
              for large enrolled projects. <strong className="text-ink">Semgrep</strong> and{" "}
              <strong className="text-ink">CodeQL</strong> find <em>new</em> issues in code; they
              do not adjudicate a specific incoming report.{" "}
              <strong className="text-ink">HackerOne and Bugcrowd</strong> triage are the flooded
              channel itself — human marketplaces that charge, and do not deterministically prove
              a report before a human reads it.
            </p>
            <p>
              The honest claim, stated precisely:{" "}
              <strong className="text-ink">
                nobody offers a small, deterministic, self-serve inbound-report verifier
              </strong>{" "}
              — paste a report, prove or disprove it against the actual repository, return a
              signed verdict plus a fix, before a human spends their time. The gap is the
              direction: verifying inbound reports instead of generating more of them.
            </p>
          </div>
          <div className="rounded-2xl border border-line bg-white/60 p-6">
            <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-muted">
              The incumbents, in one line each
            </p>
            <ul className="mt-4 space-y-4 text-[14.5px] leading-relaxed">
              <li><strong>MDASH</strong> — proved the need; 7 researchers, 2 days per project. Not self-serve.</li>
              <li><strong>Anthropic OSS Scanner</strong> — generates reports; does not verify incoming ones.</li>
              <li><strong>Semgrep / CodeQL</strong> — find new issues; do not adjudicate a report.</li>
              <li><strong>HackerOne / Bugcrowd</strong> — the flooded channel; human triage that charges.</li>
              <li><strong>AI-text detectors</strong> — slop &ldquo;looks like real mail. It is polite, formatted, and technically fluent.&rdquo; Style detection cannot filter it; only verification against code can.</li>
            </ul>
          </div>
        </div>
      </section>

      {/* ============ LIVE DEMO ============ */}
      <section id="demo" className="scroll-mt-20 border-t border-line bg-paper-dim/50">
        <div className="mx-auto max-w-7xl px-5 py-20 sm:px-8">
          <SectionHead
            index="03"
            eyebrow="Live demo"
            title="Paste a report. Watch the gate kill it or prove it."
            intro="The hallucinated preset cites verify_token_v2, a function that does not exist. The Evidence Agent kills it in seconds — and shows its work. The real-bug preset reproduces, gets a fix, and a receipt."
          />
          <LiveDemo />
          <p className="mt-5 font-mono text-[12px] leading-relaxed text-muted">
            Demo runs against the seeded repos (py-buggy / ts-buggy, one planted bug each) until
            the live backend is connected — the page says which one it is using, at the top of
            the pipeline panel. Nothing here is faked: a seeded verdict is labelled seeded.
          </p>
        </div>
      </section>

      {/* ============ PIPELINE ============ */}
      <section id="pipeline" className="mx-auto max-w-7xl scroll-mt-20 px-5 py-20 sm:px-8">
        <SectionHead
          index="04"
          eyebrow="How it works"
          title="Six agents. One deterministic core. No model sets the verdict."
          intro="The LLM is used only where failure is contained — parsing a report, drafting a fix, writing an explanation. The verdict is a function of the evidence, computed by a decision table. That line is the whole product."
        />
        <ol className="rule border-t">
          {PIPELINE.map((a, i) => (
            <li
              key={a.name}
              className="grid grid-cols-[2.5rem_minmax(0,1fr)] gap-x-4 gap-y-1 border-b border-line py-5 sm:grid-cols-[3rem_minmax(0,14rem)_minmax(0,1fr)_9rem] sm:items-baseline"
            >
              <span className="font-mono text-[12px] text-muted">0{i + 1}</span>
              <h3 className="flex items-center gap-2 font-display text-[20px] font-semibold">
                <a.icon className="h-5 w-5 shrink-0" weight="duotone" />
                {a.name}
              </h3>
              <p className="col-start-2 text-[14.5px] leading-relaxed text-muted sm:col-start-auto">{a.role}</p>
              <span
                className={`col-start-2 font-mono text-[10.5px] uppercase tracking-[0.12em] sm:col-start-auto sm:text-right ${
                  a.det ? "text-verdict-confirmed" : "text-muted"
                }`}
              >
                {a.det ? "■ " : "□ "}
                {a.kind}
              </span>
            </li>
          ))}
        </ol>

        {/* decision table */}
        <div className="mt-10 grid gap-6 lg:grid-cols-[1fr_1.3fr]">
          <div>
            <h3 className="font-display text-2xl font-semibold">The decision table</h3>
            <p className="mt-3 text-[15px] leading-relaxed text-muted">
              If the Judge were an LLM grading LLM output, the verifier would inherit the exact
              failure it claims to solve. So the Judge is a deterministic combiner. The LLM
              writes only the human-readable explanation — it can never set a verdict bit.
            </p>
            <p className="mt-4 text-[15px] leading-relaxed text-muted">
              And the tuning is deliberate: the system is biased toward{" "}
              <strong className="text-ink">UNCONFIRMED</strong> over{" "}
              <strong className="text-ink">HALLUCINATED</strong>. Killing a real vulnerability
              report is a security incident; confirming a fake one is a wasted afternoon.
              HALLUCINATED is reserved for deterministic disproof — a fact, not a judgement.
            </p>
          </div>
          <div className="border-t border-ink">
            {DECISION_TABLE.map((row) => (
              <div key={row.condition} className="flex items-center justify-between gap-4 border-b border-line py-4">
                <span className="text-[14.5px] leading-relaxed">{row.condition}</span>
                <VerdictBadge verdict={row.verdict} />
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ============ ARCHITECTURE ============ */}
      <section className="border-t border-line bg-ink text-paper">
        <div className="mx-auto max-w-7xl px-5 py-20 sm:px-8">
          <SectionHead
            index="05"
            eyebrow="Architecture"
            title="A broker with a deterministic gate in the middle."
            intro="Next.js on Vercel talks to a FastAPI broker. The broker orchestrates the six agents, keeps the verdict log hash-chained, and signs every receipt. The deterministic core — Evidence, Dedup threshold, receipt signing — is isolated from any LLM import."
            dark
          />
          <div className="border-t border-line-dark pt-8">
            <div className="flex flex-col items-stretch gap-3 font-mono text-[12.5px] lg:flex-row lg:items-center">
              <span className="rounded-lg border border-paper/25 px-4 py-3 text-center">Next.js dashboard<br /><span className="text-paper/50">Vercel</span></span>
              <span className="text-center text-paper/40">── REST ──▶</span>
              <span className="rounded-lg border border-gate/70 bg-gate/10 px-4 py-3 text-center">FastAPI broker<br /><span className="text-paper/50">job queue · orchestration</span></span>
              <span className="text-center text-paper/40">──▶</span>
              <span className="rounded-lg border border-emerald-500/50 bg-emerald-500/10 px-4 py-3 text-center">Evidence · Reproducer · Dedup<br /><span className="text-emerald-300/80">deterministic core — no LLM</span></span>
              <span className="text-center text-paper/40">──▶</span>
              <span className="rounded-lg border border-paper/25 px-4 py-3 text-center">Postgres + pgvector<br /><span className="text-paper/50">reports · evidence · receipts</span></span>
            </div>
            <div className="rule-dark mt-6 flex flex-wrap gap-x-8 gap-y-2 pt-5 font-mono text-[11.5px] text-paper/55">
              <span>Parser / Fixer — LLM, contained</span>
              <span>Judge — decision table, not a model</span>
              <span>Receipts — Ed25519, hash-chained, offline-verifiable</span>
            </div>
          </div>
          <div className="mt-8 grid gap-6 md:grid-cols-2">
            <div className="rounded-2xl border border-line-dark p-6">
              <h3 className="font-display text-xl font-semibold">How a maintainer starts</h3>
              <p className="mt-2 text-[14.5px] leading-relaxed text-paper/70">
                Intake in this sprint: paste a report + repo URL, get a verdict in seconds.
                Next: a GitHub Private Vulnerability Reporting webhook, so reports arrive on
                their own. No integration is faked — what exists now and what is next are
                stated plainly.
              </p>
            </div>
            <div className="rounded-2xl border border-line-dark p-6">
              <h3 className="font-display text-xl font-semibold">Cost &amp; scale</h3>
              <p className="mt-2 text-[14.5px] leading-relaxed text-paper/70">
                Per report: one repo clone (cached per commit), one sandboxed PoC run, and LLM
                calls only for parsing and the fix draft. The broker is stateless; the queue
                absorbs bursts. Rough per-report cost is measured on the seeded runs and
                published with the backend — not guessed here.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* ============ MCP SETUP ============ */}
      <section id="mcp" className="scroll-mt-20 border-t border-line bg-ink text-paper">
        <div className="mx-auto max-w-7xl px-5 py-20 sm:px-8">
          <SectionHead
            index="06"
            eyebrow="MCP first"
            title="Plug it into Claude. It audits and fixes code whenever you ship."
            intro="The dashboard is the second face. The first is the MCP server: five tools, stdio transport, the same core package as the broker."
            dark
          />
          <McpSetup />
        </div>
      </section>

      {/* ============ SLOP DIAGNOSIS TEASER ============ */}
      <section className="mx-auto max-w-7xl px-5 py-20 sm:px-8">
        <SectionHead
          index="07"
          eyebrow="Second face"
          title="SlopGate also diagnoses slop — marker by marker."
          intro="Paste a URL or HTML and get a diagnosis: each slop marker found, the evidence, why it reads as slop, and how to fix it at the root. Built on a real pattern corpus mined from saved posts — 95 examples analysed, 20 recurring patterns distilled, each verified across independent examples. Quality over quantity: slop is highly repetitive, so the shared pattern is the signal."
        />
        <div className="flex flex-wrap items-center gap-4">
          <Link
            href="/diagnose"
            className="inline-flex items-center gap-2 rounded-full bg-gate px-6 py-3 text-[15px] font-medium text-paper transition-all hover:bg-gate-deep active:scale-[0.97]"
          >
            Diagnose a site <ArrowRight className="h-4 w-4" />
          </Link>
          <p className="font-mono text-[12px] text-muted">
            Corpus: docs/slop-markers-mined.md — marker, source, recurrence, human alternative.
          </p>
        </div>
      </section>

      {/* ============ EVAL ============ */}
      <section id="eval" className="scroll-mt-20 border-t border-line bg-paper-dim/50">
        <div className="mx-auto max-w-7xl px-5 py-20 sm:px-8">
          <SectionHead
            index="08"
            eyebrow="Honest numbers"
            title="The eval, per class — not a single number."
            intro="Judging is asynchronous (8–12 Dec, artefacts only, no live pitch) and no judges are named yet — Devpost says the panel will be finalized soon. So this page and the video have to prove everything alone. These are the numbers a judge can check."
          />
          <EvalSection />
        </div>
      </section>

      {/* ============ GATE EVIDENCE ============ */}
      <section id="gate-evidence" className="mx-auto max-w-7xl scroll-mt-20 px-5 py-20 sm:px-8">
        <SectionHead
          index="09"
          eyebrow="The design gate, run for real"
          title="We gated real slop sites, then rebuilt slop into pages that pass."
          intro="Every figure below is produced by a script in the repo from a saved run, with its source in facts.json. The last row says what these runs do not prove."
        />
        <GateEvidence />
        <p className="mt-5 font-mono text-[12px] text-muted">
          Raw runs: docs/SLOP100-BEFORE.json, docs/SLOP-TO-PREMIUM.json, docs/FLOW-BROKEN-VS-FIXED.json. Pages: examples/slop-to-premium.
        </p>
      </section>

      {/* ============ CLOSE ============ */}
      <section className="border-t border-line">
        <div className="mx-auto max-w-7xl px-5 py-20 text-center sm:px-8">
          <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-muted">One sentence, for the judge in a hurry</p>
          <p className="mx-auto mt-5 max-w-3xl font-display text-4xl font-semibold leading-[1.05] tracking-tight text-balance sm:text-5xl">
            AI writes the bug reports now. <span className="text-gate">Somebody has to check them.</span>
          </p>
          <div className="mt-8 flex flex-wrap justify-center gap-3">
            <Link
              href="/#demo"
              className="inline-flex items-center gap-2 rounded-full bg-ink px-6 py-3 text-[15px] font-medium text-paper transition-all hover:bg-gate active:scale-[0.97]"
            >
              Run the gate <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              href="/dashboard"
              className="inline-flex items-center gap-2 rounded-full border border-ink px-6 py-3 text-[15px] font-medium transition-all hover:bg-ink hover:text-paper active:scale-[0.97]"
            >
              See the queue
            </Link>
          </div>
          <p className="mx-auto mt-8 max-w-xl text-[13.5px] leading-relaxed text-muted">
            Built solo during the 1–7 Dec 2026 sprint for the Zyrelyx Global AI Hackathon.
            Submission due Sun 6 Dec evening; hard deadline Mon 7 Dec 05:00 GMT.
          </p>
        </div>
      </section>
    </div>
  );
}
