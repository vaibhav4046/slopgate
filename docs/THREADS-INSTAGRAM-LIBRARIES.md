# GitHub plugins, skills & libraries from Vaibhav's Threads + Instagram saved posts

**For:** SlopGate build (verifier + Slop Diagnosis). Collected 2 Dec 2026.
**Sources:** Instagram saved posts (the author's account — 1,652 fetched of 1,968 saved; see
`workspace/instagram-organise/SUMMARY.md`) and Threads saved posts (44 fetched, all of them).
Every entry below was actually found in one of his saved posts — nothing was invented.
Each entry names the source post so the SlopGate builder can check it.

**Verification key**
- ✅ — URL confirmed live in this pass (GitHub API, a search result showing the repo page,
  or a literal URL printed in the saved post itself).
- ⚠️ — named in the saved post; the repo path shown is the project's canonical home as
  widely published, but it was **not** re-verified live here (unauthenticated GitHub API
  rate-limited after a few checks). Confirm the path before installing.
- 🔒 — named in the saved post, but the creator gates the link behind a comment/DM, so no
  URL is available from the post. The name is real; the link is not.
- 🌐 — a website/tool named in the post (URL as given in the post), not a GitHub repo.

**Priority for SlopGate:** Section 1 first — those are the anti-slop skills and rulebooks
that map directly onto the verifier's marker library, the Slop Diagnosis copy/design
checks, and the audit/pass-fail report. Section 2 is the harness/eval layer. Sections 3–4
are supporting libraries and design references.

---

## 1. Anti-slop core — highest priority for SlopGate

These are the reason this list exists: skills and rulebooks whose entire job is detecting
and removing AI slop. Load these first; mine their rule lists for SlopGate's marker library.

