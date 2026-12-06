# Polira

**A design harness for AI coding agents. The agent's model builds the page; Polira gives it a direction, real photos, guardrails and a check loop over MCP.**

Polira was formerly SlopGate. The repo, package, URLs and env vars still use the old name (`vaibhav4046/slopgate`, `slopgate-ten.vercel.app`, `slopgate-api.vercel.app`, the Python package `slopgate`, `SLOPGATE_*`).

Built for the Zyrelyx Global AI Hackathon (1-7 Dec 2026).

## Try it in 30 seconds

Open https://slopgate-ten.vercel.app and type what your page is for into the **Try a brief** box (for example "a neighbourhood bakery, art deco"). You get the brief an agent would get: a genome id, a palette with its contrast table, a fonts link, CSS tokens, a layout plan, motion code, SVG art and photo suggestions.

## Connect it to your agent

Remote MCP endpoint: `https://slopgate-api.vercel.app/mcp` (stateless Streamable HTTP, no sign-in).

**Claude Code**, one line:

```
claude mcp add --transport http polira https://slopgate-api.vercel.app/mcp
```

Or install the plugin, which also adds a skill that tells Claude when to call each tool:

```
/plugin marketplace add vaibhav4046/slopgate
/plugin install slopgate-remote@slopgate
```

**Cursor**: add the server to `~/.cursor/mcp.json` (or `.cursor/mcp.json` in a project):

```json
{ "mcpServers": { "polira": { "url": "https://slopgate-api.vercel.app/mcp" } } }
```

Then ask for a page: "build a landing page for a dog walker". The agent should call `design_brief` first.

## How it works

```mermaid
flowchart LR
    Agent["Coding agent<br/>(e.g. Claude Haiku in Claude Code)"]
    Sampler["Genome sampler<br/>genome.py, learn.py, canon.py"]
    Brief["Brief<br/>brief.py, recipes.py, motifs.py, styles.py"]
    Photos["CC0 photos<br/>photos.py (Openverse)"]
    Page["The page the agent built"]
    Check["check_site<br/>delta.py, lint, house.py, frames.py"]
    User["The user"]
    Ledger["Taste ledger<br/>(Beta posteriors per axis value)"]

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
    Ledger -- "next draw" --> Sampler
```

1. **Direction.** `design_brief` samples a design genome: one value on each of eight axes (lineage, grid, type, colour, motion, motif, component, density). There are 28,094,155 distinct valid genomes, counted exactly by `compute_taste_space_size()` in `backend/slopgate/design/genome.py`. The brief turns the genome into things a small model can copy: an AA-checked palette, a fonts link, `:root` tokens, base and grid CSS, motion recipes that respect reduced motion, finished inline SVG art and a layout plan.
2. **Real assets.** When a camera can see the subject, the brief includes up to two real CC0 or public-domain photos from Openverse, with width, height and a credit line. `find_images` fills any other photo slot.
3. **Guardrails.** Each named style has a fixed canon (grounds, accent hues, type class, ornament) that the sampler cannot override. Each brief bans the AI "house style": a cream background, an italic accent word in the headline, a small uppercase kicker, a pair of pill buttons, a default font stack.
4. **Check loop.** `check_site` with the `genome_id` returns the pass number, the findings and a surgical delta written in the genome's own tokens (lines to replace, elements to delete, CSS to add). The agent applies it and checks again, at most 3 times.
5. **Taste ledger.** Each of the first 3 checks rewards the genome with its lint score (less from pass 2 on). Every star rating from the user counts 3 times as much. The next brief is a Thompson draw over those rewards, with 20% uniform exploration and a rule that rejects genomes too close to the last 24.

Full detail, storage table and limits: [docs/HARNESS.md](docs/HARNESS.md). Module map: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

### MCP tools

| Tool | What it does |
|---|---|
| `design_brief` | One art direction for a page, with a `genome_id`. Call it first. |
| `find_images` | CC0 and public-domain photos for a query, with size and credit. |
| `check_site` | Design and honesty findings for `html` or `url`. With a `genome_id`: pass number and a surgical delta. |
| `hear_page` | What a screen-reader user hears, line by line, for `html` or `url`; `!` marks a WCAG 2.2 problem. An approximation from static HTML, not a real screen reader. |
| `rate_design` | Sends the user's 1-5 stars for a genome this server issued. |

