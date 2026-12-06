# Credits

Everything Polira is built from, and everything it learned from.
Built by Vaibhav Lalwani with AI assistance (Claude Code wrote most of the code under his direction; see
"How this was built" in the README) for the Zyrelyx Global AI Hackathon, December 2026. The items below are the libraries, tools and rulebooks
that code stands on or learned from — none of them is Polira, and
Polira is not a fork of any of them.

## Runtime dependencies

### Broker (`backend/requirements.txt`, pinned)

| Package | Version | Used for | Licence |
|---|---|---|---|
| FastAPI | 0.115.6 | HTTP API (`backend/app.py`) | MIT |
| uvicorn | 0.34.0 | ASGI server | BSD-3 |
| httpx | 0.28.1 | Fetching URLs for diagnosis | BSD-3 |
| cryptography | 44.0.0 | Ed25519 receipt signing (`judge.py`) | Apache 2.0 / BSD |
| redis | 8.2.0 | Cache (`slopgate/cache.py`, redis-py; optional — in-memory fallback) | MIT |
| psycopg[binary] | 3.2.5 | Postgres / pgvector dedup (optional — TF-IDF fallback) | LGPL-3 |
| pytest | 8.3.4 | Test suite (dev) | MIT |

### MCP server (`mcp-server/requirements.txt`)

| Package | Version | Used for | Licence |
|---|---|---|---|
| mcp | ≥2.0 | Official MCP Python SDK (`modelcontextprotocol/python-sdk`); `server.py` uses the v2 API | MIT |
| pydantic | ≥2.0 | Tool parameter schemas | MIT |
| pytest | ≥8.0 | Fixer regression-test runs + `test_stdio.py` | MIT |

### Frontend (`web/package.json`)

| Package | Version | Used for | Licence |
|---|---|---|---|
| next | ^16.4.6 | App Router frontend | MIT |
| react / react-dom | ^19.3.1 | UI | MIT |
| framer-motion | ^14.14.0 | Verdict stamp spring, entrances | MIT |
| lenis | ^1.3.30 | Smooth scroll (disabled under `prefers-reduced-motion`) | MIT |
| @phosphor-icons/react | ^2.1.10 | Icons (phosphoricons.com) | MIT |
| tailwindcss / @tailwindcss/postcss | ^4.3.5 | Styling | MIT |
| typescript | ^5.9.3 | Types (dev) | Apache 2.0 |
| puppeteer-core | ^26.0.0 | Screenshots + demo-video frame capture (dev) | Apache 2.0 |
| eslint / eslint-config-next | ^9.39.5 / ^16.4.6 | Lint (dev) | MIT |

## Measurement tools (benchmarks only, not part of Polira)

| Tool | Used for |
|---|---|
| axe-core 4.14.1 (Deque, MPL-2.0) | Accessibility measurement of every benchmark page, and the checker in the round-7 axe-loop arm |
| pa11y 8 with HTML_CodeSniffer (Squiz, BSD-3) | Independent second engine in round 7 (`benchmarks/ab7/htmlcs_run.mjs`); not pinned in the repo, run with `npm i pa11y@8` |
| Playwright (Microsoft, Apache-2.0) | Page loading, screenshots and the keyboard check |
| Impeccable 4.13.2 (pbakaus/impeccable, Apache-2.0) | Outside design detector |

## Design inputs (not dependencies — nothing installed)

These shaped the landing page, dashboard and Slop Diagnosis
presentation. Full per-resource notes in `web/DESIGN-SYSTEM.md`.

- **Fonts — fontshare.com:** Clash Display (display), Satoshi (body),
  Switzer, JetBrains Mono (evidence/code). WOFF2 files in
  `web/public/fonts/`. Free licence (Fontshare).
- **Icons — phosphoricons.com:** Phosphor icons, one library only
  (see the package table above).
- **Colour method — realtimecolors.com:** the palette-checking method;
  the palette itself was chosen for the product, then verified (ratios
  recomputed 2 Dec 2026 — see `web/DESIGN-SYSTEM.md`).
- **Backgrounds/prompts — prettysites.io** (incl. `/backgrounds`),
  **horizonx.so, grainient.supply, uiarc.dev (Arc UI),
  uberdesigner.ai, bencho.dev:** design prompts, grain/gradient
  treatment, UI-pattern references.
- **Skills — Stageshow** (`benjitaylor/skills`, `stageshow/SKILL.md`,
  152 lines, fetched 2 Dec 2026), **Taste Skill**
  (`Leonxlnx/taste-skill`, `skills/taste-skill/SKILL.md`, 381 lines),
  **Emil Design Engineering** (`emilkowalski/skills`,
  `skills/emil-design-eng/SKILL.md`, 684 lines), **Vercel Web Design
  Guidelines** (`vercel-labs/agent-skills`,
  `skills/web-design-guidelines/SKILL.md`, 51 lines), **Anti UI Slop**
  (uizze.com, fetched 2 Dec 2026). Agent skills, not runtime code:
  consulted, not installed.
- **Inspiration (saved posts):** reactbits.dev, motionsites.ai,
  jiro.build, landdding.com, header.design, footer.design,
  cta.gallery, vanta.supply, godly.website, landing.love,
  tympanus.net/codrops, uicolors.app, svgrepo.com, heroicons.com,
  lucide.dev. See `docs/THREADS-INSTAGRAM-LIBRARIES.md` for the full
  109-entry source list.

## Anti-slop rulebooks (corroboration, not code)