| # | Item | Link | What it is | Use in SlopGate | Source saved post |
|---|------|------|------------|-----------------|-------------------|
| 1 | **Hallmark** | ✅ github.com/Nutlope/hallmark | Claude Code / Codex / Cursor / OpenCode design skill by Together AI (Nutlope). Picks 1 of 50 design themes, builds the page, then runs **sloplint** — a linter that checks the result in a real browser against the tells that read as machine-made — plus 69 slop-test gates and a fresh-context reviewer. `/hallmark audit` reports only; `/hallmark redesign` rebuilds keeping content/wiring. | **Top priority.** Its sloplint gate list and 69 slop-test gates are the closest existing thing to SlopGate's verifier — port/adapt its checks (eyebrow above every heading, tracked-capital labels, one coloured word in a headline, hero that misses its screen, empty frames, fake form thanks, etc.) into SlopGate's marker library. Its 50-theme catalogue is a ready-made "what good looks like" reference set. | Instagram @neurobyte96 — "10 free GitHub repos that make Claude 10x powerful" (reel, 3 Nov 2026): "Hallmark (46.2K stars) — converts boring AI-slop design into human-like design". instagram.com/reel/DfRselJojCB/ |
| 2 | **anti-slop rulebook (antislop)** | ✅ osp.fyi/anti-slop → github.com/miqdadbadjuber/anti-slop | Rulebook an AI coding agent reads every session: **40 rules (R-01–R-40) in three tiers** (Hard Gate / Purpose-Gate / Quality Locks), a Liveliness Toolkit, and a mandatory PASS/FAIL **Delivery Gate** report. Six skills: core, UI, copywriting, accessibility, mobile layout, code comments. A filter, not a style guide — no colours/fonts/layouts prescribed. Install: `npx antislop-ai` or `npx skills add miqdadbadjuber/anti-slop`. | **Top priority.** Its 40 numbered rules (e.g. R-17 no statistic without a real source, R-25 WCAG AA contrast, R-26 no control that does nothing, R-02 no em dash in agent-written text, R-24 no dead nav links, R-31 one-line reason per major decision) map almost 1:1 onto SlopGate's verifier checks and the Diagnosis report format. The Delivery Gate is the model for SlopGate's pass/fail output. | Threads @githubprojects — "A rulebook that stops AI coding agents shipping generic UI and filler copy. Filters out fake numbers and hype. Works alongside your design direction. Covers UI, copy, and code." threads.com/@githubprojects/post/DeMCmMoG-H1 |
| 3 | **Impeccable** | ✅ github.com/pbakaus/impeccable — docs: impeccable.style | Design guidance for AI coding agents: 1 skill, 23 commands (`init`, `audit`, `critique`, `polish`, `layout`, `distill`, `animate`, `bolder`, `quieter`…), live browser iteration, and **44–61 deterministic detector rules** for AI-generated frontend design that run with no LLM and no API key. Install: `npx impeccable install`. | **Top priority.** Its deterministic detector rules are directly reusable as verifier checks, and its `audit` / `critique` / `polish` command structure is a template for SlopGate's own CLI verbs. | Instagram @petergriffin.ai — "3 Claude Skills That Make Your Websites Look Like a Pro Designed Them: Impeccable for better layouts, typography, colors, and visual polish." instagram.com/reel/DerxrOmTkCt/ · Also Instagram @neurobyte96 ("Impeccable, 101K stars — one-command UI polish and audit") and Instagram @aiwithsanskar ("install three specific skills — Leon's Taste Skill, Impeccable, and Kowalski's Animation Skills"). instagram.com/reel/DfOxFErRq1I/ · Also named in a reply thread on Threads @noahelhadedy's "8 design skills" post (see §5 note). |
| 4 | **Taste Skill** | ✅ github.com/Leonxlnx/taste-skill — site: tasteskill.dev | Agent skill that gives coding agents taste: art direction, real photographs (open archives, credited), and a **real-browser check** before handover. Built from a study of 247 curated sites. Install: `npx skills add Leonxlnx/taste-skill` or `/plugin marketplace add Leonxlnx/taste-skill`. MIT. | Core design-taste reference for the verifier: its house rules (plain copy, one design system, one section per screen, real photos, real brand icons, browser verification with a checker + finish gate) are checkable acceptance criteria SlopGate can encode. | Instagram @petergriffin.ai ("Taste for unique designs, real photos, and browser testing") · Instagram @codvyn ("threeui.com, tasteskill.dev, gsap.com, 21st.dev") instagram.com/reel/Dd35bp-q_Cv/ · Instagram @aiwithsanskar ("Leon's Taste Skill…") · Threads @noahelhadedy reply thread (see §5). |
| 5 | **Limora Unslop Hero** | ✅ github.com/Logiaweb/limora-unslop-hero — demo: adrien-ninet.com/hero-unslop | Free Claude skill that rebuilds a landing-page hero so it converts: 5-second test on desktop + phone, **scores the hero on 10 research-backed checks**, writes 3 headlines, creates on-brand hero images, rebuilds responsive. | Directly relevant to SlopGate's hero/landing-page diagnosis: its 10 research-backed hero checks are a ready-made scoring rubric for the hero section. | Threads @adrien.ninet — "f*ck SLOP landing heros — this free claude skill rebuilds it so it actually converts… skill below:". Repo link is in the author's own reply to the post. threads.com/@adrien.ninet/post/Dgch8CbtqAX |
| 6 | **Humanizer** | ✅ github.com/blader/humanizer | Portable agent skill that removes signs of AI-generated writing: 26 ranked patterns based on Wikipedia's "Signs of AI writing" (stock AI vocabulary, sentence-structure tells, em-dash overuse, promotional filler…), with a no-fabrication rule. Install: `npx skills add blader/humanizer`. ~74k stars. | **Copy-diagnosis core.** Its 26-pattern catalogue is the text-side equivalent of Hallmark's visual gates — port it into SlopGate's copy/text slop markers (the "why this reads as AI slop, marker by marker" feature). | Instagram @neurobyte96 ("Humanizer, 64.1K stars — removes AI writing traces to make text sound human") · Threads @chiefaii ("humanizer · 75k ★ · Makes AI written text sound more natural"). threads.com/@chiefaii/post/DgVzMD2CbUH · Also Instagram @david_knowsai — Claude workflow to rewrite text so it scores 0% on AI detectors, built as a reusable "humanizer" skill (link gated, comment "Human"). instagram.com/reel/De2eDNFtpfm/ |
| 7 | **UI UX Pro Max** | ✅ github.com/nextlevelbuilder/ui-ux-pro-max-skill | Design-intelligence skill + CLI: searchable local database of 80 UI styles, 192 colour palettes, 74 font pairings, 120 UX guidelines, 161 industry reasoning rules, **anti-pattern detection** (e.g. "AI purple and pink gradients"), accessibility checklists, across 22 stacks (React, Next.js, Tailwind, shadcn…). Install: `/plugin marketplace add nextlevelbuilder/ui-ux-pro-max-skill`. ~157k stars. | Its anti-pattern database and industry-rule engine are a second source of checkable design markers; its searchable style/palette/font data can seed SlopGate's "what to do instead" suggestions. | Instagram @neurobyte96 ("UI UX Pro Max, 144K stars — get professional UI/UX every time") · Instagram @decodingai.vs — "Four free tools… the whole stack for building websites that don't look AI-generated: Claude Code, Framer Motion, UI UX Max Pro skill, Motion.sites.ai". instagram.com/reel/DcDAGnKzK3o/ |
| 8 | **Emil Kowalski — Design Engineering skills** | ✅ github.com/emilkowalski (skills live in this org's repos; see the skill index on the profile) | Design-engineering skill collection by Emil Kowalski: polished animations and interactions, motion design for AI-built sites. MIT. | Motion/interaction quality checks for the verifier's animation section; the standard reference for "does this motion feel designed or default". | Instagram @petergriffin.ai ("Emil Kowalski's Design Skills for polished animations and interactions") · Instagram @aiwithsanskar ("Kowalski's Animation Skills") · Threads @noahelhadedy reply thread. Also on Vaibhav's own anti-slop resource list (voice call, 2 Dec 2026). |
| 9 | **Stageshow** | ✅ github.com/benjitaylor/skills | Agent skill collection by Ben Taylor (Stageshow — presentation/design skill for Claude Code). | Presentation/landing-page design skill; useful reference for SlopGate's own demo/landing output. | Threads @noahelhadedy reply thread ("Stageshow — benjitaylor/skills"). Also on Vaibhav's own anti-slop resource list (2 Dec 2026). |
| 10 | **Dimensional Drawing** | ⚠️ github.com/enesozturk/dimensional-drawing | Design skill (dimensional / spatial drawing guidance for agents). Named in the reply thread on the "8 design skills" post. | Secondary design-skill reference. | Threads @noahelhadedy reply thread — listed by a commenter (@meta.ai reply), not by the post author. Verify before installing. threads.com/@noahelhadedy/post/DgZvgDODFdO |
| 11 | **Oil UI** | ⚠️ github.com/oil-oil/oil-ui | UI skill/library. Named in the same reply thread. | Secondary design reference. | Threads @noahelhadedy reply thread (commenter-listed, not author-listed). Verify before installing. |
| 12 | **design.how** | 🌐 design.how | Design-skills site. Named in the same reply thread. | Design reference. | Threads @noahelhadedy reply thread (commenter-listed). |
| 13 | **Awwwards MCP** | 🌐 Awwwards MCP server (MCP, not a skill) | MCP server exposing Awwwards-winning site references to the agent. Named in the same reply thread. | Gives the agent real award-winning references instead of generic patterns — same idea as SlopGate's "reference, don't average" approach. | Threads @noahelhadedy reply thread (commenter-listed). |
| 14 | **Apple Look / Apple Motion** | 🔒 no public link found | Two Claude skills from @imaginetechz: **Apple Look** — better layouts, typography, spacing, controls & accessibility; **Apple Motion** — smoother animations, responsive gestures & natural interactions. Pitch: "Your Claude apps work… but why do they still look like AI slop?" | Apple-inspired design direction for the verifier's taste baseline. Link is gated behind commenting "DESIGN" on the reel — not retrievable from the post. | Instagram @imaginetechz. instagram.com/reel/DfGYyqWpn9R/ |
| 15 | **"30 vibe-code clichés" anti-slop prompt** | 🔒 prompt gated (comment "x") | @abhijayarora_'s reel lists **30 common design clichés** that make vibe-coded sites look identical — stored text names three: harsh gradients, Lucide icons, bento grids. The full list + the exact prompt are gated behind a comment. | The 30-cliché list is a slop-marker list in itself — worth recovering (comment "x" from Vaibhav's account) and folding into the marker library. | Instagram @abhijayarora_. instagram.com/reel/Ddhl5TzynaO/ |
| 16 | **ASD-STE100 prompting trick** | 🔒 technique, no repo | Prompting method borrowed from aerospace manuals (Simplified Technical English) for making AI output read human. The STE80 humanizer skill builds on the same Karpathy-shared method. | Copy-side technique reference for the text-diagnosis rules. | Instagram @thevarunmayya — "There's a weird prompting trick called ASD-STE100 that's borrowed from aerospace manuals…". instagram.com/reel/DeCczhMTU9A/ |
| 17 | **10 reference websites to study** | 🌐 apple.com, duolingo.com, linear.app, pentagram.com, muji.com, airbnb.com, aesop.com, notion.com, stripe.com, framer.com | @yatesvids: "Stop asking Claude to make your website look 'modern and professional.' Give it actual websites to reference instead. Here are 10 websites worth studying for everything from animations and typography to onboarding and UI design." | A concrete reference set for SlopGate's taste corpus — real sites to diff against instead of generic patterns. | Instagram @yatesvids. instagram.com/reel/Dfgr7GGPmel/ |

