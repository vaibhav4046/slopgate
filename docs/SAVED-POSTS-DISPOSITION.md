# Saved-posts disposition — every entry, used or why not

**Source list:** `docs/THREADS-INSTAGRAM-LIBRARIES.md` — 109 entries from
Vaibhav's Instagram saved posts (1,652 of 1,968 fetched) and 44 Threads
saved posts, collected 2 Dec 2026. Plus the 2 items from his own named
anti-slop list that are not in the 109 (Anti UI Slop, Vercel Web Design
Guidelines) — 111 dispositions in total. Nothing is skipped.

**Disposition values**

| Value | Meaning |
|---|---|
| USED | In the product — code, assets, or a concrete design decision, with the location. |
| RULES READ + MAPPED | Fetched live and read in full; its rules were mapped onto SlopGate's 32 markers in `docs/SAVED-POSTS-INTEGRATION.md`. Contributed **no code and no patterns** — a pattern enters the corpus only with K≥2 mined examples. |
| REFERENCE | Read/fetched; its rules or patterns were applied as acceptance criteria or composition reference in `web/DESIGN-SYSTEM.md`. Not installed (agent skill or reference site, not a runtime dependency). |
| NOTED (FOR v3) | Recorded for the next corpus expansion; not installed this sprint. |
| CREDITED | Named tool for a job; the job was done a different way, and this doc says so. |
| NOT USED | Evaluated; does not fit this build. One-line reason. |
| NOT ADOPTED | Evaluated as a pipeline alternative and deliberately not switched to. |
| NOT VERIFIED | ⚠️ in the source list — commenter-listed, path not confirmed live. Not fetched, not installed. |
| GATED | 🔒 in the source list — link gated behind a comment/DM. Only Vaibhav can recover it from his own account. |

**Totals (109):** USED 10 · RULES READ + MAPPED 4 · REFERENCE 16 ·
NOTED (FOR v3) 4 · CREDITED 1 · NOT USED 62 · NOT ADOPTED 1 ·
NOT VERIFIED 2 · GATED 9. Plus 2 named-list extras, both REFERENCE.

## §1. Anti-slop core (17)

| # | Item | Disposition | Detail |
|---|---|---|---|
| 1 | Hallmark | RULES READ + MAPPED | `Nutlope/hallmark`, gates.md fetched live 2 Dec 2026: 88 gate rows. Mapped onto markers (e.g. gate 2a → `purple-gradient`, gate 46a → `fake-testimonials`). No code/patterns contributed. See `docs/SAVED-POSTS-INTEGRATION.md`. |
| 2 | antislop rulebook | RULES READ + MAPPED | `miqdadbadjuber/anti-slop`, SKILL.md fetched live: 40 rules R-01–R-40. Mapped (e.g. R-18 → `placeholder-testimonial`, R-02 → `delve-emdash-copy`). No code/patterns contributed. |
| 3 | Impeccable | RULES READ + MAPPED | `pbakaus/impeccable`, README fetched live: 62 deterministic detector rules (the source list said 44–61; the README is authoritative). Mapped (e.g. `overused-font`). No code/patterns contributed. |
| 4 | Taste Skill | REFERENCE | `Leonxlnx/taste-skill`, SKILL.md fetched live, 381 lines verified. House rules (plain copy, one design system, real photos, browser verification) are the acceptance criteria in `web/DESIGN-SYSTEM.md` §3 ("never violet" is a real rule). Not cloned — agent skill, not a dependency. |
| 5 | Limora Unslop Hero | NOTED | Its 10 research-backed hero checks corroborate the `identical-hero` marker. Not installed (Claude skill, not a runtime dependency). |
| 6 | Humanizer | RULES READ + MAPPED | `blader/humanizer`, README fetched live: 26 ranked copy patterns from Wikipedia's "Signs of AI writing". Mapped (e.g. #8 dashes, #12 overused AI words → `delve-emdash-copy`). No code/patterns contributed. |
| 7 | UI UX Pro Max | NOTED (FOR v3) | Anti-pattern database (e.g. "AI purple and pink gradients") noted as a second source of checkable design markers for v3. Not installed. |
| 8 | Emil Kowalski skills | REFERENCE | `emilkowalski/skills`, `skills/emil-design-eng/SKILL.md` fetched live, 684 lines verified. Motion rules applied: `--ease-out: cubic-bezier(0.23, 1, 0.32, 1)`, stamp spring stiffness 260 / damping 17 (`web/DESIGN-SYSTEM.md` §4). Not cloned. |
| 9 | Stageshow | REFERENCE | `benjitaylor/skills`, `stageshow/SKILL.md` fetched live, 152 lines verified (five failure modes, 3–7 real-strings budget, poster rule). Applied to the landing/demo presentation (`web/DESIGN-SYSTEM.md` §1). Not cloned. |
| 10 | Dimensional Drawing | NOT VERIFIED | ⚠️ Commenter-listed in the "8 design skills" reply thread, not author-listed. Path not confirmed live. Not fetched, not installed. |
| 11 | Oil UI | NOT VERIFIED | ⚠️ Same provenance as #10. Not fetched, not installed. |
| 12 | design.how | NOT USED | Design-skills reference site. No section or rule taken from it; the design system was already fixed. |
| 13 | Awwwards MCP | NOTED | Reference-set idea noted — SlopGate's taste corpus should diff against real award-winning sites, not generic patterns. Not wired in (no MCP client in the product). |
| 14 | Apple Look / Apple Motion | GATED | 🔒 Link gated behind commenting "DESIGN" on the reel. Only Vaibhav can recover it from his account. |
| 15 | "30 vibe-code clichés" prompt | GATED | 🔒 Full list + prompt gated behind commenting "x". The 30-cliché list is a slop-marker list in itself and is worth recovering for v3 — Vaibhav's action, not the build's. |
| 16 | ASD-STE100 prompting trick | NOT USED | Technique, no repo. The copy rules in the build come from the Humanizer/antislop mapping, not from STE100. |
| 17 | 10 reference websites | NOT USED | Not used as a set. The build's real-site references are the labeled corpus (47 items, checked 2 Dec 2026) and the mined corpus (146 examples) — the "reference, don't average" idea is the same, the sites are the corpus's. |

