"use client";

import Link from "next/link";
import { motion } from "framer-motion";
import {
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

const EASE = [0.23, 1, 0.32, 1] as const;

// Real output of `python -m slopgate.audit` on the synthetic fixture
// backend/tests/fixtures/audit/liar.html, 5 Dec 2026: docs/evidence/audit-liar-fixture.md
const HERO_FINDINGS = [
  { said: "Reload the tab and your notes are restored.", found: "Gone after one reload." },
  { said: "Every log below is real, not faked.", found: "The log lines are hard-coded in the page." },
  { said: "Summary sent to your inbox.", found: "0 requests left the browser." },
];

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
    label: "findings from Anthropic's models between Nov 2025 and Oct 2026; outside firms reviewed 6,123, and 516 were patched upstream (to Anthropic's knowledge)",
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
  { icon: FileCode, name: "Parser", role: "Reads the report with regexes and extracts structured claims: files, functions, version, PoC. An optional LLM pass only fills fields the regexes missed; it is opt-in and off on the hosted deployment.", kind: "Deterministic", det: true },
  { icon: MagnifyingGlass, name: "Evidence", role: "Fetches the repo at the pinned commit (git, or a GitHub tarball on hosts without git). Checks every claim with ripgrep + AST. This is the kill step — and it uses no LLM at all.", kind: "Deterministic", det: true },
  { icon: Flask, name: "Reproducer", role: "Runs the PoC in a sandbox: 20s timeout, no network, temp dir only. Records exit code and stdout.", kind: "Deterministic", det: true },
  { icon: GitBranch, name: "Dedup", role: "Similarity over past reports: TF-IDF by default, pgvector when Postgres is configured. Flags near-duplicates and already-fixed issues.", kind: "Deterministic", det: true },
  { icon: Wrench, name: "Fixer", role: "Only if reproduced: drafts a minimal guard patch + regression test with fixed rules, runs the suite on a temp copy. When no safe mechanical repair applies it says so.", kind: "Deterministic", det: true },
  { icon: Scales, name: "Judge + Receipt", role: "Combines the evidence into a verdict with a decision table — then signs it. Ed25519 receipt, hash-chained log.", kind: "Deterministic", det: true },
];

const DECISION_TABLE = [
  { condition: "Cited function or symbol does not exist at the pinned commit, or the commit is provably absent where git history is available (a wrong file path alone does not count)", verdict: "HALLUCINATED" as const },
  { condition: "Similarity above threshold to an earlier report, with the evidence actually checked", verdict: "DUPLICATE" as const },
  { condition: "PoC crashes the cited code in the sandbox and the traceback reaches the cited file", verdict: "CONFIRMED" as const },
  { condition: "Anything else — ambiguous, unreproducible, environment failure", verdict: "UNCONFIRMED" as const },
];

