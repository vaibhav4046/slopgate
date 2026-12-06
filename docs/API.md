# Polira API

Polira was formerly SlopGate; the package and hosts keep the old name. The design-harness routes come first. The rest of this file is the contract from earlier versions (bug-report verifier, page fixing), which is still served.

## Design harness routes (`backend/app.py`)

| Route | Body or query | Returns |
|---|---|---|
| `POST /api/v1/brief` | `product` (2-300 chars, required), `style` (up to 80), `page` (`landing`, `app`, `dashboard`, `portfolio`, `store`, `docs`; default `landing`), `audience` (up to 200), `genome_id` (to get an earlier brief again) | The brief: `genome_id`, `text` (the brief an agent reads, at most 12,000 characters) and its parts as fields (`palette`, `contrast`, `fonts`, `tokens_css`, `base_css`, `grid_css`, `motion`, `svg`, `photos`, `banned`, `canon` and more). 400 on a bad `genome_id`. |
| `GET /api/v1/images` | `query` (2-100 chars), `count` (1-8, default 4) | `{query, photos, text}`: CC0 and public-domain photos from Openverse, each with url, width, height, licence and `credit_html`. |
| `POST /api/v1/images` | `{query, count}` as above | Same. |
| `POST /api/v1/hear` | `html` (pasted page) or `url` (public address, fetched through the SSRF guard) | `{lines: [{kind, spoken, issue, wcag}], issues, summary, spoken_text, lang, title}`: what a screen-reader user hears, in reading order, with WCAG 2.2 problems marked. An approximation from static HTML, not output from NVDA or VoiceOver. 400 when neither is given. |
| `POST /api/v1/rate` | `genome_id`, `stars` (whole number 1-5), optional `note` (up to 280 chars, validated and not stored) | 201 `{stored, genome_id, stars, note_stored: false, weight}`. 400 if this server never issued the genome. |
| `GET /api/v1/learning` | none | `{directions, total, algorithm, taste}`. Taste-ledger keys (they contain `:`) are left out of `directions` and `total` and summarised under `taste`. |

`check_site` with a `genome_id` (the inner loop: pass number, findings, surgical delta) is MCP only.

Rate limits apply on the public host only (`SLOPGATE_PUBLIC=1`), per client IP per hour: briefs, image searches and `hear` with pasted `html` share `SLOPGATE_LIGHT_RATE_LIMIT_PER_HOUR` (default 120); ratings use `SLOPGATE_RATING_LIMIT_PER_HOUR` (default 20); `check_site`, `hear` with a `url` and the older costly routes share `SLOPGATE_RATE_LIMIT_PER_HOUR` (default 30).

### MCP tools at `POST /mcp`

| Tool | Arguments | REST twin |
|---|---|---|
| `design_brief` | `product`, `style`, `page`, `audience`, `genome_id` | `POST /api/v1/brief` |
| `find_images` | `query`, `count` | `/api/v1/images` |
| `check_site` | `html` or `url`, optional `genome_id` | none |
| `hear_page` | `html` or `url` | `POST /api/v1/hear` |
| `rate_design` | `genome_id`, `stars`, `note` | `POST /api/v1/rate` |
| `fix_site` | `url` or `html`, `variation`, `style`, `mode` | `POST /api/v1/fix` |
| `fix_writing` | `text` | `POST /api/v1/humanize` |
| `verify_report` | `report_text`, `repo_url`, `commit` | `POST /api/v1/reports` |

## Earlier contract (2 Dec 2026)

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
API boundary** — `web/src/lib/api.ts` (`normalizeFix`,
`normalizeHumanized`). No component ever touches snake_case, and the
normalisers degrade a missing field to a safe default instead of
crashing the page. (Found live 2 Dec 2026: the landing page crashed
on `perClass.map` and the dashboard on `r.repo.split(...)` because
live data arrived in wire shape and nothing normalised it.)