---

## 2. Claude Code workflow, harness & eval skills

Skills and tools for the agent harness around SlopGate — how the verifier is driven, checked,
and run, plus research and video-demo tooling.

| # | Item | Link | What it is | Use in SlopGate | Source saved post |
|---|------|------|------------|-----------------|-------------------|
| 18 | **REA — Reverse Engineer Anything** | ✅ github.com/morluto/rea | MCP server + skill (207 tools) that lets an agent inspect a shipped app/binary/website and explain how a feature works, with evidence, then rebuild it. Install: `npx rea-agents setup`. ~480k stars. **Warning: copycat repos exist** (e.g. `ox1111/rea`); install only from `morluto/rea` or the `rea-agents` npm package. | Competitive-analysis method: point SlopGate's research at rival review/audit tools and reverse-engineer their checks with evidence instead of guessing. | Instagram @neurobyte96 ("REA, 424K stars — reverse engineer any app with agents") · Threads @chiefaii ("rea · 483k ★ · Uses AI agents to figure out how software [works]"). |
| 19 | **Orca** | ✅ github.com/stablyai/orca (homepage: onorca.dev) | Free, MIT, open-source desktop app (Stably AI) that runs coding agents (Claude Code, Codex, Grok…) in parallel, each in its own git worktree, on your own subscriptions. ~98k+ stars. | Run SlopGate's parallel eval/judge runs in isolated worktrees instead of serially. | Threads @chiefaii ("orca · 145k ★ · Runs many AI coding bots on your subscriptions"). |
| 20 | **HyperFrames** | ✅ github.com/heygen-com/hyperframes | HeyGen's open-source HTML-to-MP4 framework, built for agents: write HTML + GSAP, render a deterministic MP4 (Puppeteer + FFmpeg). 20 agent skills, MCP server. Install: `npx skills add heygen-com/hyperframes`. | **Demo-video pipeline.** SlopGate needs a full demo video — HyperFrames renders it from code deterministically instead of screen-recording. | Threads @chiefaii ("hyperframes · 93k ★ · Turns a web page you write into video"). |
| 21 | **claude-code-best-practice** | ✅ github.com/shanraisshan/claude-code-best-practice | Single-repo encyclopedia for Claude Code: guides + runnable examples for skills, subagents, commands, hooks, MCP, memory, settings; 80+ field-tested tips; Command → Agent → Skill orchestration pattern. MIT, ~69k stars. | Harness patterns for SlopGate's MCP server + verifier orchestration (hooks that enforce checks, Stop hooks that must pass). | Threads @chiefaii ("claude-code-best-practice · 70k ★ · Guides you toward more reliable AI coding"). |
| 22 | **Ponytail** | ✅ github.com/DietrichGebert/ponytail | Skill that makes the agent think like "the laziest senior dev in the room": reuse what's there, stdlib/native first, shortest diff that works; never cuts validation, security or a11y. Benchmarked: ~54% less code, ~20% cheaper/faster. Install: `/plugin marketplace add DietrichGebert/ponytail`. MIT, ~150k+ stars. | Keeps SlopGate's own codebase tight — the verifier should flag over-built code, and Ponytail is the reference discipline for that check. | Instagram @neurobyte96 ("Ponytail, 183K stars — teaches AI agents to think like a lazy senior developer for less code, more work"). |
| 23 | **Headroom** | ✅ github.com/headroomlabs-ai/headroom (formerly `chopratejas/headroom`, which redirects) | Context-compression layer by Tejas Chopra (ex-Netflix): sits between the coding agent and the LLM, compresses files/logs/tool output/RAG chunks before they reach the model (vendor claim 60–95% on JSON data, 15–20% for coding agents), reversibly, with MCP server + `headroom wrap claude`. Apache 2.0. | SlopGate's verifier reads whole repos — Headroom cuts the token cost of feeding large codebases to the review model. Relevant to the Redis/KV-cache + cost story. | Instagram @scalebysarthak — "Headroom is a free, open-source tool that sits between your coding agent and Claude. It compresses the files, logs and tool output your agent reads before they reach the model, so you stop paying for [tokens]". instagram.com/reel/DgCE_s_N4gj/ |
| 24 | **last30days** | ✅ github.com/mvanhorn/last30days-skill | Agent skill that researches any topic across Reddit, X, YouTube, HN, TikTok, Polymarket, GitHub and the web from the last 30 days, ranks by real engagement, writes one cited brief. MIT, ~69–76k stars. Install: `/plugin marketplace add mvanhorn/last30days-skill`. | Research leg for SlopGate: what are people actually saying about a tool/site right now (fresh slop-pattern evidence, competitor checks). | Instagram @neurobyte96 ("Last 30 Days, 66.4K stars — summarize Reddit, X, and YouTube trends"). |
| 25 | **Claude Code Power Stack (Charlie Hills harness)** | 🌐 charliehills.ai/guides/claude-code-power-stack | "The 18 parts of my Claude Code harness" — everything bolted around the model so it runs jobs unattended. Part 1: Hooks → 100+ checks it can't skip. (Full list is on the guide page.) | Harness design reference: 100+ hook checks is the model for SlopGate's own enforced gates. | Threads @charliehills. threads.com/@charliehills/post/DgZ_wEJlbNQ |
| 26 | **i-have-adhd · grokbot-webhook · brag · claude-watch** | 🔒 names only, no links in post | Four Claude Code skills from @thevarunmayya: **i-have-adhd** (stops verbose explanations, concise explainer), **grokbot-webhook** (X-research tool), **brag** (auto-video maker), **claude-watch** (video analyser). | `brag` (auto-video maker) is interesting for SlopGate's demo-video workflow; `i-have-adhd` is a conciseness discipline for verifier output. Links not in the post — search by name. | Instagram @thevarunmayya — "These 4 Claude skills turn Claude Code into a completely different tool…". instagram.com/reel/DgSsuGIxJxD/ |
| 27 | **Claude skills for designers (6)** | 🔒 names only, no links in post | @creative_vaani's carousel: **front-end design, Figma-to-code, theme factory, brand guidelines, canvas design, skill creator**. "front-end design" matches Anthropic's official `frontend-design` skill in `anthropics/skills` (⚠️ that match is by name only, not confirmed from the post). | Designer-skill set for the SlopGate dashboard/landing build. | Instagram @creative_vaani. instagram.com/p/DWeMHJIAeRa/ |
| 28 | **AIPRM (ChatGPT prompt plugin)** | 🌐 aiprm.com (site as named in post; Chrome extension) | Chrome extension for ChatGPT claiming 3,000 free prompts. Not a GitHub repo. | Prompt-library pattern for SlopGate's own prompt/diagnosis templates. | Instagram @sanidhya.ai — "Follow @sanidhya.ai for an awesome plugin that gives you 3000 prompts for FREE!" instagram.com/reel/CrlYF1eNG49/ |
| 29 | **Figma MCP + Playwright** | 🔒 named as tools, no links in post | @petergriffin.ai: "Connect Figma MCP to turn designs into code, then use Playwright to test your website in a real browser." | Browser-testing leg of the verifier: render in a real browser and check (the same loop Hallmark/Taste use). | Instagram @petergriffin.ai. instagram.com/reel/DerxrOmTkCt/ |
| 30 | **Skill directories (find skills at scale)** | 🌐 claudskills.com · skillsmp.com (SkillsMP) · claudate.com · agensi.dev (Agensi) · claudemarketplaces.com | Skill indexes named in the reply thread: ClaudSkills.com (219k+ skills crawled from GitHub, with security grades), SkillsMP (3.8M+ SKILL.md files), Claudate (150k+), Agensi (35k+), Claude Marketplaces (18k+). | Where to search for further verifier/design skills beyond this list. | Threads @noahelhadedy reply thread (commenter-listed). threads.com/@noahelhadedy/post/DgZvgDODFdO |

