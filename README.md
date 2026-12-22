# Polira

**An accessibility and design harness for AI coding agents. The agent's model builds the page; Polira checks it against WCAG 2.2 AA, hands back exact fixes, lets you hear it the way a screen-reader user does, and gives it a real design direction, over MCP.**

## The problem

Small coding models build pages that people with disabilities cannot use. Claude Haiku alone built 24 pages: 20 had serious or critical WCAG failures (axe-core). Asked to meet WCAG AA, 8 still did. With Polira, 1 did.

That was on the requests Polira was tuned on. On 24 new requests, asking left 9 of 24 pages failing, and a plain axe-core loop and Polira each got to 0 to 2. **The axe-core loop did as well or slightly better on accessibility, at about half the cost** ([docs/AB-RESULTS.md](docs/AB-RESULTS.md)). Polira adds one hosted MCP URL, a screen-reader readout and a design direction whose benefit we have not shown in blind judging.

Polira was formerly SlopGate. The repo, package, URLs and env vars keep the old name (`vaibhav4046/slopgate`, `slopgate-ten.vercel.app`, `slopgate-api.vercel.app`, the Python package `slopgate`, `SLOPGATE_*`). Built for the Zyrelyx Global AI Hackathon, December 2026.

## 60-second demo

1. Open https://slopgate-ten.vercel.app and find **Hear your page**. "Haiku alone" shows a bike-shop page with 82 spoken lines and 1 issue.
2. Select **With Polira**. The same request now gives 85 spoken lines and 0 issues. The readout is an approximation from static HTML, not a real screen reader.
3. Go to **Try a brief**, type `A sourdough bakery in Leeds` and press **Get a brief**. You get what an agent gets: a genome id, a palette with contrast checks and photo suggestions.
4. Add it to Claude Code with one line: `claude mcp add --transport http polira https://slopgate-api.vercel.app/mcp`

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
4. **Check loop.** `check_site` checks WCAG 2.2 AA (contrast with exact replacement colours, names, labels, label-in-name for voice control, keyboard-reachable scroll areas, prohibited ARIA) and design. With the `genome_id` it returns the pass number, the findings and a surgical delta: exact tags to replace, elements to delete, CSS to add. `hear_page` reads the page the way a screen reader would. The agent applies the fixes and checks again, at most 3 times.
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

We tested whether Polira helps a small model. Claude Haiku 5.5 built 24 one-page sites, then redesigned each one: alone, alone but told to meet WCAG 2.2 AA, and with Polira's tools under the same instruction. Two judge models compared first-screen screenshots blind. Method: [benchmarks/ab/METHOD.md](benchmarks/ab/METHOD.md). Every round, including the one Polira lost: [docs/AB-RESULTS.md](docs/AB-RESULTS.md).

<!-- RESULTS:START -->
Round 6 (the version we ship), 24 requests, Claude Haiku 5.5. Accessibility measured with axe-core 4.14.1 (Deque), WCAG 2.0/2.1/2.2 A and AA rules, at 1440x900 and 390x844.

| Measure | Haiku alone | Haiku, asked for WCAG AA | Haiku with Polira, same ask |
|---|---|---|---|
| Pages with no serious or critical axe violation | 4 of 24 | 16 of 24 | 23 of 24 |
| Failing elements per page, mean | 5.25 | 0.33 | 0.04 |
| Impeccable design findings per page, mean (lower is better) | 19.92 | 16.91 | 8 |
| Headline in a default font | 7 | 2 | 0 |
| Pages with real photos | 0 | 0 | 12 |
| Blind design wins, Polira page vs WCAG-asked page (Opus / Sonnet) | | 10 / 12 | 14 / 12 |
| Cost per page, USD, mean | 0.0123 | 0.0326 | 0.2415 |
| Seconds per page, mean | 60.5 | 119.1 | 278.7 |

Asking Haiku for accessibility fixes most of it; Polira's checks close the rest (mostly colour contrast, and buttons whose spoken name does not match their visible text, which breaks voice control), and blind judges rate the pages about the same or slightly better. It costs about 7 times as much as asking. A clean axe run is not full WCAG conformance. Every round, including the one Polira lost: [docs/AB-RESULTS.md](docs/AB-RESULTS.md).
<!-- RESULTS:END -->