- POST /api/v1/reports
  - Request: `{report_text, repo_url, commit?, repo_path?}`.
    `repo_url` is the display identifier. `repo_path` is an optional
    local checkout to check against (relative paths resolve against
    the Polira project root, e.g. `demo-repos/py-buggy` for the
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

## Hosted fix flow (broker)

One call rebuilds a page and hosts the result at an unguessable link. Code: `backend/slopgate/builds.py` (ids, summary, agent text), `backend/slopgate/store.py` (`BuildStore`, `FeedbackStore`), routes in `backend/app.py`, tests in `backend/tests/test_fix_api.py`.

- `POST /api/v1/fix` `{url | html, variation?: int 0..50, style?: 8 hex chars}` -> `{id, preview_url, before_url, source_url, style, name, direction: {key, label, mood}, before: {slop_score, design_score, failed: [{id, message, fix}] (top 5)}, after: {slop_score, design_score}, removed, needs_human, fixed, variation}`. The page itself is not in the response unless `?include=html`. Same guards as `/api/v1/rebuild`: a url must pass the SSRF guard, html is size-limited on the public host, and the public-host rate limit applies (shared with the other costly routes). Before rebuilding it reads the stored ratings and passes them to `rebuild_html(html, source_url, direction_key=None, variation=N, weights={direction_key: {"n", "sum"}})`. Each rating of 4 or 5 adds 0.25 to that direction's `sum` in `weights` (a small push toward looks people liked; `n` is unchanged and `/api/v1/learning` still reports the raw mean).
- Style memory: every response carries `style`, an 8-character unguessable code for the look of that build. The build record keeps the direction key, the variation and the engine's `style_params` (if the engine returns none, only direction key and variation are kept). Send `style` on a later `/fix` to give another page the same look: the stored direction key and variation are passed to `rebuild_html` (they win over `variation` in the request), and `style_params=` too when the engine's signature accepts it (checked with `inspect.signature`, so an older engine still works). The same code is returned. A malformed code is 422, an unknown one is 404, and neither reaches the engine.
- `before_url` and `source_url`: for pasted html the original is kept and `before_url` points at it; for a url input `before_url` is null and `source_url` is the address that was given. `GET /p/{id}/before` serves the kept original after it has been rewritten without `<script>`, `<base>`, `<meta http-equiv=refresh>`, `on*` attributes, `javascript:` links, `srcdoc` and comments, with the same strict CSP as `/p/{id}` plus an explicit `script-src 'none'`. A paste over 400,000 characters is not kept. For a url input it answers 404 `{detail, open: <url>}`; for anything else not kept, 404 `{detail}`.
- `preview_url` is built from `SLOPGATE_PUBLIC_URL` if set; otherwise the request's own base URL when the server runs locally; otherwise `https://slopgate-api.vercel.app` (the public host never trusts the Host header for links).
- `GET /p/{id}` serves the stored page as `text/html` with `Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; img-src https: data:; base-uri 'none'; form-action 'none'; frame-ancestors *`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `X-Robots-Tag: noindex`, `Cache-Control: public, max-age=300`. The page is not modified. `GET /p/{id}/download` is the same page with `Content-Disposition: attachment`. A malformed or unknown id is 404.
- `GET /api/v1/builds/{id}` -> the summary above.
- `POST /api/v1/feedback` `{build_id, rating}` -> 201 `{stored, build_id, direction, rating}`. `rating` must be a whole number 1 to 5 (no `true`, no `"4"`, no `4.5`). The direction comes from the stored build, never from the request. Unknown build is 404; rate-limited like `/fix`. One stored row per call.
- `GET /api/v1/learning` -> `{directions: {<key>: {n, mean}}, total, algorithm}`; `algorithm` is a plain statement of how the ratings are used (counts and sums per direction passed to the design engine as weights; not a retrained model).
- `POST /api/v1/humanize` `{text}` (1 to 20,000 characters) -> whatever `slopgate.humanize.humanize(text)` returns (a dict; a bare string is wrapped as `{text}`). The module is imported on demand: when it is not installed the route answers 404 `humanize is not available on this host`, so a web page can detect the feature. Whitespace-only text is 400; the public-host rate limit applies.
- `POST /api/v1/rebuild` is unchanged.
- Storage: Postgres when `SLOPGATE_DATABASE_URL` is set, else memory (per process, capped at 200 builds / 5000 ratings; a rebuilt page over 400,000 characters is refused with 413). Writes always also land in memory, and a database outage never raises to the caller. Tables, already created in the live database: `builds(id text primary key, created_at text, data jsonb)` and `feedback(id bigserial primary key, created_at text, build_id text, direction text, rating int)`. Build ids are 12 hex characters from `secrets.token_hex`.

## Remote MCP endpoint: POST /mcp (broker)
- Stateless Streamable HTTP, one JSON-RPC 2.0 request per POST, no sign-in. Code: `backend/slopgate/mcp_http.py`, tests: `backend/tests/test_mcp_http.py`.
- The harness tools are listed at the top of this file. The four older tools below were written for an agent deciding when to call them. They call the same guarded code as the REST routes (SSRF guard, size limits, rate limit); results are capped at 24,000 characters.
  - `fix_site` `{url | html, variation?, style?}`: use when the user shares a website address or pasted page and wants it fixed, redesigned or made production quality. Returns short text: the name, the chosen direction, design and slop score before and after, `preview_url`, what was removed and why (at most 8 lines), the questions only the user can answer (from `needs_human`), and `before_url` when the original was kept, the line "Reuse style=XXXXXXXX on your next site to keep this look.", and one closing instruction: give the user the link, ask the questions, re-run with `variation=N` for a different direction. It stores the build, so it is not marked read-only. The page HTML is never in the result.
  - `check_site` `{url | html}`: use on a page the agent just wrote or changed. Returns the content problems and the failed design checks, each with its fix, so the agent can edit its own code and call it again. Read-only; nothing is stored. The design checks come from `slopgate.design.lint.lint_html(html)` when the engine has it, otherwise from the `before` half of a full `rebuild_html` (same checks, one extra render).
  - `fix_writing` `{text}`: use when the user wants text rewritten so people can read it: plainer words, shorter sentences, no buzzwords; it never adds facts. Calls the same `slopgate.humanize` module as the REST route (a missing module is a tool error, not a crash). Returns the readability line first, then the rewritten text, then a numbered change list (at most 20, then a count of the rest). Read-only.
  - `verify_report`: unchanged.
- The earlier tools `diagnose_slop` and `rebuild_page` are gone from `/mcp`; the REST routes `/api/v1/diagnose` and `/api/v1/rebuild` remain.
- `verify_report` stores the report in the public demo queue, readable by anyone; the tool description and the web dialog say so. Do not send private reports.
- Testing notes. The client tests below were run on 5 Dec 2026 against the earlier tool set (`verify_report`, `diagnose_slop`, `rebuild_page`); `fix_site`, `check_site` and `fix_writing` have so far been tested only with FastAPI `TestClient` and a stand-in for the design engine, not against the live deployment or a real client.
- Earlier tool set, tested against the live deployment on 5 Dec 2026:
  - official MCP Python SDK client (initialize, tools/list, tool calls);
  - Claude Code 2.1.319: `claude mcp add --transport http slopgate <url>` (the old name) shows Connected, and a headless `claude -p` call of `diagnose_slop` returned score 7, "some slop markers";
  - Claude Code plugin `slopgate-remote` (one line each: `/plugin marketplace add vaibhav4046/slopgate`, then `/plugin install slopgate-remote@slopgate`): installed from the GitHub marketplace, showed Connected, and a headless `diagnose_slop` call returned score 7;
  - ChatGPT (free account, web): Plugins, Add, Add custom MCP server, No authentication, Connect; a chat then called `diagnose_slop` and returned the same score 7, "Some slop markers";
  - VS Code 1.138 and Cursor: the one-click links were checked against each app's own link handler code in the installed build (VS Code: JSON in the query, type http; Cursor: name plus base64 JSON config); the links were not clicked, so the install prompt was not seen;
  - claude.ai custom connector screen: not tested (the browser tool cannot open Claude settings and the built-in browser was signed out).
- The other 15 tools of the local server (`mcp-server/`) stay local-only.