These rule lists were fetched live on 2 Dec 2026 and mapped onto
Polira's 32 mined markers — 17 corroborated, 6 adjacent, 9 mined
only. They contributed no code and no patterns to the corpus (a
pattern enters only with K≥2 mined examples). Full mapping in
`docs/archive/SAVED-POSTS-INTEGRATION.md`.

- **antislop** (`miqdadbadjuber/anti-slop`) — 40 rules R-01–R-40,
  `skills/antislop/SKILL.md`.
- **Hallmark** (`Nutlope/hallmark`) — 88 gate rows (numbers 1–85),
  `skills/hallmark/references/gates.md`.
- **Impeccable** (`pbakaus/impeccable`) — 62 deterministic detector
  rules, README 2 Dec 2026.
- **Humanizer** (`blader/humanizer`) — 26 ranked copy patterns, from
  Wikipedia's "Signs of AI writing".
- **Limora Unslop Hero** (`Logiaweb/limora-unslop-hero`) — 10
  research-backed hero checks.
- **UI UX Pro Max** (`nextlevelbuilder/ui-ux-pro-max-skill`) —
  anti-pattern database, noted for v3.
- **Scrapling** (`D4Vinci/Scrapling`) — designated corpus-building
  tool for the next expansion (v3); not installed in this sprint.

## Infrastructure

- **PostgreSQL + pgvector** (`pgvector/pgvector:pg16` in
  `docker-compose.yml`) — optional dedup store.
- **Redis 7** (`redis:7-alpine`) — optional cache.
- **Kubernetes** — manifests in `k8s/`; no cluster is running them.
- **ffmpeg / flite / Chromium** — demo-video rendering (dev tooling in
  `video/`; not shipped).

## People

- **Vaibhav Lalwani** — author, all core code and prompts, corpus
  mining, design direction.
- **Simulated judge reviews** (written by the author as hostile-reviewer personas, not real
  judges) — the self-review that shaped the C1–C20 fixes; the criticism list is not in this repo.
- **Open-source contributors** whose merged PRs and public code the
  verifier was tested against — see the eval fixtures in
  `backend/tests/` (seeded demo repos are original code written for
  this sprint).

## What is NOT credited because it was not used

No LLM API, no model provider, no AI-detection vendor: the verifier
is deterministic and the judge LLM is explanation-only by design, so
there is no model bill and no vendor to credit. No stock photography,
no component library, no analytics.


## Combined rule modules (gate v2, added 3 Dec 2026)

`backend/data/rule-modules.json` and `backend/data/impeccable-rules.json` combine rules from
the libraries below. Rule text is paraphrased (8 MIT libraries) or taken from the public rule
registry with attribution (impeccable, Apache-2.0: ids, names, descriptions only; its Rust
detector code is not copied, the measurable rules are re-implemented from the descriptions).
`vercel-labs/agent-skills` has no LICENSE file, so nothing is copied from it; its guideline
names (alt text, labels, lang) are referenced only. Where two libraries disagree the rule
carries `conflicts_with`. Polira is not a fork of any of them.

| Source id | Repo | Licence | Commit read | Rules in Polira |
|---|---|---|---|---|
| taste-skill | https://github.com/Leonxlnx/taste-skill | MIT | `952435f63a` | 34 |
| uncodixfy | https://github.com/cyxzdev/Uncodixfy | MIT | `e0e028058b` | 17 |
| antislop | https://github.com/miqdadbadjuber/anti-slop | MIT | `6437589dbe` | 82 |
| no-slop-ui | https://github.com/LeoStehlik/no-slop-ui | MIT | `c5f80190f0` | 8 |
| anti-slop-frontend | https://github.com/vijay2411/Anti-Slop-FrontEnd | MIT | `b8e9f288cc` | 11 |
| emil-skills | https://github.com/emilkowalski/skills | MIT | `f2a50de0df` | 21 |
| ui-ux-pro-max | https://github.com/nextlevelbuilder/ui-ux-pro-max-skill | MIT | `eceaaca451` | 14 |
| awesome-design-md | https://github.com/VoltAgent/awesome-design-md | MIT | `dd50aa8008` | 4 |
| impeccable | https://github.com/pbakaus/impeccable | Apache-2.0 | `e94539ca3e` | 62 |
| web-design-guidelines | https://github.com/vercel-labs/agent-skills | none found | n/a | 0 (names only) |

Not used for rules (visual references only, credit stays): react-bits, shadcn/ui, magicui,
motion-primitives, paper-design/shaders, animate-ui, 21st.dev, and the pick-ui-library picks
(base-ui, cmdk, sonner, motion, NumberFlow, Liveline, recharts, dnd kit, shiki).

## Brand logos (web/public/logos)

Claude, Claude Code, OpenAI (used for ChatGPT) and Cursor marks come from the `@lobehub/icons-static-svg` package (MIT); the VS Code mark comes from `devicon` (MIT). The marks themselves are trademarks of their owners and are shown only to say the MCP link works with those tools. Compatibility was tested with the official MCP Python client and `curl`; the Claude and ChatGPT connector screens and the Cursor and VS Code one-click links were not tested in those apps.

Hermes Agent (Nous Research), OpenClaw and Antigravity marks in `web/public/logos/` also come from `@lobehub/icons-static-svg` (MIT); the Hermes mark is recoloured to the site's cream for contrast, the other two are unmodified. Setup steps come from each project's docs (hermes-agent.nousresearch.com/docs/user-guide/features/mcp, docs.openclaw.ai/tools/mcp, antigravity.google/docs/mcp) and, for Antigravity, from the schema bundled with the installed app. These three were not tested against the Polira endpoint.