### Taste model (the ML part)

A logistic regression over 60 numbers from static HTML. It scores how much a page resembles publicly roasted AI landing pages (slop) rather than pages of well-known product companies (crafted). `fix_site` uses version 1. Version 2 is trained and measured, but is not the runtime model.

Locked test set: 207 pages (18 slop, 189 crafted) that neither version trained on. Command: `python scripts/taste_eval.py`.

The set is not fully fresh. Its 18 slop pages and 29 of its crafted pages are the old held-out pages, which were scored four times before. On those 47 pages, the AUC gain of v2 over v1 is +0.059 (95% CI −0.010 to 0.146). That interval includes zero.

| | ROC-AUC (95% CI) | Accuracy (95% CI) | Slop caught | Crafted called slop |
|---|---|---|---|---|
| Model v1 (149 training pages) | 0.800 (0.671 to 0.909) | 0.744 (0.681 to 0.802) | 12 of 18 | 47 of 189 |
| Model v2 (541 training pages) | 0.875 (0.764 to 0.955) | 0.826 (0.768 to 0.874) | 13 of 18 | 31 of 189 |
| Rule baseline (band rule) | 0.657 (0.540 to 0.762) | 0.884 (0.855 to 0.908) | 1 of 18 | 7 of 189 |

"Always answer crafted" scores 0.913 accuracy on this set, so read AUC and the two counts, not accuracy. Method, failure cases and limits: [docs/TASTE-MODEL.md](docs/TASTE-MODEL.md).

## Honest limits

- **The judges are language models** (Claude Opus and Claude Sonnet), not people.
- **24 pages** is a small sample. A swing of 2 or 3 pages moves the result.
- **First screen only.** The judges saw the first screen at desktop size.
- **A pre-registered round 8.** On 24 fresh requests, an axe-core loop and Polira both got 24 of 24 pages with no serious violation. Polira's pages left less contrast that axe-core could not verify than a plain loop's (7 of 24 pages with some, against 15; p = 0.077, short of the p < 0.05 bar fixed before the run), but an axe loop that was shown those items did better still (2 of 24) at about a third of Polira's cost, so we claim no accuracy edge. `docs/AB-RESULTS.md`, round 8.
- **Cost and time.** In round 6 a Polira run costs about 7 times as much as asking Haiku for WCAG AA ($0.24 against $0.033 a page) and takes about 2.3 times as long, because the model reads a brief and checks its work. Against Haiku with no accessibility ask it is about 20 times ($0.012 a page). In round 7 (new requests, built from scratch) it was 2.8 times asking and 2.2 times an axe-core loop; the dollar figures are not comparable across rounds, only the ratios within one.
- **The check is static.** `check_site` reads HTML and CSS; it is not a browser. A clean result means the rules pass, not that the design is good. The stars are the only taste signal.
- **The canon is hand-written,** our reading of each style, not learned.
- **Shared, in-memory state.** The recent-genome history and rate limits live in process memory and reset on restart. Ratings are not authenticated; a per-IP rate limit is the only guard.
- **The taste model sees only static HTML,** and its labels are proxies: a public roast list against a hand-picked list of well-known companies.
- **Only 77 labelled slop pages exist under the labelling rule.** The roast list has 87 entries, so the set cannot reach 1,000 balanced pages.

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

Tests (run from `backend/`; browser tests skip unless Playwright and Chromium are installed):

```
uv run --python 3.13 --no-project --with-requirements requirements.txt --with pytest python -m pytest -q
```

## How this was built

Solo, with AI assistance: Claude Code wrote most of the code under the author's direction, and the benchmark pages are written by Claude Haiku 5.5. The git history in this repository starts on 3 Dec 2026, when it was squashed to one starting commit, so it does not show earlier work. Libraries, rulebooks and the colour and font data Polira stands on are listed in [docs/CREDITS.md](docs/CREDITS.md).

## Credits

Libraries, design references and licences: [docs/CREDITS.md](docs/CREDITS.md). The motion rules follow Emil Kowalski's animation guidance (MIT). The outside detector in the benchmark is Impeccable (Apache-2.0). Photos come from Openverse and keep their CC0 or public-domain credit.

## License

MIT. See [LICENSE](LICENSE).