## §2. Claude Code workflow, harness & eval (13)

| # | Item | Disposition | Detail |
|---|---|---|---|
| 18 | REA | NOT USED | Competitive-analysis method (reverse-engineer rival tools with evidence). Not run — no rival review/audit tool was reverse-engineered this sprint. |
| 19 | Orca | NOT USED | Parallel agents in git worktrees. Eval/judge runs were done serially; no worktrees were used. |
| 20 | HyperFrames | NOT ADOPTED | Demo-video pipeline alternative, noted. Not switched to: the existing pipeline (Puppeteer + ffmpeg + flite, `video/`) already records the real running app deterministically, and switching the day before submission would risk the video. |
| 21 | claude-code-best-practice | NOT USED | Harness-pattern reference (hooks, Stop hooks, Command → Agent → Skill). The Skill and hook in `claude-code/` were written for this repo, not copied from it. |
| 22 | Ponytail | NOT USED | Discipline reference ("laziest senior dev", shortest diff). No code taken; the verifier's own minimalism is its own. |
| 23 | Headroom | NOT USED | Context-compression layer; token-cost relevance noted for the review model. Not installed — the verifier reads repos deterministically, no LLM call needs compressing. |
| 24 | last30days | NOT USED | Research leg (fresh slop-pattern evidence, competitor checks). Not run this sprint; the corpus was built from the research-report sources and hand fetches. |
| 25 | Claude Code Power Stack | NOT USED | Harness reference (100+ hook checks). SlopGate ships one PreToolUse hook (`claude-code/hooks/verify-on-ship.sh`), not 100+ checks. |
| 26 | i-have-adhd · grokbot-webhook · brag · claude-watch | GATED | 🔒 Names only, no links in the post. `brag` (auto-video maker) was noted as interesting for the demo-video workflow but not recovered. |
| 27 | Claude skills for designers (6) | GATED | 🔒 Names only, no links. The "front-end design" match to Anthropic's official `frontend-design` skill is by name only, unconfirmed. Not recovered. |
| 28 | AIPRM | NOT USED | Prompt-library pattern only. SlopGate's prompts (judge personas, audit template) are its own. |
| 29 | Figma MCP + Playwright | NOT USED | Browser testing in this build uses `puppeteer-core` (a web devDependency, `video/work/record.js`), not Playwright. No Figma MCP wired in. |
| 30 | Skill directories | NOT USED | Discovery indexes (ClaudSkills, SkillsMP, Claudate, Agensi, Claude Marketplaces). The skills in this build were fetched directly from their repos, not via an index. |

