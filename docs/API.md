# SlopGate internal API contract (Day 1, 2 Dec 2026)

All core code written fresh during the 1-7 Dec 2026 Zyrelyx sprint. No Yuzu/Koda code copied.

## Python core package: backend/slopgate/
- `evidence.py` — EvidenceAgent: clone repo at pinned commit (git), check file/function/commit existence via ripgrep + AST (Python `ast`, TypeScript via regex/tree-sitter fallback). Pure deterministic, no LLM.
  - `EvidenceAgent.check(repo_url, commit, claims) -> EvidenceReport` with per-claim results: EXISTS / MISSING, plus file paths and line numbers.
  - Must kill a hallucinated report (fake function name) in < 5s.
- `parser.py` — ParserAgent: extract structured claims from raw report text: files, functions, version/commit, steps, severity, PoC code. LLM optional; regex fallback must work with no API key.
- `reproducer.py` — ReproducerAgent: run PoC in sandboxed subprocess, 20s timeout, no network, temp dir only. Returns exit code, stdout, crash flag.
- `dedup.py` — DedupAgent: pgvector embeddings over past reports; fallback to TF-IDF cosine when no DB. Returns near-duplicates with similarity scores.
- `fixer.py` — FixerAgent: minimal patch + regression test for a reproduced bug; run the test suite on changed files.
- `judge.py` — Judge + ReceiptAgent: verdict CONFIRMED / UNCONFIRMED / HALLUCINATED / DUPLICATE, confidence breakdown, Ed25519-signed receipt (hash of report + commit + evidence + verdict), hash-chained log.
- `pipeline.py` — `run_pipeline(report_text, repo_url, commit) -> Verdict` orchestrating parser -> evidence -> reproducer -> dedup -> fixer -> judge.
- `models.py` — dataclasses: Report, Claim, Evidence, Verdict, Receipt.

## FastAPI broker: backend/app.py
- POST /api/v1/reports {report_text, repo_url, commit} -> {id, verdict, ...}
- GET  /api/v1/reports -> list (id, title, verdict, created_at)
- GET  /api/v1/reports/{id} -> full detail incl. evidence, receipt, fix diff
- GET  /api/v1/health -> {status}
- CORS open for the Next.js dashboard. In-memory store acceptable for the demo; Postgres+pgvector via docker-compose.yml for the real run.

## Wire shape (the contract the frontend codes against)

The backend speaks **snake_case** on the wire, everywhere. The
frontend's types are camelCase, and **all normalisation happens at the
API boundary** — `web/src/lib/api.ts` (`normalizeReport`,
`normalizeEval`) and `web/src/lib/diagnose.ts`
(`normalizeDiagnose`). No component ever touches snake_case, and the
normalisers degrade a missing field to a safe default instead of
crashing the page. (Found live 2 Dec 2026: the landing page crashed
on `perClass.map` and the dashboard on `r.repo.split(...)` because
live data arrived in wire shape and nothing normalised it.)

- POST /api/v1/reports
  - Request: `{report_text, repo_url, commit?, repo_path?}`.
    `repo_url` is the display identifier. `repo_path` is an optional
    local checkout to check against (relative paths resolve against
    the SlopGate project root, e.g. `demo-repos/py-buggy` for the
    seeded demo repos, which have no public remote to clone); when
    given, evidence / reproducer / fixer use it instead of cloning
    `repo_url`. When omitted, `repo_url` is cloned.
  - Response (Verdict): `{id, title, verdict, confidence,
    confidence_breakdown: {checks, explanation, ...}, report_text,
    repo_url, commit, severity, created_at, elapsed_seconds,
    evidence: {repo_url, commit, commit_exists, elapsed_seconds,
    error, items: [{claim_kind, claim_value, status, detail, path,
    line}], missing_count, existing_count} | null,
    reproducer: {ran, reproduced, crash, exit_code, stdout, stderr,
    timed_out, language, error, elapsed_seconds, sandbox,
    containment} | null,
    duplicates: [{report_id, title, similarity, verdict}],
    fix: {attempted, patch, patch_applied, regression_test,
    regression_test_path, tests_passed, test_output, note} | null,
    receipt: {report_id, report_hash, repo_url, commit, verdict,
    evidence_hash, prev_receipt_hash, receipt_hash, signature_hex,
    public_key_hex, created_at} | null}`.
  - Frontend mapping: `repo_url` -> `repo`, `created_at` ->
    `submittedAt`, `elapsed_seconds` -> `durationMs` (x1000),
    `report_text` -> `reportText`, evidence `items` -> `evidence.checks`
    (`{label: "<kind> <value> exists", detail, passed: status ==
    "EXISTS"}` plus a PoC check and a duplicate check),
    `report_hash` -> `receipt.reportHash`, `signature_hex` ->
    `receipt.signature`, `receipt_hash` -> `receipt.chainHash`,
    `fix.patch` -> `fix.diff` (file parsed from the `--- a/<path>`
    header), `severity` as extracted by the parser (default
    "Medium"), verdict -> `reportClass` (CONFIRMED real,
    HALLUCINATED hallucinated, DUPLICATE duplicate, UNCONFIRMED
    unreproducible).
- GET /api/v1/reports -> `[{id, title, verdict, repo_url, commit,
  severity, created_at}]` (the list carries repo/commit/severity so
  the dashboard queue renders without a detail fetch per row).
- GET /api/v1/eval -> `{status: "measured" | "pending", suite,
  labels_frozen: true, labels_note, per_class: {<class>: {correct,
  total}}, seeded_total: {correct, total, bar, met}, injection:
  {correct, note}, misses: [{id, class, expected, actual, correct,
  failure_mode}], failure_taxonomy: [{id, name, example, caught_by,
  verdict}], cases, how_to_reproduce, generated_at}`. Note
  `per_class` is an OBJECT keyed by class, not an array — the
  frontend maps it to a `perClass` array.
