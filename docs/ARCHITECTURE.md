# Architecture: the Polira design harness

Polira is an MCP server a coding agent connects to while it builds a web page. The agent's own model writes the page. Polira supplies a sampled design direction, real photos, guardrails and a check loop, and keeps a taste ledger that learns from checks and ratings.

Polira was formerly SlopGate. Internal names still use the old one: the Python package `slopgate`, the `SLOPGATE_*` env vars, and the hosts `slopgate-api.vercel.app` (broker) and `slopgate-ten.vercel.app` (website).

This file describes the code in this repo. Behaviour, storage and limits are in more detail in `docs/HARNESS.md`.

## The loop

```mermaid
flowchart LR
    Agent["Coding agent<br/>(e.g. Claude Haiku in Claude Code)"]
    Sampler["Genome sampler<br/>genome.py, learn.py, canon.py"]
    Brief["Brief<br/>brief.py, recipes.py, motifs.py, styles.py"]
    Photos["CC0 photos<br/>photos.py (Openverse)"]
    Page["The page the agent built"]
    Check["check_site<br/>delta.py, lint.py, house.py, frames.py"]
    User["The user"]
    Ledger["Taste ledger<br/>learn.TasteLedger"]

    Agent -- "design_brief" --> Sampler --> Brief
    Photos --> Brief
    Brief -- "direction, tokens, art, guardrails" --> Agent
    Agent -- "find_images" --> Photos
    Agent -- "builds" --> Page
    Page -- "html + genome_id" --> Check
    Check -- "surgical delta (max 3 passes)" --> Agent
    Check -- "lint reward" --> Ledger
    User -- "1-5 stars" --> Agent
    Agent -- "rate_design" --> Ledger
    Ledger -- "Beta posteriors for the next draw" --> Sampler
```

1. **Sample.** `design_brief` asks the ledger for a genome: one value on each of eight axes (lineage, grid, type, colour, motion, motif, component, density). Each axis value has a Beta posterior. The draw is Thompson sampling, with a 20% uniform draw per axis (`EXPLORE_FLOOR`). Of 8 candidates, any within 2 axes of one of the last 24 genomes is rejected, and the least similar survivor wins. There are 28,094,155 valid genomes (`compute_taste_space_size()`).
2. **Pin the style.** If the request names a style, its canon (`canon.py`) fixes the allowed grounds, accent hues, type class, textures and grid. Sampling only varies values inside the canon.
3. **Write the brief.** `brief.py` turns the genome into a brief of at most 12,000 characters: a palette fitted to WCAG AA with its contrast table, a fonts link, `:root` tokens, base and grid CSS, a layout plan for the page type, motion recipes, finished SVG art, photo queries, banned patterns and the loop. The broker route also searches photos and puts up to two real URLs into the brief.
4. **Build.** The agent builds the page from the brief and calls `find_images` for any other photo slot.
5. **Check.** `check_site` with the `genome_id` runs the design lint, the house-style tells, the empty-frame checks and the content checks, and returns the pass number and a surgical delta in the genome's own tokens. The agent applies it and checks again. It stops when clean or after 3 passes (`MAX_PASSES`).
6. **Learn.** Each of the first 3 checks of a genome this server issued adds its lint reward to the ledger. `rate_design` adds the user's stars 3 times (`STAR_WEIGHT`). The next brief draws from the updated posteriors.

## One agent session, and what happens when something fails

```mermaid
sequenceDiagram
    participant A as Coding agent
    participant M as MCP /mcp (FastAPI, stateless)
    participant L as Taste ledger (Postgres)
    A->>M: design_brief(product)
    M->>L: issue genome_id (gemit row)
    M-->>A: brief, at most 12,000 characters
    loop at most 3 passes
        A->>M: check_site(html, genome_id)
        M->>L: re-read store, log pass n
        M-->>A: findings + exact edits
        A->>A: apply the edits
    end
    A->>M: hear_page(html)
    M-->>A: spoken lines, "!" = WCAG 2.2 problem
    A->>M: rate_design(genome_id, stars)
```