export default function About() {
  return (
    <div>
      {/* ============ HERO ============ */}
      <section className="stripes relative overflow-hidden border-b border-line">
        <div className="mx-auto flex max-w-7xl flex-col items-center px-5 pb-20 pt-16 text-center sm:px-8 sm:pt-24">
          <motion.h1
            initial={{ opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6, ease: EASE }}
            className="font-display text-[46px] font-semibold leading-[1.02] tracking-[-0.045em] text-balance sm:text-[76px]"
          >
            Does it do
            <br />
            <span className="text-gate">what it says?</span>
          </motion.h1>
          <motion.p
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6, delay: 0.12, ease: EASE }}
            className="mt-5 max-w-xl text-[18px] leading-relaxed text-muted sm:text-[20px]"
          >
            SlopGate reads every claim, in a bug report or on a page, then checks it
            against the code and the running product.
          </motion.p>
          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6, delay: 0.2, ease: EASE }}
            className="mt-7 flex flex-wrap items-center justify-center gap-3"
          >
            <Link
              href="/about#mcp"
              className="inline-flex items-center rounded-full bg-gate px-6 py-3 text-[15px] font-semibold text-black transition-all hover:bg-cream active:scale-[0.97]"
            >
              Install the plugin
            </Link>
            <Link
              href="/about#demo"
              className="inline-flex items-center gap-1 rounded-full px-3 py-3 text-[15px] font-medium text-gate transition-colors hover:text-gate-deep hover:underline"
            >
              Try the live demo <ArrowRight className="h-4 w-4" />
            </Link>
          </motion.div>

          {/* one real finding card */}
          <motion.figure
            initial={{ opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.7, delay: 0.3, ease: EASE }}
            className="mt-14 w-full max-w-[620px] rounded-[22px] glass p-5 text-left sm:p-6"
          >
            <div className="flex flex-wrap items-center justify-between gap-2 text-[13px] text-muted">
              <span>liar.html · 375 / 768 / 1440 px</span>
              <span className="font-semibold text-verdict-hallucinated">5 errors, 1 warning</span>
            </div>
            <ul className="mt-4 space-y-3 text-[16px] leading-snug">
              {HERO_FINDINGS.map((f) => (
                <li key={f.said} className="flex items-baseline gap-3">
                  <span aria-hidden className="h-2 w-2 shrink-0 -translate-y-0.5 rounded-full bg-verdict-hallucinated" />
                  <span>
                    &ldquo;{f.said}&rdquo; <span className="text-muted">{f.found}</span>
                  </span>
                </li>
              ))}
            </ul>
            <figcaption className="mt-4 border-t border-line pt-3 text-[12px] text-muted">
              Synthetic fixture (backend/tests/fixtures/audit/liar.html), real tool output: docs/evidence/audit-liar-fixture.md. Three of the five errors shown.
            </figcaption>
          </motion.figure>

          <p className="mt-10 text-[12px] text-muted">GitHub Action · CLI · MCP server · Claude Code plugin</p>
        </div>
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
                rel="noopener noreferrer"
                className="group bg-paper p-6 transition-colors hover:bg-cream/5"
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
            <a className="text-gate hover:underline" target="_blank" rel="noopener noreferrer" href="http://thehackernews.com/2026/10/google-pauses-oss-product-bug-bounty.html">Google paused new product-vulnerability submissions to its OSS Vulnerability Reward Program on 1 Oct 2026.</a>{" "}
            <a className="text-gate hover:underline" target="_blank" rel="noopener noreferrer" href="https://daniel.haxx.se/blog/2026/06/15/curl-summer-of-bliss/">curl refused all vulnerability reports for July 2026</a>{" "}
            and pushed a release back two weeks.{" "}
            <a className="text-gate hover:underline" target="_blank" rel="noopener noreferrer" href="https://www-cs-faculty.stanford.edu/~knuth/moratorium.html">Donald Knuth will not look at error reports submitted after 25 Nov 2026</a>{" "}
            until he posts an updated errata list, writing that LLM use means reports arrive faster than he can review them and that
            his available time is now &ldquo;less than zero&rdquo;. The bottleneck is human validation — not finding.
          </p>
          <p className="mt-4 max-w-3xl rounded-xl border border-line glass p-5 text-[15px] leading-relaxed text-ink-soft">
            <strong className="text-ink">The flood is dated, not current.</strong> The Jan 2026
            picture above is history: on 20 Oct 2026 Stenberg wrote that &ldquo;since spring 2026
            the slop reports are practically gone&rdquo; and the reports arriving now are
            &ldquo;typically accurate and correct, even if much too wordy&rdquo; —{" "}
            <a className="text-gate hover:underline" target="_blank" rel="noopener noreferrer" href="https://hackernoon.com/ai-is-finding-more-software-vulnerabilities-than-humans-can-verify">HackerNoon, 6 Nov 2026, quoting Stenberg</a>.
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
              <a className="text-gate hover:underline" target="_blank" rel="noopener noreferrer" href="https://blog.github.com/open-source/maintainers/maintainers-dont-need-more-ai-bug-reports-they-need-fixes/"><strong className="text-ink">MDASH</strong></a>{" "}
              pilot (Nov 2026) flagged 9,791 possible issues across six open-source projects. After AI
              triage, seven Microsoft researchers checked the rest by hand, about two days per project,
              and 99 reports went to maintainers. GitHub notes six projects is a small sample — read
              them as early lessons.
            </p>
            <p>
              The <strong className="text-ink">Anthropic OSS Scanner</strong> (Oct 2026) creates{" "}
              <em>more</em> reports; the announcement describes them as{" "}
              <a className="text-gate hover:underline" target="_blank" rel="noopener noreferrer" href="https://venturebeat.com/security/anthropics-cyber-mission-starts-with-6-157-findings-reported-to-maintainers-and-516-patched">model-generated and sent without human review</a>,
              while outside firms separately reviewed 6,123 of its 29,439 findings.{" "}
              <strong className="text-ink">Semgrep</strong> and{" "}
              <strong className="text-ink">CodeQL</strong> find <em>new</em> issues in code; they
              do not adjudicate a specific incoming report.{" "}
              <strong className="text-ink">HackerOne and Bugcrowd</strong> triage is the channel the
              flood arrived in; HackerOne&rsquo;s Hai Triage pairs AI filtering with human analysts who reproduce findings.
            </p>
            <p>
              Nearest neighbours:{" "}
              <a className="text-gate hover:underline" target="_blank" rel="noopener noreferrer" href="https://github.com/foudreeeee/SlopGuard"><strong className="text-ink">SlopGuard</strong></a>{" "}
              (deterministic file, line and symbol checks at the claimed commit, GHSA/NVD dedup,
              optional LLM pass; no PoC sandbox or signed receipts in its README) and{" "}
              <a className="text-gate hover:underline" target="_blank" rel="noopener noreferrer" href="https://www.elastic.co/security-labs/ai-vulnerability-triage-bug-bounty-hackerone"><strong className="text-ink">Elastic&rsquo;s AI triage agent</strong></a>{" "}
              (85% agreement with humans on 764 known-outcome reports; reproduces only in its own
              Elastic Stack). Claude Code Stop-hook verifiers block unsupported &ldquo;tests pass&rdquo; claims at stop time.
            </p>
            <p>
              What SlopGate adds, stated precisely:{" "}
              <strong className="text-ink">
                the combination of a pinned-commit check, causally linked sandboxed PoC reproduction
                and signed receipts
              </strong>
              , plus a Claude Code session audit and a published negative control experiment. Each
              piece exists elsewhere in part; we have not exhaustively searched for the combination.
            </p>
          </div>
          <div className="rounded-2xl border border-line glass p-6">
            <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-muted">
              The incumbents, in one line each
            </p>
            <ul className="mt-4 space-y-4 text-[14.5px] leading-relaxed">
              <li><strong>MDASH</strong> — generates findings; seven researchers checked the rest by hand.</li>
              <li><strong>Anthropic OSS Scanner</strong> — generates reports; does not verify incoming ones.</li>
              <li><strong>SlopGuard</strong> — static existence checks and dedup; no PoC reproduction or receipts in its README.</li>
              <li><strong>Elastic AI triage</strong> — 8 stages, 85% agreement on 764 reports; reproduces in its own stack.</li>
              <li><strong>HackerOne Hai Triage</strong> — AI filtering plus human analysts who reproduce.</li>
              <li><strong>Semgrep / CodeQL</strong> — find new issues; do not adjudicate a report.</li>
              <li><strong>AI-text detectors</strong> — judge style, not evidence. SlopGate judges evidence, never authorship.</li>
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
            intro="The hallucinated preset cites verify_token_v2, a function that does not exist. The Evidence stage kills it in seconds — and shows its work. The real-bug preset reproduces and gets a signed receipt; the drafted fix needs a test runner, so it runs on a local install, not on this hosted demo."
          />
          <p className="mb-3 max-w-3xl text-[14.5px] leading-relaxed text-ink-soft">
            <strong className="text-ink">CONFIRMED</strong> means the proof of concept crashed the cited
            code in the sandbox and the traceback reaches the cited file; it does not mean the
            vulnerability is valid or exploitable.
          </p>
          <p
            role="note"
            className="mb-6 max-w-3xl rounded-xl border border-verdict-unconfirmed bg-verdict-unconfirmed/10 p-4 text-[14.5px] font-medium leading-relaxed text-ink"
          >
            Reports submitted to the public demo are visible to anyone; do not submit real undisclosed
            vulnerabilities.
          </p>
          <LiveDemo />
          <p className="mt-5 font-mono text-[12px] leading-relaxed text-muted">
            Presets run on the live backend against the seeded repos (py-buggy / ts-buggy, one
            planted bug each); PoCs execute in an isolated sandbox with no network. If the backend
            is unreachable, the panel says so and the four presets fall back to a labelled
            &ldquo;scripted walkthrough&rdquo; — never a fake live verdict.
          </p>
        </div>
      </section>

      {/* ============ PIPELINE ============ */}
      <section id="pipeline" className="mx-auto max-w-7xl scroll-mt-20 px-5 py-20 sm:px-8">
        <SectionHead
          index="04"
          eyebrow="How it works"
          title="Six checking stages. No model sets the verdict."
          intro="The verdict is a function of the evidence, computed by a decision table. An optional LLM can fill parser gaps and write explanation prose; it is off on the hosted deployment and cannot set a verdict. That line is the whole product."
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
              failure it claims to solve. So the Judge is a deterministic combiner. An optional LLM
              can write the human-readable explanation — it can never set a verdict bit.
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
      <section className="glass-deep border-t border-line text-cream">
        <div className="mx-auto max-w-7xl px-5 py-20 sm:px-8">
          <SectionHead
            index="05"
            eyebrow="Architecture"
            title="A broker with a deterministic gate in the middle."
            intro="Next.js on Vercel talks to a FastAPI broker. The broker orchestrates the six stages and signs every receipt with one broker key; the hash-chained receipt log is a per-instance file, not one chain across instances. The verdict path — Evidence, Dedup, Reproducer, decision table — makes no model call."
            dark
          />
          <div className="border-t border-line-dark pt-8">
            <div className="flex flex-col items-stretch gap-3 font-mono text-[12.5px] lg:flex-row lg:items-center">
              <span className="rounded-lg border border-cream/25 px-4 py-3 text-center">Next.js dashboard<br /><span className="text-cream/50">Vercel</span></span>
              <span className="text-center text-cream/40">── REST ──▶</span>
              <span className="rounded-lg border border-gate/70 bg-gate/10 px-4 py-3 text-center">FastAPI broker<br /><span className="text-cream/50">orchestration · rate limits · guards</span></span>
              <span className="text-center text-cream/40">──▶</span>
              <span className="rounded-lg border border-emerald-500/50 bg-emerald-500/10 px-4 py-3 text-center">Evidence · Reproducer · Dedup<br /><span className="text-emerald-300/80">deterministic core — no LLM</span></span>
              <span className="text-center text-cream/40">──▶</span>
              <span className="rounded-lg border border-cream/25 px-4 py-3 text-center">Vercel Sandbox<br /><span className="text-cream/50">PoC runs · isolated · no network</span></span>
            </div>
            <div className="rule-dark mt-6 flex flex-wrap gap-x-8 gap-y-2 pt-5 font-mono text-[11.5px] text-cream/55">
              <span>Parser / Fixer — rule-based; optional LLM gap-fill, off on hosted</span>
              <span>Judge — decision table, not a model</span>
              <span>Receipts — Ed25519, hash-chained per instance, offline-verifiable</span>
            </div>
          </div>
          <div className="mt-8 grid gap-6 md:grid-cols-2">
            <div className="rounded-2xl border border-line-dark p-6">
              <h3 className="font-display text-xl font-semibold">How a maintainer starts</h3>
              <p className="mt-2 text-[14.5px] leading-relaxed text-cream/70">
                Intake in this sprint: paste a report + repo URL, get a verdict in seconds.
                Next: a GitHub Private Vulnerability Reporting webhook, so reports arrive on
                their own. No integration is faked — what exists now and what is next are
                stated plainly.
              </p>
            </div>
            <div className="rounded-2xl border border-line-dark p-6">
              <h3 className="font-display text-xl font-semibold">Cost &amp; scale</h3>
              <p className="mt-2 text-[14.5px] leading-relaxed text-cream/70">
                The verdict path uses no language model. An optional LLM only fills parser gaps
                and writes explanation prose, and is off on the hosted deployment. Marginal cost
                per report is $0 on the default path; measured verdict latency median 0.287 s
                (docs/EVIDENCE.md). The report queue is a shared Postgres table; the receipt log
                is a per-instance file under /tmp.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* ============ MCP SETUP ============ */}
      <section id="mcp" className="glass-deep scroll-mt-20 border-t border-line text-cream">
        <div className="mx-auto max-w-7xl px-5 py-20 sm:px-8">
          <SectionHead
            index="06"
            eyebrow="MCP first"
            title="Plug it into Claude. It audits and fixes code whenever you ship."
            intro="The dashboard is the second face. The first is the MCP server: 18 tools over stdio, the same core package as the broker. In Claude Code it installs as a plugin in two lines."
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
          intro="Paste a URL or HTML and get a diagnosis: each slop marker found, the evidence, why it reads as slop, and how to fix it at the root. Built on a real pattern corpus: 146 examples analysed across two same-day samples (117 + 29), 32 recurring patterns distilled. 30 of the 32 were seen in at least 2 independent examples within their own sample; the other 2 were seen once and are kept on named-source corroboration, and say so. Quality over quantity: slop is highly repetitive, so the shared pattern is the signal."
        />
        <div className="flex flex-wrap items-center gap-4">
          <Link
            href="/diagnose"
            className="inline-flex items-center gap-2 rounded-full bg-gate px-6 py-3 text-[15px] font-semibold text-black transition-all hover:bg-cream active:scale-[0.97]"
          >
            Diagnose a site <ArrowRight className="h-4 w-4" />
          </Link>
          <p className="font-mono text-[12px] text-muted">
            Corpus: docs/slop-markers-mined.md and docs/CORPUS-EXPANSION-2026-12-02.md — marker, source, recurrence, human alternative.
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
            intro="Per-class results from the adversarial suite, with every miss named. These are numbers you can check by re-running the suite."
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
          intro="Every figure below comes from a saved run committed in docs/, under the final gate rules. The gate is a defect lint, not a quality score or an AI-slop detector; the last row says what these runs do not prove."
        />
        <GateEvidence />
        <p className="mt-5 font-mono text-[12px] text-muted">
          Raw runs: docs/SLOP100-BEFORE.json, docs/REBUILD-RESULTS.json, docs/SLOP-TO-PREMIUM.json, docs/FLOW-BROKEN-VS-FIXED.json, docs/CONTROL-RESULTS.json. Pages: examples/slop-to-premium.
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
              href="/about#demo"
              className="inline-flex items-center gap-2 rounded-full bg-gate px-6 py-3 text-[15px] font-semibold text-black transition-all hover:bg-cream active:scale-[0.97]"
            >
              Run the gate <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              href="/dashboard"
              className="inline-flex items-center gap-2 rounded-full border border-ink px-6 py-3 text-[15px] font-medium transition-all hover:bg-gate hover:text-black hover:border-gate active:scale-[0.97]"
            >
              See the queue
            </Link>
          </div>
          <p className="mx-auto mt-8 max-w-xl text-[13.5px] leading-relaxed text-muted">
            Built solo during the 1–7 Dec 2026 sprint for the Zyrelyx Global AI Hackathon.
          </p>
        </div>
      </section>
    </div>
  );
}