The same server also has older tools from earlier versions: `fix_site` (rebuild a page from its own words), `fix_writing` (plain-language rewrite) and `verify_report` (check an AI-written bug report against the code). REST routes are listed in [docs/API.md](docs/API.md).

## Results

We tested whether Polira helps a small model. Claude Haiku 5.5 built 24 one-page sites three ways: alone (A), alone with a second redesign pass (C), and redesigning with Polira's tools (B). Two judge models compared first-screen screenshots blind. Method: [benchmarks/ab/METHOD.md](benchmarks/ab/METHOD.md). Every round, including the one Polira lost: [docs/AB-RESULTS.md](docs/AB-RESULTS.md).

<!-- RESULTS:START -->
Round 5 (the version we ship), 24 pages, Claude Haiku 5.5:

| Measure | A: Haiku alone | C: second pass | B: with Polira |
|---|---|---|---|
| Impeccable findings per page, mean (lower is better) | 19.92 | 22.5 | 8.67 |
| Headline in a default font | 7 | 2 | 0 |
| Different headline fonts across the 24 pages | 13 | 11 | 23 |
| Pages with real photos | 0 | 0 | 13 |
| Pages that scroll sideways at 390 px | 0 | 2 | 0 |
| Blind wins, B vs A (Opus / Sonnet) | 8 / 11 | | 16 / 13 |
| Blind wins, B vs C (Opus / Sonnet) | | 8 / 10 | 16 / 14 |
| Cost per run, USD, mean | 0.0123 | 0.0187 | 0.1851 |
| Seconds per run, mean | 60.5 | 69.8 | 228.1 |

Polira won 29 of 48 blind comparisons against Haiku alone and 30 of 48 against the second pass: a real but modest edge. It wins most on photo-led pages for local businesses. It still loses most pages whose request names a strong retro or neon style. Every round, including the one Polira lost, is in [docs/AB-RESULTS.md](docs/AB-RESULTS.md).
<!-- RESULTS:END -->

## Honest limits

- **The judges are language models** (Claude Opus and Claude Sonnet), not people.
- **24 pages** is a small sample. A swing of 2 or 3 pages moves the result.
- **First screen only.** The judges saw the first screen at desktop size.
- **Cost and time.** A Polira run costs about 15 times as much as Haiku alone ($0.18 against $0.012 a page) and takes 3 to 4 times as long, because the model reads a brief and checks its work.
- **The check is static.** `check_site` reads HTML and CSS; it is not a browser. A clean result means the rules pass, not that the design is good. The stars are the only taste signal.
- **The canon is hand-written,** our reading of each style, not learned.
- **Shared, in-memory state.** The recent-genome history and rate limits live in process memory and reset on restart. Ratings are not authenticated; a per-IP rate limit is the only guard.

## Run it locally

Backend (Python 3.13, [uv](https://docs.astral.sh/uv/)):

```
cd backend
uv run --python 3.13 --no-project --with-requirements requirements.txt uvicorn app:app --port 8000
```

The MCP endpoint is then `http://localhost:8000/mcp`. Without `DATABASE_URL` or `SLOPGATE_TASTE_LEDGER_PATH` the taste ledger lives in memory. Environment variables: [docs/DEPLOY.md](docs/DEPLOY.md).

Website (Next.js):

```
cd web
npm install
NEXT_PUBLIC_POLIRA_API=http://localhost:8000 npm run dev
```

Tests (run from `backend/`):

```
uv run --python 3.13 --no-project --with-requirements requirements.txt --with pytest python -m pytest -q
```

## Credits

Libraries, design references and licences: [docs/CREDITS.md](docs/CREDITS.md). The motion rules follow Emil Kowalski's animation guidance (MIT). The outside detector in the benchmark is Impeccable (Apache-2.0). Photos come from Openverse and keep their CC0 or public-domain credit.

## License

MIT. See [LICENSE](LICENSE).