A real recorded session of this loop, with every call timed, is in `benchmarks/live-session-physio/`.

| What goes wrong | What happens | Where |
|---|---|---|
| A `url` points at a private, loopback or metadata address, or redirects to one | Refused (400); every redirect is re-checked | `guard.py` |
| The page cannot be fetched | 502 with a short message; the agent can pass `html` instead | `app.py` `_fetch` |
| Too many calls from one IP | 429, with separate hourly buckets for cheap and costly routes | `guard.py` `RateLimiter` |
| Pasted HTML over 300,000 characters | 413 | `app.py` |
| A tool argument has the wrong type or range | A tool error (`invalid arguments: ...`), not a server error | `mcp_http.py` |
| The photo search fails | The brief uses its SVG art instead; a brief never fails because of photos | `brief.py` `_found_photos` |
| The brief would exceed 12,000 characters | Trimmed through fixed levels until it fits; a test covers every style and page type | `brief.py` `TRIM` |
| The database is slow or down | Writes are logged and kept in memory; reads keep what the instance already knows | `store.py`, `learn.py` `sync` |
| Another server instance issued a brief or logged a pass | The ledger re-reads the store (at most every 2 s), so ratings and pass numbers agree across instances once the store has synced. Known limit: the pass number is read then written, so two checks of one genome that hit different instances within the same 2 s can both get the same number (a lock covers one process only). The number is a display and delta aid, not a security or correctness control; an atomic store-side counter would close it | `learn.py` `sync` |
| The page's own text tries to give the agent orders | It is read out between `--- page text ... ---` markers, and no page line can start with `!`, so it cannot pass as a finding | `hear.py` `hear_text` |

## Module map

Design harness, in `backend/slopgate/design/`:

| Module | What it does |
|---|---|
| `genome.py` | The eight axes and their named values, compatibility rules (lineage-only values, pair bans), genome ids, and `compute_taste_space_size()`. |
| `canon.py` | Per-style hard anchors: allowed grounds, accent hue families, type class, ornament, textures, grids, and which `check_site` rules a style breaks on purpose (`allowed_rules`, e.g. glow for neon). |
| `styles.py` | The style library: 37 named styles, each a set of constraints (palette ranges, font pairs, motion vocabulary, layout moves, traps). |
| `brief.py` | `design_brief()`: genome to brief text and tokens. Also `find_images()` for the tool. `MAX_PASSES = 3`. |
| `recipes.py` | Motion recipes (CSS, reduced-motion safe) and page layouts for the six page types: landing, app, dashboard, portfolio, store, docs. |
| `motifs.py` | Finished inline SVG motifs, one family per style, coloured from the brief's palette. Decorative, no text, under 6 KB each. |
| `photos.py` | Openverse photo search, CC0 and public-domain mark by default. Ranks by subject, drops signs and illustrations, builds `credit_html`. No API key; returns `[]` on any failure. |
| `delta.py` | The inner loop of `check_site`: findings, pass number and a surgical delta (replace, delete, css lines). |
| `house.py` | Counts the five AI house-style tells (warm off-white ground, italic accent word, uppercase kicker, pill-button pair, default font stack), each with a fix. |
| `frames.py` | Empty or placeholder image frames, and hero art that sits below the first screen. Regex over HTML, not layout. |
| `learn.py` | `TasteLedger`: Beta posteriors per axis value and pair, Thompson sampling, the recent-genome history, check and star rewards, `HARD_NEGATIVE` priors. Also the older direction bandit used by `fix_site`. |
| `lint.py` | The static design lint `check_site` uses: HTML and inline CSS in, a 0-100 score and a fix list out. It reads the page's own CSS with a small cascade; no browser. |

Broker and transport:

| File | What it does |
|---|---|
| `backend/slopgate/mcp_http.py` | Remote MCP over stateless Streamable HTTP: JSON-RPC 2.0 on one POST, `initialize`, `tools/list`, `tools/call`, `ping`. Transport only; results capped at 24,000 characters. |
| `backend/app.py` | FastAPI broker. Defines the MCP tools and the REST routes, rate limits and size guards. |
| `backend/slopgate/store.py` | Storage: `FeedbackStore` (Postgres or memory), `TasteFileStore` (JSON file), `make_taste_store()`. |
| `api/index.py`, `vercel.json` | Runs the broker as a Vercel Python Function. |