- POST /api/v1/diagnose `{url} | {html}` -> `{url, slop_score, band,
  findings: [{marker_id, name, category, weight, evidence: [strings],
  why_slop, fix, recurrence: {examples_seen_in, examples_analysed,
  share, statement}}], markers_found, markers_checked, corpus:
  {examples_analysed, signatures_distilled, k_floor,
  named_only_patterns, summary}}`. Frontend maps `marker_id` -> `id`,
  `name` -> `marker`, `weight` -> `severity` (3+ high, 2 medium,
  else low), `why_slop` -> `whySlop`, `fix` -> `fixAtRoot`,
  `recurrence` -> `seenIn`/`seenOutOf`, `markers_found` ->
  `score.markersFound`, `markers_checked` ->
  `score.totalPatterns`.

## Pipeline rules the wire depends on

- HALLUCINATED is TERMINAL. When the Evidence Agent deterministically
  disproves a claim (file/function/commit MISSING), the pipeline
  skips dedup, reproducer and fixer and returns HALLUCINATED with its
  evidence. A hallucinated report is never added to the dedup store,
  so a reworded resubmission is killed on its own evidence again,
  never re-labelled DUPLICATE. (Regression: a hallucinated report
  came back DUPLICATE in the demo because the repo clone had failed,
  evidence had nothing to disprove, and dedup matched the first
  submission at 0.84.)
- A verdict computed while the repo was unreachable (evidence errored)
  is never cached: an identical later submission must re-run the
  evidence, never be served the unevidenced verdict.
- A PoC crash that is only an import failure (ModuleNotFoundError /
  ImportError) is cannot-reproduce, never a reproduction — the PoC
  could not load the code under test, so the crash proves nothing
  about the reported bug.
- Dedup store is pre-seeded at broker startup with the 12 adversarial
  fixture reports (`backend/tests/adversarial_cases.json`, the single
  source of truth — report texts are never copied elsewhere), each
  carrying its frozen expected verdict under its fixture id. The
  Duplicate demo preset therefore returns DUPLICATE on a fresh
  backend, linked to the seeded original (e.g. `real-py-divide`,
  verdict CONFIRMED). Only a CONFIRMED report can anchor a duplicate
  — seeded or live — and only for a reworded resubmission of the same
  PoC, so the Real preset still returns CONFIRMED and the float /
  negative divide() variants (distinct real reports) are not flipped
  to DUPLICATE by the seed, in any click order: a DUPLICATE or
  UNCONFIRMED verdict is never itself added to the store, so the
  original can never be flagged as a duplicate of its own duplicate.
- Fixer: for a zero divisor the guard RAISES ValueError("division by
  zero"), preserving the error contract — it never returns a sentinel
  such as float('inf'), which would silently change the function's
  behaviour. The regression test asserts the raise
  (`pytest.raises(ValueError)` on the PoC's own call).

## Adversarial suite: backend/tests/
- 12 seeded reports: 4 real, 4 hallucinated, 2 duplicates, 2 unreproducible. At least 10/12 verdicts correct. `pytest` must pass with no network and no API key.

## Seeded demo repos: demo-repos/
- demo-repos/py-buggy/ — small Python repo with ONE real planted bug + tests.
- demo-repos/ts-buggy/ — small TypeScript repo with ONE real planted bug + tests.
- Each repo is a standalone git repo with its own README.

## MCP server: mcp-server/
- Python MCP SDK (modelcontextprotocol/python-sdk), stdio transport. Tools: audit_report, verify_claims, reproduce_poc, propose_fix, list_verdicts. Imports the core package above (add backend/ to sys.path). Config snippet + setup docs in docs/mcp-client-setup.md.

## Remote MCP endpoint: POST /mcp (broker)
- Stateless Streamable HTTP, one JSON-RPC 2.0 request per POST, no sign-in. Code: `backend/slopgate/mcp_http.py`, tests: `backend/tests/test_mcp_http.py` (17).
- Three tools: `verify_report`, `diagnose_slop`, `rebuild_page`. They call the same guarded code as the REST routes (SSRF guard, size limits, rate limit); results are capped at 24,000 characters.
- `verify_report` stores the report in the public demo queue, readable by anyone; the tool description and the web dialog say so. Do not send private reports.
- Tested against the live deployment on 5 Dec 2026:
  - official MCP Python SDK client (initialize, tools/list, tool calls);
  - Claude Code 2.1.319: `claude mcp add --transport http slopgate <url>` shows Connected, and a headless `claude -p` call of `diagnose_slop` returned score 7, "some slop markers";
  - Claude Code plugin `slopgate-remote` (one line each: `/plugin marketplace add vaibhav4046/slopgate`, then `/plugin install slopgate-remote@slopgate`): installed from the GitHub marketplace, showed Connected, and a headless `diagnose_slop` call returned score 7;
  - ChatGPT (free account, web): Plugins, Add, Add custom MCP server, No authentication, Connect; a chat then called `diagnose_slop` and returned the same score 7, "Some slop markers";
  - VS Code 1.138 and Cursor: the one-click links were checked against each app's own link handler code in the installed build (VS Code: JSON in the query, type http; Cursor: name plus base64 JSON config); the links were not clicked, so the install prompt was not seen;
  - claude.ai custom connector screen: not tested (the browser tool cannot open Claude settings and the built-in browser was signed out).
- The other 15 tools of the local server (`mcp-server/`) stay local-only.