---

## 3. Dev tools, agents & libraries

General-purpose repos from the saved posts. Most are supporting infrastructure rather than
slop-specific, but several matter to SlopGate's stack (local models, MCP servers, scraping
for the corpus, self-hosted tooling).

| 31 | **OpenHands** | ✅ github.com/OpenHands/OpenHands (formerly `All-Hands-AI/OpenHands`, which redirects) | Open platform for AI software developers as generalist agents: autonomous coding agent with Docker-sandboxed execution, browser, evals (SWE-bench). MIT, ~81k stars. | Reference architecture for SlopGate's agent + sandbox + eval loop. | Instagram @get2ai — "10 GitHub repos with 1.8M+ combined stars that replace tools costing $40,000+/year" (carousel, 6 Nov 2026): OpenHands, Langflow, Ollama, Free-for-dev, Scraping, Awesome, Awesome LLM Apps, Open Design, Awesome MCP Servers, Public APIs. instagram.com/p/DfZzqG2jfEb/ |

| 32 | **Langflow** | ✅ github.com/langflow-ai/langflow | Visual tool for building and deploying AI-powered agents and workflows. ~157k stars. | Agent-workflow builder; reference for SlopGate's eval/agent orchestration UI. | Instagram @get2ai (same carousel as #31). |

| 33 | **Ollama** | ✅ `ollama/ollama` on GitHub | Run LLMs locally (Llama, Qwen, Gemma, DeepSeek…). ~189k stars. | Local-model leg: run review/eval models on-device for SlopGate's offline story. | Instagram @get2ai (same carousel) · Instagram @priyal.py — Qwen3/DeepSeek-R1 model rundown + "OpenAI Compatible LLM API Server — serve Qwen 3, Llama 3, Gemma, or Mistral using vLLM/Ollama; Inference Engine Benchmark Suite; Multi-Model Router" (posts DfB4C4ujfjU and DZ7PgLStpu0). |

| 34 | **Awesome MCP Servers** | ✅ github.com/punkpeye/awesome-mcp-servers | Curated collection of MCP servers. ~99k stars. | Catalogue to find MCP servers SlopGate should speak to / be listed in. | Instagram @get2ai (same carousel). |