## Routes in `backend/app.py`

Harness:

| Route | Purpose |
|---|---|
| `POST /mcp` | MCP endpoint. Tools: `design_brief`, `find_images`, `check_site`, `hear_page`, `rate_design`, plus the older `fix_site`, `fix_writing`, `verify_report`. Batches of up to 20 messages; bodies over 2,500,000 bytes are refused. `GET /mcp` answers 405 with the tool list. |
| `POST /api/v1/brief` | Same as `design_brief`. Body: `product` (2-300 chars), optional `style`, `page`, `audience`, `genome_id`. |
| `GET` / `POST /api/v1/images` | Same as `find_images`. `query` (2-100 chars), `count` 1-8 (default 4). |
| `POST /api/v1/rate` | Same as `rate_design`. Returns 201. Only for genomes this server issued. |
| `GET /api/v1/learning` | Rating stats; the taste ledger summary is under `taste`. |

`check_site` is MCP only. Full list, including the older routes: `docs/API.md`.

## Storage

| Data | Where |
|---|---|
| Taste ledger rows (`gemit`, `gpass`, `g`, `g2`, `gd`, `gfind`, `grate` keys) | The `feedback` table when `DATABASE_URL` is set; a JSON file when `SLOPGATE_TASTE_LEDGER_PATH` is set; otherwise process memory. |
| Recent-genome history (last 24) | Process memory, shared by everyone on one server process. |
| `rate_design` note | Validated, then dropped. Never stored. |
| `find_images` | Nothing stored. Results are cached in memory by query. |

The full per-tool table is in `docs/HARNESS.md`.

## Public-host guards

With `SLOPGATE_PUBLIC=1` (set on the hosted broker):

- Per-IP rate limits per hour: briefs and image searches share 120 (`SLOPGATE_LIGHT_RATE_LIMIT_PER_HOUR`); ratings 20 (`SLOPGATE_RATING_LIMIT_PER_HOUR`); `check_site` and the older costly routes share 30 (`SLOPGATE_RATE_LIMIT_PER_HOUR`).
- The client IP comes from the platform's own header, never the first `x-forwarded-for` entry, which a client can forge.
- Pasted HTML over 300,000 characters is refused (413).
- A `url` is fetched through the SSRF guard in `backend/slopgate/guard.py`: private, loopback and metadata addresses are refused and every redirect is re-checked.
- Errors return JSON with no stack trace.

## Hosting

- **Broker:** FastAPI as a Vercel Python Function (`api/index.py`) at https://slopgate-api.vercel.app. Deploy steps and env vars: `docs/DEPLOY.md`.
- **Website:** Next.js on Vercel at https://slopgate-ten.vercel.app (`web/`). It calls `POST /api/v1/brief`.
- **Database:** Postgres when configured; memory otherwise.

## Older parts still in the repo

Earlier versions of this project are still here and still tested, but they are not the harness:

- `fix_site` and `POST /api/v1/fix`: rebuild a page from its own words and host it (`backend/slopgate/rebuild.py`, `backend/slopgate/builds.py`, `design/restyle*.py`).
- `fix_writing` and `POST /api/v1/humanize`: a plain-language rewriter (`backend/slopgate/humanize.py`).
- `verify_report` and `POST /api/v1/reports`: the SlopGate bug-report verifier (parser, evidence, sandboxed reproducer, dedup, judge, signed receipt) in `backend/slopgate/`.
- The local stdio MCP server in `mcp-server/server.py` and the local plugin in `.claude-plugin/`, built for the verifier and the page gate.

Their write-ups from earlier versions are in `docs/EVAL.md`, `docs/GATE.md`, `docs/REBUILD.md`, `docs/EVIDENCE.md` and `docs/archive/`.
