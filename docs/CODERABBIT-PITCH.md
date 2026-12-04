# CodeRabbit pitch — SlopGate first

**For:** the CodeRabbit Senior Applied AI Engineer — LLM Evaluation &
Agentic Systems role ($200,000–$300,000 + equity, via recruiter
Timothy S, 2 Dec 2026). **Lead with SlopGate.** ReviewGate is
superseded — SlopGate is the product (see `docs/REDIRECT-2026-12-02.md`).

**Status:** pitch summary only. No application submitted, no resume
sent. The recruiter is unverified (personal Gmail, no firm named) —
see the reply draft at
`~/workspace/coderabbit-recruiter-reply-2026-12-02.md`. Do not send a
resume until the firm + Ashby link check out, or apply on CodeRabbit's
own Ashby board directly.

## What SlopGate is (one paragraph)

SlopGate is an autonomous verifier that proves or kills AI-generated
vulnerability and bug reports against the actual code — before a human
wastes their time on a fake. A maintainer pastes a report; SlopGate
clones the repo at the pinned commit, checks every claim against the
real code, reproduces the proof-of-concept in a sandbox, dedups
against past reports, drafts a fix for real bugs, and returns a signed
verdict — CONFIRMED / UNCONFIRMED / HALLUCINATED / DUPLICATE — with
an Ed25519-signed receipt. It is also a Slop Diagnosis engine (why a
page reads as AI slop, marker by marker, with remediation) and an MCP
server for Claude Code and Codex, with a verify-on-ship loop that
audits code as it ships. Built during the Zyrelyx Global AI Hackathon
sprint, 1–7 Dec 2026. Repo: public `slopgate` (to be pushed — see the
push commands in the final report).

## The evidence (measured 2–4 Dec 2026 — see `docs/EVIDENCE.md`)

| Claim | Number |
|---|---|
| Eval (seeded + injection + real-repo curl) | **15/15** |
| Benchmark accuracy (13 cases) | **1.000**, per-label precision/recall/F1 all 1.000 |
| Verdict latency (4 Dec, Windows laptop) | median **0.287s**, p95 **8.856s** |
| Backend suite (4 Dec, isolated env) | **318 passed, 5 skipped, 0 failed** |
| Judge novel probes re-run (T1–T12 + extra) | **13/13** |
| Diagnose probes (D1–D6) | 34/100 slop fixture, 0/100 clean, 32 signatures |
| MCP server | **13 tools**, also a Claude Code plugin |
| Hosted broker (4 Dec) | live at slopgate-api.vercel.app; PoCs in Vercel Sandbox; 4/4 unsafe inputs refused |
| Live frontend ↔ broker check | **22 live + 3 down-mode checks PASS** |
| End-to-end autonomous run | **15/15**, 15 receipts verified offline |
| Corpus | 146 examples analysed, 32 patterns distilled; labeled corpus 47 items (31 slop / 16 real) |
| Remediation | sloppy page **34/100 → 15/100** after automated removal |

What is NOT claimed: no LLM-only baseline (no API key in the
environment; the Judge LLM is explanation-only by design), no durable
hosted queue, no billion-example corpus.

## How it maps to the role

The role is evaluation-led LLM systems and agentic systems. SlopGate
is exactly that work, end to end:

| Role area | SlopGate proof |
|---|---|
| **LLM evaluation** | Frozen adversarial suite (12 seeded + injection + 2 real-repo cases), failure taxonomy F1–F10, per-label precision/recall/F1, naive baselines actually run (always-CONFIRMED 4/13, always-UNCONFIRMED 2/13), judge novel probes re-run 13/13. The eval is the product, not an afterthought. |
| **Agentic systems** | Six-stage pipeline (Parser → Evidence → Reproducer → Dedup → Fixer → Judge) with deterministic handoffs, a sandboxed tool-use loop (bwrap: user + network namespaces, read-only root, 20s timeout), PoCs in Vercel Sandbox microVMs on the hosted broker, and an MCP server exposing 13 tools to Claude Code and Codex. |
| **RAG / retrieval** | Dedup over past reports: TF-IDF cosine now, pgvector embeddings in Postgres when configured; the corpus is a distilled pattern library (146 examples → 32 recurring patterns, K≥2 rule), not a raw dump. |
| **Reliability** | Deterministic verdicts (no LLM sets a verdict bit); bias to UNCONFIRMED on ambiguity; causal-link reproduction (a crash only counts if the traceback reaches the cited code); network errors by exception type, not regex; graceful degradation (Redis down → in-memory cache, no LLM key → deterministic only, Postgres down → TF-IDF fallback); health endpoints report which fallback is active. |
| **Production** | FastAPI broker, Next.js dashboard, Docker Compose (Postgres + pgvector, Redis, broker), Kubernetes manifests with HPA, Ed25519-signed hash-chained receipts verifiable offline, structured eval + benchmark artefacts committed in the repo. |
| **Code review (CodeRabbit's own problem)** | SlopGate verifies code-review findings against the real code — the same job CodeRabbit does, with evidence instead of vibes. The verify-on-ship Skill + hook brings the check inside the Claude loop, so AI-written code is verified before it lands. |

## The honest limits (say these, don't hide them)

- Senior bar is 5+ years production ML/LLM + 2 years GenAI. Vaibhav's
  proof is strong for an early-career engineer; it is not 5 years of
  production ML. This is a stretch role.
- US-based (San Francisco, hybrid per the listing — not "US remote"
  as the recruiter wrote). It does nothing for the UK Skilled Worker
  plan or the 31 May 2027 Student-visa deadline. The UK plan stays
  the priority.
- Deployed on Vercel (site and broker), but the hosted report queue
  is in memory per function instance, so it is not durable.
- C/C++ reproduction is evidence-only today; Python + TypeScript
  reproduce.

## What to link in the reply / application

1. **SlopGate repo** (public `slopgate`, to be pushed) — the lead
   proof. `docs/EVIDENCE.md` is the numbers index; `README.md` has
   the novelty claim + disclosure.
2. **Demo video** `video/slopgate-demo.mp4` — re-recorded against
   the real seeded repos, under 3 minutes, with a Slop Diagnosis beat.
3. **Koda** (research agent, 240/240 tests, 9/9 trap pack) and
   **Yuzu** (446 tests, Ed25519 receipts) — supporting proof, after
   SlopGate, not before it.
4. **Two CodeRabbit PRs** (local, ready to push from his fork):
   `coderabbitai/skills` — states the positive completion gate for
   local reviews (closes the residual gap in issue #77); and
   `coderabbitai/awesome-coderabbit` — fixes two dead links in the
   README (fixes issue #7). Exact push commands are in
   `~/workspace/coderabbit-diagnosis-2026-12-02.md` §4–§5.

## CV note

Build the tailored CodeRabbit CV from master v4 with the header
"Applied AI Engineer | LLM Evals, Agents and Code Review", profile
leading with **SlopGate** (15/15 eval, 13/13 benchmark, 252-test
suite, MCP server, verify-on-ship loop), then Koda and Yuzu. Skills
ordered to the JD: LLM eval/benchmarking, agents, RAG/vector DBs,
Python + TypeScript, reliability/production. Attach it only after the
recruiter confirms the firm + Ashby link, or attach it to the Ashby
application directly. Never send it to the personal Gmail unverified.