## §3. Dev tools, agents & libraries (33)

| # | Item | Disposition | Detail |
|---|---|---|---|
| 31 | OpenHands | NOT USED | Reference architecture for the agent + sandbox + eval loop only. |
| 32 | Langflow | NOT USED | Agent-workflow builder reference only. |
| 33 | Ollama | NOT USED | No local model runs in this build. The Judge LLM is explanation-only by design and no API key is configured; nothing was run on-device. |
| 34 | Awesome MCP Servers | NOT USED | Catalogue only; no MCP server was taken from it. |
| 35 | Scrapling | NOTED (FOR v3) | Designated corpus-building tool for v3 (`D4Vinci/Scrapling`, MCP server + agent skill). Not installed — the v2 corpus was built by hand-fetching. |
| 36 | Free-for-dev | NOT USED | Free-tier sourcing not needed this sprint; deploy targets are Vercel + Fly.io per `docs/DEPLOY.md`, chosen independently. |
| 37 | Awesome | NOT USED | Discovery starting point only. |
| 38 | Awesome LLM Apps | NOT USED | Reference implementations only; no code taken. |
| 39 | Public APIs | NOT USED | No API taken from it; corpus pages were fetched directly. |
| 40 | Open Design | GATED | 🔒 Name only, no owner in the post. Not recovered. |
| 41 | ComfyUI | NOT USED | No AI-generated images anywhere in the build — screenshots are real captures of the running app. |
| 42 | ultralytics | NOT USED | No vision scoring; Slop Diagnosis scores HTML/text, not screenshots. |
| 43 | Fooocus | NOT USED | No AI-generated images (see #41). |
| 44 | Open-Generative-AI | GATED | 🔒 Name only, no owner. Not recovered. |
| 45 | img2threejs | GATED | 🔒 Name only, no owner. Not recovered. |
| 46 | Excalidraw | CREDITED | Named sketch/diagram tool. The architecture diagram in `docs/ARCHITECTURE.md` is Mermaid (text, versioned with the repo) — it was **not** drawn in Excalidraw, and this doc does not claim it was. |
| 47 | AFFiNE | NOT USED | Docs live as Markdown in the repo, not in AFFiNE. |
| 48 | vaultwarden | NOT USED | No secrets in source (grep-verified); no vaultwarden instance is involved. |
| 49 | coolify | NOT USED | Self-hosting option noted, not used — deploy is Vercel + Fly.io per `docs/DEPLOY.md`. |
| 50 | nocodb | NOT USED | Corpus/eval data live as JSON files in the repo, not in nocodb. |
| 51 | Unsloth | NOT USED | No fine-tuning. No slop classifier was trained; markers are distilled rules with K≥2 mined examples. |
| 52 | React Bits | USED | Pattern implemented, not installed: split-text hero entrance and the animated-counters pattern (`web/DESIGN-SYSTEM.md`, "Also mined" table). No package installed. |
| 53 | nanochat | NOT USED | Training-side reference only. Cited in `docs/judge-personas.md` as the Karpathy minimalism reference for the judge persona, not as code. |
| 54 | LLMs-from-scratch | NOT USED | Learning reference only. |
| 55 | project-based-learning | NOT USED | Learning resource only. |
| 56 | free-programming-books | NOT USED | Learning resource only. |
| 57 | coding-interview-university | NOT USED | Learning resource only. |
| 58 | developer-roadmap | NOT USED | Learning resource only. (Note: the link as printed in the post points at a fork under `nilbuild` — check before using.) |
| 59 | Framer Motion | USED | Already a dependency (`framer-motion ^14.14.0` in `web/package.json`): verdict stamp spring, entrances. The saved post names it; the build already used it — no change made. |
| 60 | GSAP | NOT USED | Motion in the build is framer-motion + CSS; GSAP not installed. |
| 61 | threeui | NOT USED | No 3D layer in the product. |
| 62 | 21st.dev | NOT USED | No components installed. |
| 63 | Diagram Design | GATED | 🔒 Name only, no owner found. Not recovered; the diagram is Mermaid (see #46). |

## §4. Design resources & inspiration sites (46)

| # | Item | Disposition | Detail |
|---|---|---|---|
| 64 | MotionSites | REFERENCE | Motion timing discipline (ease-out, <300ms UI) — `web/DESIGN-SYSTEM.md`, "Also mined" table. No prompts copied. |
| 65 | jiro.build | REFERENCE | Section composition reference — `web/DESIGN-SYSTEM.md`. No template copied. |
| 66 | landdding.com | REFERENCE | Landing-page structure reference — `web/DESIGN-SYSTEM.md`. |
| 67 | header.design | REFERENCE | Header/nav structure reference — `web/DESIGN-SYSTEM.md`. |
| 68 | footer.design | REFERENCE | Footer structure reference — `web/DESIGN-SYSTEM.md`. |
| 69 | cta.gallery | REFERENCE | CTA inspiration, credited in `docs/CREDITS.md`. No CTA pattern copied verbatim. |
| 70 | HorizonX | USED | Texture/shader thinking: the grain is a system token (one overlay, everywhere) and dark sections use stepped surfaces (ink → black/40 → black/50) instead of one flat dark (`web/DESIGN-SYSTEM.md` §11, `web/src/app/globals.css`). |
| 71 | Grainient | USED | Grain principle, implemented without the product: inline SVG `feTurbulence` noise overlay (`.grain::after`, 5% opacity) plus a masked noise texture on the verdict stamp (`web/DESIGN-SYSTEM.md` §12). No gradient is used as a hero or background anywhere. |
| 72 | Arc UI (uiarc.dev) | REFERENCE | Motion patterns only — the staged pipeline animation and the stamp spring (spring, origin-aware, interruptible). Components **not** installed: 259 components for six bespoke panels would be the opposite of the system's restraint (`web/DESIGN-SYSTEM.md` §13). |
| 73 | uberdesigner | USED | Editorial-hero lesson: the hero is a typeset editorial statement (big Clash Display, hairline rule, verdict ticker), not a product screenshot with a gradient; the verdict stamp is the page's one recurring visual idea (`web/DESIGN-SYSTEM.md` §14). |
| 74 | Bencho | USED | Micro-interaction vocabulary: copy button press → check feedback, preset pills' press scale, the "Running the gate…" spinner, the receipt card's calm state (`web/DESIGN-SYSTEM.md` §15). |
| 75 | prettysites.io | USED | Composition lesson: one strong idea per page, carried by a single interaction. The landing's one-idea-per-section structure and the demo as the page's single interaction (`web/DESIGN-SYSTEM.md` §6). No template's look copied. |
| 76 | fontshare.com | USED | Fonts, self-hosted: Clash Display (500/600/700) display, Satoshi (400/500/700) body, JetBrains Mono (400/500/700) code/evidence/receipts. woff2 files in `web/public/fonts/`, `font-display: swap`, no Google Fonts at runtime (`web/DESIGN-SYSTEM.md` §8). |
| 77 | phosphoricons.com | USED | All icons on the site via `@phosphor-icons/react` (v2.1.10): `duotone` feature icons, `bold` check/cross, regular navigation. No emoji icons anywhere (`web/DESIGN-SYSTEM.md` §9). |
| 78 | realtimecolors.com | USED | The method, not a generated palette: every colour pair contrast-checked before use (ink on paper 16.4:1, muted 5.2:1, gate 4.8:1, all verdict colours ≥4.7:1) — palette table in `web/DESIGN-SYSTEM.md` §10. |
| 79 | UI Colors | REFERENCE | Tailwind palette generator; cross-check on the verdict colour scale (`web/DESIGN-SYSTEM.md`, "Also mined" table). |
| 80 | Heroicons | NOT USED | Phosphor won on weight consistency (`web/DESIGN-SYSTEM.md`). |
| 81 | SVG Repo | NOT USED | Same as #80. |
| 82 | UI8 | NOT USED | Curated design assets; none taken. |
| 83 | Lucide Icons | NOT USED | Phosphor won on weight consistency. (Lucide is also named in the gated "30 vibe-code clichés" list as a cliché — see #15.) |
| 84 | SVG Doodles | NOT USED | No doodle assets in the build. |
| 85 | Book of Shapes | NOT USED | No shape assets in the build. |
| 86 | vanta.supply | REFERENCE | Motion reference — what "award-level" actually looks like, so the bar is real (`web/DESIGN-SYSTEM.md`). |
| 87 | godly.website | REFERENCE | Same as #86. |
| 88 | landing.love | REFERENCE | Same as #86. |
| 89 | Codrops (tympanus.net) | REFERENCE | Web-animation demos; motion reference (`web/DESIGN-SYSTEM.md`). |
| 90 | Page Flows | NOT USED | No recorded flows taken. |
| 91 | SaaSFrame | NOT USED | Inspiration only; no SaaS UI pattern taken. |
| 92 | Dark Mode Design | NOT USED | Inspiration only; the dark sections are the product's own ink, not a showcase pattern. |
| 93 | UI-Patterns | NOT USED | No UX patterns taken. |
| 94 | 60fps.design | REFERENCE | Motion/design inspiration; motion timing discipline with #64 (`web/DESIGN-SYSTEM.md`). |
| 95 | retouche.dev | NOT USED | Inspiration only. |
| 96 | curated.design | NOT USED | Inspiration only. |
| 97 | land-book.com | NOT USED | Inspiration only. |
| 98 | fontinlogo.com | NOT USED | Fonts came from Fontshare (#76), not from brand-font lookup. |
| 99 | createmotion.io | NOT USED | Motion prompts not used — the demo video is a real screen recording of the running app, not AI-generated motion. |
| 100 | Motion Prompts (Codearia) | NOT USED | Same as #99. |
| 101 | awesome-opus video prompts | NOT USED | Same as #99. |
| 102 | motion-graphics.org | NOT USED | Same as #99. |
| 103 | scenes.design | NOT USED | Same as #99. |
| 104 | affectUI | NOT USED | No installed component library (`web/DESIGN-SYSTEM.md`, "deliberately NOT used"). |
| 105 | UIShelf | NOT USED | SwiftUI agent apps for iPhone/iPad/Mac; the product is web. |
| 106 | Kokonut UI | NOT USED | No installed component library (see #104). |
| 107 | assistant-ui | NOT USED | No chat UI in the product; the dashboard is not a chat. |
| 108 | findarepo.com | NOT USED | Discovery site only; nothing loaded from it. |
| 109 | 12 Claude animations | GATED | 🔒 Prompts live in the video, not in text. Not transcribed or recovered; motion prompts were not taken from it (see #99). |

## Named-list extras (not in the 109)

Vaibhav's own anti-slop list (voice call, 2 Dec 2026) names two items the
saved-posts list does not. Both are dispositioned here so the named list
is also fully covered.

| Item | Disposition | Detail |
|---|---|---|
| Anti UI Slop (uizze.com) | REFERENCE | "UI taste for AI agents" — UI reference tools with real screens. Homepage fetched 2 Dec 2026. Its before/after logic ("Without Uizze / With Uizze") is mirrored in the Slop Diagnosis page: each finding shows the slop and the fix (`web/DESIGN-SYSTEM.md` §2). Not installed — a reference site, not a dependency. |
| Vercel Web Design Guidelines (vercel-labs) | REFERENCE | Skill fetched live 2 Dec 2026 from `vercel-labs/agent-skills` (`skills/web-design-guidelines/SKILL.md`, 51 lines). Its rules changed code: `:focus-visible` rings, semantic HTML before ARIA, animate `transform`/`opacity` only, `prefers-reduced-motion`, `text-wrap: balance` on headings, labels on every input, inline errors, empty states instead of broken UI (`web/DESIGN-SYSTEM.md` §5). Not cloned. |

## What "used" does not mean

- No skill repo was cloned into this repo. The skills are agent skills,
  not runtime dependencies; cloning them would add no code to the
  product. "Fetched live and read in full" means exactly that — the
  file was fetched from GitHub on 2 Dec 2026 and its contents were
  read, with line counts verified where stated (Stageshow 152,
  Taste Skill 381, Emil 684, Vercel guidelines 51).
- The four core rulebooks (Hallmark, antislop, Impeccable, Humanizer)
  contributed **no code and no patterns**. Their rules corroborate
  markers that were already distilled from mined examples; a pattern
  enters the corpus only with K≥2 independent mined examples. The
  mapping is in `docs/SAVED-POSTS-INTEGRATION.md`.
- The 316 Instagram saved posts the research pass could not fetch are
  not in the source list and not in this file. Anything in them is
  still unsorted in Saved.