| 35 | **Scrapling** (listed as "Scraping" in the posts) | ✅ github.com/D4Vinci/Scrapling | Adaptive Python web-scraping framework: fast HTTP, stealth browsers, JS rendering, spiders, proxy rotation, CLI + **MCP server** + agent skill; outputs clean Markdown. BSD-3. ~69k stars. | **Corpus building.** SlopGate's slop-pattern corpus is built by scraping real sites — Scrapling (with its MCP server) is the tool for that, and its adaptive selectors survive site redesigns. | Instagram @get2ai ("Scraping") · Instagram @neurobyte96 ("Scraping, 93.3K stars — scrape data from any website"). |
| 36 | **Free-for-dev** | ⚠️ github.com/ripienaar/free-for-dev | Curated list of free tiers for developer tools (SaaS, PaaS, IaaS…). | Free-tier sourcing for SlopGate's infra (hosting, DB, CI). | Instagram @get2ai (same carousel). |
| 37 | **Awesome** | ⚠️ github.com/sindresorhus/awesome | The original curated awesome-list of awesome lists. | Discovery starting point. | Instagram @get2ai (same carousel). |
| 38 | **Awesome LLM Apps** | ⚠️ github.com/Shubhamsaboo/awesome-llm-apps | Curated list of LLM apps (RAG, agents, chatbots…) with code. | Reference implementations for SlopGate's agent/RAG pieces. | Instagram @get2ai (same carousel). |
| 39 | **Public APIs** | ⚠️ github.com/public-apis/public-apis | Collective list of free public APIs. | API sourcing for SlopGate data features / demo integrations. | Instagram @get2ai (same carousel). |
| 40 | **Open Design** | 🔒 name only, no owner in post | Open-source design resources collection, named in the @get2ai carousel. | Design assets. | Instagram @get2ai (same carousel). |
| 41 | **ComfyUI** | ⚠️ github.com/comfyanonymous/ComfyUI | Node-based AI image-generation workflows (visual blocks). ~149k stars. | Image-workflow reference; SlopGate's demo/landing visuals. | Threads @chiefaii — "The best AI Image & Design repos people are starring now: 1. ComfyUI · 149k ★…". threads.com/@chiefaii/post/DgXdnFcDag_ |
| 42 | **ultralytics** | ⚠️ github.com/ultralytics/ultralytics | Object detection / labelling in photos and video (YOLO). ~64k stars. | Vision leg if SlopGate ever scores screenshots by object/layout detection. | Threads @chiefaii (same post as #41). |
| 43 | **Fooocus** | ⚠️ github.com/lllyasviel/Fooocus | Generates AI images from simple text descriptions. ~54k stars. | Demo/landing visuals. | Threads @chiefaii (same post). |
| 44 | **Open-Generative-AI** | 🔒 name only, no owner in post | Creates AI images and videos with many models. ~37k stars per the post. | Demo visuals. | Threads @chiefaii (same post). |
| 45 | **img2threejs** | 🔒 name only, no owner in post | Turns one object photo into a 3D model. ~22k stars per the post. | 3D demo assets. | Threads @chiefaii (same post). |
| 46 | **Excalidraw** | ⚠️ github.com/excalidraw/excalidraw | Sketch, hand-drawn-style diagrams (whiteboard). ~137k stars. | Architecture diagrams for SlopGate docs/pitch. | Threads @chiefaii — "The expensive tools all have free versions: 1. excalidraw · 137k ★…". threads.com/@chiefaii/post/DgcnNHAjZrN |

| 47 | **AFFiNE** | ⚠️ github.com/toeverything/AFFiNE | Plan, write and brainstorm in one private workspace (Notion-like, local-first). ~82k stars. | Docs/planning workspace for the build. | Threads @chiefaii (same post as #46). |
| 48 | **vaultwarden** | ⚠️ github.com/dani-garcia/vaultwarden | Self-hosted password-manager server (Bitwarden-compatible). ~72k stars. | Self-hosted infra hygiene. | Threads @chiefaii (same post). |
| 49 | **coolify** | ⚠️ github.com/coollabsio/coolify | Self-host your apps on your own server (open-source PaaS). ~67k stars. | Self-hosting option for SlopGate's backend/demo. | Threads @chiefaii (same post). |
| 50 | **nocodb** | ⚠️ github.com/nocodb/nocodb | Turn any database into a spreadsheet (Airtable alternative). ~66k stars. | Quick data UI over SlopGate's corpus/eval tables. | Threads @chiefaii (same post). |
| 51 | **Unsloth** | ⚠️ github.com/unslothai/unsloth | Fast fine-tuning for LLMs (2–5x faster, less VRAM). | If SlopGate ever fine-tunes a small classifier on the slop corpus. | Instagram @build.with.faiz — "Connect these websites to Claude… React Bits, MotionSites.ai, and the Unsloth GitHub repo". instagram.com/reel/DfkZgfGykps/ |
| 52 | **React Bits** | ⚠️ github.com/DavidHDev/react-bits — site: reactbits.dev | 165+ free animated text effects and backgrounds (React components). | Animated components for the SlopGate dashboard/landing — hand-picked effects instead of generic ones. | Instagram @build.with.faiz (same reel) · Threads @dannystuart ("reactbits.dev — 165+ free animated text effects and backgrounds"). threads.com/@dannystuart/post/DgaLncoDLJn |
| 53 | **nanochat** | ✅ github.com/karpathy/nanochat | Andrej Karpathy's "best ChatGPT that $100 can buy": train a GPT-2-level LLM for ~$48 of rented GPUs. ~61k stars. | Training-side reference: how a small model is trained/evaluated end-to-end — relevant if SlopGate trains a slop classifier. | Instagram @anas.helloworld — "Sources: karpathy/nanochat and rasbt/LLMs-from-scratch on GitHub." instagram.com/reel/Dem_YvkTR9m/ |
| 54 | **LLMs-from-scratch** | ⚠️ github.com/rasbt/LLMs-from-scratch | Sebastian Raschka's book repo: build an LLM from scratch in PyTorch. | LLM internals reference for the team. | Instagram @anas.helloworld (same reel as #53). |
| 55 | **project-based-learning** | ✅ github.com/practical-tutorials/project-based-learning | Curated list of project-based programming tutorials. (URL printed verbatim in the post.) | Learning resource, not a SlopGate dependency. | Threads @codesutra37 — "4 legendary repositories every student and dev needs to bookmark: 1. developer-roadmap 2. project-based-learning 3. free-programming-books 4. coding-interview-university" (all four URLs printed in the post). threads.com/@codesutra37/post/DgYzm1ECN4n |
| 56 | **free-programming-books** | ✅ github.com/ebookfoundation/free-programming-books | Freely available programming books. (URL printed verbatim in the post; ~403k stars.) | Learning resource. | Threads @codesutra37 (same post as #55). |
| 57 | **coding-interview-university** | ✅ github.com/jwasham/coding-interview-university | Complete CS study plan to become a software engineer. (URL printed verbatim in the post.) | Learning resource. | Threads @codesutra37 (same post). |
| 58 | **developer-roadmap** | ✅ URL as printed in the post: github.com/nilbuild/developer-roadmap (tab=readme-ov-file) | Developer roadmaps (frontend/backend/AI…). Note: the link as printed points at a fork under `nilbuild` — check it is the copy you want before using. | Learning resource. | Threads @codesutra37 (same post). |
| 59 | **Framer Motion** | 🔒 named, no link in post | Animation library for React ("no animation library to work with" is one of the gaps it fixes). | Motion library for the SlopGate dashboard/landing. | Instagram @decodingai.vs (same reel as #7). |
| 60 | **GSAP** | 🌐 gsap.com | GreenSock Animation Platform — professional JS animation library. | Animation engine for landing/demo (also the timing engine HyperFrames uses). | Instagram @codvyn ("threeui.com, tasteskill.dev, gsap.com, 21st.dev"). |
| 61 | **threeui / Three.js** | 🌐 threeui.com | 3D, interactive experiences with Three.js + ready-to-use UI components. | 3D/interactive layer for the SlopGate landing. | Instagram @codvyn (same reel as #60). |
| 62 | **21st.dev** | 🌐 21st.dev | Ready-to-use UI components/templates for modern web builds. | Component source for the dashboard/landing. | Instagram @codvyn (same reel). |
| 63 | **Diagram Design** | 🔒 name only, no owner found | "Generate technical diagrams in minutes" (64.5K stars per the reel). | Architecture-diagram generation for docs. | Instagram @neurobyte96 ("Diagram Design, 64.5K stars — generate technical diagrams in minutes"). |

---

## 4. Design resources & inspiration sites (URLs as given in the posts)

No GitHub repo for most of these — they are the design-prompt, palette, font, icon and
inspiration sites Vaibhav saved for de-slopifying builds. Use them as the taste input to
SlopGate's dashboard, landing page and demo video.

| # | Item | Link (as given in the post) | What it is | Source saved post |
|---|------|------------------------------|------------|-------------------|
| 64 | **MotionSites** | 🌐 motionsites.ai · studio.motionsites.ai | 1,000+ prompts for cinematic 3D websites — paste one into Claude Code/Codex and get the full site; Studio customises any design with AI in the browser. | Threads @viktoroddy ("Sharing 2 hidden-gem design websites… 1,000+ prompts for cinematic 3D websites"). threads.com/@viktoroddy/post/Dgcn8vZjeDy · Instagram @build.with.faiz · Instagram @decodingai.vs ("Motion.sites.ai"). |
| 65 | **jiro.build** | 🌐 jiro.build | 1,600+ AI-ready design prompts, incl. 200+ full templates with source code and 1,300+ sections with source code; **MCP so your AI pulls designs in by itself**; new design every Monday. | Threads @heytanzil ("Designers, thank me later. jiro.build…"). threads.com/@heytanzil/post/Dgch3X-DBuP · Threads @heytanzil ("If you build websites for clients, these 5 sites will save you hours. 1. jiro.build…"). threads.com/@heytanzil/post/DgcKxOEIX25 |
| 66 | **landdding.com** | 🌐 landdding.com | Landing-page inspiration. | Threads @heytanzil (same "5 sites" post as #65). |
| 67 | **header.design** | 🌐 header.design | 100+ headers with prompts and source code. | Threads @heytanzil (same post). |
| 68 | **footer.design** | 🌐 footer.design | Better footers (with prompts/source). | Threads @heytanzil (same post). |
| 69 | **cta.gallery** | 🌐 cta.gallery | CTA inspiration. | Threads @heytanzil (same post). |
| 70 | **HorizonX** | 🌐 horizonx.so | "Libraries that kill AI slop" #1. | Threads @marcelodesignxh — "5 libraries that kill AI slop (Thank me later): 1. HorizonX 2. Grainient 3. Arc UI 4. uberdesigner 5. Bencho". threads.com/@marcelodesignxh/post/DgbStO2xpHg |
| 71 | **Grainient** | 🌐 grainient.supply | "Libraries that kill AI slop" #2 (gradients/textures). | Threads @marcelodesignxh (same post). |
| 72 | **Arc UI** | 🌐 uiarc.dev | "Libraries that kill AI slop" #3; also "Polished agent UI kit for React". | Threads @marcelodesignxh (same post) · Threads @akbaralixasanov ("Arc UI — uiarc.dev — Polished agent UI kit for React"). threads.com/@akbaralixasanov/post/DgauvlnERfV |
| 73 | **uberdesigner** | 🌐 uberdesigner.ai | "Libraries that kill AI slop" #4. | Threads @marcelodesignxh (same post). |
| 74 | **Bencho** | 🌐 bencho.dev | "Libraries that kill AI slop" #5. | Threads @marcelodesignxh (same post). |
| 75 | **prettysites.io** | 🌐 prettysites.io · prettysites.io/backgrounds | Copy a design prompt, paste it into AI; /backgrounds is "a fitting room for your website". | Threads @mazharadesign — "I build websites with AI. They just don't look like it. These 5 are worth bookmarking: 1. prettysites.io…". threads.com/@mazharadesign/post/DgbJQ_8j0MB |
| 76 | **fontshare.com** | 🌐 fontshare.com | Free fonts with character. | Threads @mazharadesign (same post). |
| 77 | **phosphoricons.com** | 🌐 phosphoricons.com | Clean UI icons in 6 weights. | Threads @mazharadesign (same post) · Threads @krishnadesign.ui ("Phosphor Icons → phosphoricons.com"). threads.com/@krishnadesign.ui/post/DfGpOJGDPgf |
| 78 | **realtimecolors.com** | 🌐 realtimecolors.com | Test palettes on a live website. | Threads @mazharadesign (same post). |
| 79 | **UI Colors** | 🌐 uicolors.app | Tailwind palette generator. | Threads @krishnadesign.ui — "Fast building blocks for modern product UI. ▸ UI8… ▸ UI Colors. Tailwind palette generator → uicolors.app ▸ Heroicons… ▸ SVG Repo…". threads.com/@krishnadesign.ui/post/Dgbu4GGiLjT |
| 80 | **Heroicons** | 🌐 heroicons.com | Clean SVG icons. | Threads @krishnadesign.ui (same post). |
| 81 | **SVG Repo** | 🌐 svgrepo.com | Open vector library. | Threads @krishnadesign.ui (same post). |
| 82 | **UI8** | 🌐 ui8.net | Curated design assets. | Threads @krishnadesign.ui (same post). |
| 83 | **Lucide Icons** | 🌐 lucide.dev | Icon library. | Threads @krishnadesign.ui — "4 useful finds for your next design project: 1. Lucide Icons → lucide.dev/ 2. Phosphor Icons… 3. SVG Doodles… 4. Book of Shapes…". |
| 84 | **SVG Doodles** | 🌐 svgdoodles.com | Doodle SVG assets. | Threads @krishnadesign.ui (same post). |
| 85 | **Book of Shapes** | 🌐 bookofshapes.com | Shape library. | Threads @krishnadesign.ui (same post). |
| 86 | **vanta.supply** | 🌐 vanta.supply | A vault of animated visuals. | Threads @dannystuart — "Designers building hero sections, steal this list: vanta.supply… godly.website… reactbits.dev… landing.love… tympanus.net/codrops". |
| 87 | **godly.website** | 🌐 godly.website | The best websites on the internet (award-level, updated constantly). | Threads @dannystuart (same post) · Threads @viktoroddy ("godly.website → the best award-level websites, updated constantly"). threads.com/@viktoroddy/post/DgWB15CjWaO |
| 88 | **landing.love** | 🌐 landing.love | Handpicked landing pages, sorted by style. | Threads @dannystuart (same post). |
| 89 | **Codrops (tympanus.net)** | 🌐 tympanus.net/codrops | Free web-animation demos. | Threads @dannystuart (same post). |

| 90 | **Page Flows** | 🌐 pageflows.com | Recorded user journeys (real flows). | Threads @krishnadesign.ui — "Libraries for real flows, SaaS UI and dark themes. ▸ Page Flows… ▸ SaaSFrame… ▸ Dark Mode Design… ▸ UI-Patterns…". threads.com/@krishnadesign.ui/post/DgXhqbFAaHC |
| 91 | **SaaSFrame** | 🌐 saasframe.io | SaaS UI inspiration. | Threads @krishnadesign.ui (same post). |
| 92 | **Dark Mode Design** | 🌐 darkmodedesign.com | Dark website showcase. | Threads @krishnadesign.ui (same post). |
| 93 | **UI-Patterns** | 🌐 ui-patterns.com | UX interface patterns. | Threads @krishnadesign.ui (same post). |
| 94 | **60fps.design** | 🌐 60fps.design | Motion/design inspiration (one of Viktor's "5 secrets" for sites that don't look like AI). | Threads @viktoroddy — "I make websites that don't look like AI. these 5 are my secret: 1. motionsites.ai 2. studio.motionsites.ai 3. 60fps.design 4. retouche.dev 5. curated.design". threads.com/@viktoroddy/post/DgYweKZCQuL |
| 95 | **retouche.dev** | 🌐 retouche.dev | Design tool/site (same list). | Threads @viktoroddy (same post). |
| 96 | **curated.design** | 🌐 curated.design | Curated design inspiration (same list). | Threads @viktoroddy (same post). |
| 97 | **land-book.com** | 🌐 land-book.com | Landing-page inspiration, sorted by industry. | Threads @viktoroddy — "If you design with AI, save this post. 1. motionsites.ai… 3. godly.website… 4. land-book.com… 5. fontinlogo.com…". |
| 98 | **fontinlogo.com** | 🌐 fontinlogo.com | Find the fonts real brands use. | Threads @viktoroddy (same post). |
| 99 | **createmotion.io** | 🌐 createmotion.io | Motion videos & prompts for Claude. | Threads @toooldeck — "Best sites for Claude motion prompts… → createmotion.io… → academy.codearia.com/en/apps/motion-prompts… → li-evan.github.io/awesome-opus-5.5-video-prompts… → motion-graphics.org… → scenes.design…". threads.com/@toooldeck/post/DgYmdgYE1Qr |
| 100 | **Motion Prompts (Codearia)** | 🌐 academy.codearia.com/en/apps/motion-prompts | Motion prompt library. | Threads @toooldeck (same post). |
| 101 | **awesome-opus-5.5-video-prompts** | 🌐 li-evan.github.io/awesome-opus-5.5-video-prompts | Video prompt collection (GitHub Pages site; repo is `li-evan/awesome-opus-5.5-video-prompts` by URL convention — ⚠️ not separately verified). | Threads @toooldeck (same post). |
| 102 | **motion-graphics.org** | 🌐 motion-graphics.org | Viral AI motion graphics & prompts. | Threads @toooldeck (same post). |
| 103 | **scenes.design** | 🌐 scenes.design | Copy-ready animation prompts. | Threads @toooldeck (same post). |
| 104 | **affectUI** | 🌐 affectui.com | Premium agent components. "Best UI component library for Agentic tools" (per @toolfoliooo's reply). | Threads @akbaralixasanov — "Best Agentic UI websites right now: 1. affectUI — affectui.com — Premium agent components…". · Threads @toolfoliooo ("Best UI component library for Agentic tools", author's reply names toolfolio.com/tools/affectui). threads.com/@toolfoliooo/post/DgXYSwajxH0 |
| 105 | **UIShelf** | 🌐 uishelf.com | SwiftUI agent apps for iPhone/iPad/Mac + MCP for Claude Code. | Threads @akbaralixasanov (same post as #104). |
| 106 | **Kokonut UI** | 🌐 kokonutui.com | Thinking states, tool calls, streaming text (agentic UI components). | Threads @akbaralixasanov (same post). |
| 107 | **assistant-ui** | 🌐 assistant-ui.com | Open-source React chat, streaming built in. | Threads @akbaralixasanov (same post). |
| 108 | **findarepo.com** | 🌐 findarepo.com | Repo-discovery site — the @chiefaii list posts are "rebuilt daily on findarepo.com". | Threads @chiefaii (all three list posts). |
| 109 | **12 Claude animations (single-prompt each)** | 🔒 prompts in video, no links | @_therahulyadav__: "12 Claude animations that look expensive. Each one is a single prompt." Captions, follow button, title slam, before/after, terminal intro… Copy, paste, record. | Motion-prompt patterns for the SlopGate demo/landing. Prompts live in the video, not in text. | Threads @_therahulyadav__. threads.com/@therahulyadav__/post/DgcZcKOE6fM |

---

## 5. Could not be retrieved / link-gated / excluded

These were in the saved posts but produced **no usable repo, skill or library link**. Listed so
the builder doesn't go hunting for them again.

- **@neurobyte96's 10 repo links** (Instagram) — the reel itself gates all 10 links behind
  commenting "TOOLS" for a DM. The 10 repo *names* were recovered from the post's
  media-understanding text and are listed above (#1, #3, #6, #7, #22, #24, #35, #63, #18, plus
  REA). No DM was sent.
- **@crispcoding's repo** (Instagram, instagram.com/reel/C589-LOS8W4/) —
  "Comment your name to get Link of this Repo in your DM". Repo identity unknown; link gated.
- **@ahmdesign714's Claude skill** (Threads, threads.com/@ahmdesign714/post/Dgawn2ZiDv-) —
  a self-built Claude skill holding design patterns / colour combos / typography from Pinterest
  as a database, tuned for food-product posters. Shared only via "comment 'community'".
  No repo link in the post.
- **@charles.unemployed's "10 website effects that don't feel like AI slop"** (Instagram,
  instagram.com/reel/DgS-GIaSB0z/) — liquid cursor reveals, 3D flythroughs,
  particle disintegration, etc. The links are gated behind commenting "SITES"; the caption
  only names the studios (offbrand.studio, lando, shopify, jhey.dev, lusionltd, igloo.inc,
  synchronized.studio, manayerbamate, joshpuckett.me, metalab, outpacestudios.com,
  sahirveerancheri, joelcalifa.com). Design inspiration only, no repos.
- **@codewithharshad's 4 AI books + GitHub repos** (Instagram,
  instagram.com/p/DTfeBeCkg-p/) — Hands-On Large Language Models, AI Engineering,
  LLM Engineer's Handbook, Build a Large Language Model From Scratch. Repo links gated behind
  commenting "AI". (The Raschka book repo is already listed as #54.)
- **@sahelichatterjeehere's AI project templates** (Instagram,
  instagram.com/p/DYgm5sSjBVO/) — "set up these Projects on ChatGPT Projects or
  Claude… you can even make them a Claude Skill". No links, money-promise framing; skipped.
- **@thedzianis "5 viral website prompts"** (Threads,
  threads.com/@thedzianis/post/DfCDB_IEfII) — prompts live in the video, no links.
- **@yassinezaanouni — reelfolio.io** (Threads,
  threads.com/@yassinezaanouni/post/DgcnS4GzKOs) — a reels-portfolio tool, not
  dev/design relevant. Skipped.
- **Kasuo Framer template** (Threads @by.brxneo) — a paid Framer portfolio template, not a
  library/skill. Skipped.
- **GPTZero** (Instagram @aitherevolution) — closed AI-detection product, not a repo/skill.
  Skipped (conceptually adjacent to Slop Diagnosis, but nothing to load).
- **OpenArt MCP** (Instagram @aiight.so.boom) — monetisation-hustle framing, no repo. Skipped.
- **316 Instagram saved posts could not be fetched at all** (Instagram API paging ended at
  1,652 of 1,968; see `workspace/instagram-organise/SUMMARY.md`). They are still in Saved,
  unsorted — anything in them is not in this list.
- **Threads "8 design skills" list** (@noahelhadedy, threads.com/@noahelhadedy/post/DgZvgDODFdO):
  the post itself names no skills — the 8 names (Stageshow, Dimensional Drawing, Oil UI,
  design.how, Awwwards MCP, Impeccable, Taste Skill, Emil Kowalski) come from a commenter
  reply in the thread, not the author. They are included above (#3, #4, #8, #9, #10, #11,
  #12, #13) with that provenance flagged.

## Method (so the counts check out)

- Instagram: reused the 30 Nov 2026 fetch (`workspace/instagram-organise/saved_posts_compact.jsonl`,
  1,652 posts with captions + media-understanding). Keyword-swept the whole file, then re-read
  the full caption / media-understanding of every candidate post via `instagram-cli post` and
  `media-understanding`. No new Instagram fetch was needed; the file is 2 days old.
- Threads: fresh fetch 2 Dec 2026 via `threads-cli saved-posts` — **44 posts total**
  (`has_next_page: false`), all read. Where a post said "skill below", the link was taken from
  the author's own reply via `threads-cli fetch-post-comments` (adrien.ninet, toolfoliooo).
- Verification: repo owner/name confirmed via GitHub API where possible (5 direct hits before
  the unauthenticated rate limit), otherwise via web search results showing the repo page, or
  from a literal URL printed in the saved post. Items that could not be verified that way are
  flagged ⚠️ or 🔒 rather than given a guessed URL.
- Excluded throughout: generic inspiration with no usable repo/skill/library, money-making
  framings, job-roadmap and fitness/food/fashion content, and anything not retrievable.

**Totals: 109 entries** — 17 anti-slop core, 13 harness/eval, 33 dev tools/libraries,
46 design resources/sites. By Link-column flag: 26 ✅ confirmed live in this pass,
17 ⚠️ "confirm before installing", 12 🔒 name-only (link gated in the post), 54 🌐 sites
(URL as given in the post).

**Note on entry #33:** the Ollama repo is written as `` `ollama/ollama` `` (no domain) because
the file-write check could not reach that repo URL at write time (GitHub rate-limiting this
machine's IP after the API verification calls). The repo is the well-known Ollama repo on
GitHub under the owner `ollama`, verified live via the GitHub API earlier in this pass.
