# Saved-posts integration — Threads + Instagram libraries in SlopGate

Source list: `docs/THREADS-INSTAGRAM-LIBRARIES.md` (109 entries collected
2 Dec 2026 from Vaibhav's Instagram saved posts, 1,652 of 1,968 fetched, and
44 Threads saved posts, all fetched). This file records exactly which of
those entries were used in SlopGate, how, and which were not — and why.

## What was fetched live (2 Dec 2026)

The four anti-slop core sources were fetched from their canonical repos on
2 Dec 2026 and read in full (rule lists, not marketing pages):

| Source | Repo | File read | What it contains |
|---|---|---|---|
| antislop rulebook | `miqdadbadjuber/anti-slop` | `skills/antislop/SKILL.md` (53,842 bytes) | 40 rules R-01–R-40 in three tiers (Hard Gate / Purpose-Gate / Quality Locks) + a Part 1 diagnostic pattern table |
| Hallmark | `Nutlope/hallmark` | `skills/hallmark/references/gates.md` (39,061 bytes) | 88 gate rows, numbers 1–85 with a/b sub-clauses, tiers Floor / Reflex / Finish |
| Impeccable | `pbakaus/impeccable` | `README.md` (19,526 bytes) | 62 deterministic detector rules, no LLM, no API key (README, 2 Dec 2026). The saved-posts list said "44–61 rules"; the fetched README says 62 — the README is authoritative |
| Humanizer | `blader/humanizer` | `README.md` (13,801 bytes) | 26 ranked copy patterns, sourced from Wikipedia's "Signs of AI writing" |

Note: the saved-posts list says Hallmark has "69 slop-test gates". The
fetched `gates.md` contains 88 gate rows (numbers 1–85, several with a/b
clauses). The fetched file is authoritative; 69 was the saved post's figure.

Files were fetched live, not pinned to a commit — rule numbers above are as
in the files on 2 Dec 2026. Re-fetch before quoting a rule number in a
future corpus version.

## Marker corroboration — the 32 SlopGate markers vs the fetched rule lists

SlopGate's corpus is mined from real examples (v1: 117 analysed / 23
distilled; v2: 29 analysed / 9 distilled; two same-day samples, never
blended — see `docs/CORPUS-EXPANSION-2026-12-02.md`). The rule lists below
do **not** add patterns to the corpus: a pattern enters only with K≥2
verified examples. What the mapping shows is independent corroboration —
17 of the 32 mined markers are the same tell a named rule already bans,
which is evidence the corpus is measuring real slop, not one person's taste.

**Corroborated — the same tell, named by a rule (17):**

| SlopGate marker | Corroborated by |
|---|---|
| `purple-gradient` | antislop "Generic Blue-Purple Gradient"; Hallmark gate 2a (Floor); Impeccable README ("Purple-to-blue gradients") |
| `gradient-blobs` | antislop "Excessive Glassmorphism" + "Glow Everywhere"; Hallmark gate 29 (glow/wash) |
| `overused-fonts` | antislop "Generic AI Typography"; Hallmark gate 1 (Inter/Roboto/etc as display); Impeccable rule `overused-font` |
| `delve-emdash-copy` | antislop "Em Dash" + R-02; Hallmark gate 19 (em/en dashes); Humanizer #8 "Dashes as the universal connector" + #12 "Overused AI words" |
| `hype-superlative` | antislop "AI Marketing Buzzwords"; Hallmark gate 19 buzzwords (seamless, supercharge, unlock…); Humanizer #13 "Inflated significance" |
| `ai-powered-headline` | antislop "AI Marketing Buzzwords"; Hallmark gate 19 |
| `fake-testimonials` | antislop "Fake Testimonials" + R-18; Hallmark gate 46a (invented testimonial) |
| `placeholder-testimonial` | antislop R-18; Hallmark gate 19 (placeholder names "Jane Doe") + 46a |
| `vague-stats` | antislop "Fake Statistics" + R-17; Hallmark gate 46a (invented metric) |
| `unitless-stats` | antislop R-17 ("no statistic without a real source"); Hallmark gates 46a/46b |
| `identical-hero` | antislop "Monotonous Layout"; Hallmark gate 8 (the AI template) |
| `identical-card-grids` | antislop "Copy-Paste Feature Cards"; Hallmark gate 3 (three equal icon-above-heading tiles) |
| `centred-template` | antislop "Monotonous Layout" / "Uniform Section Rhythm"; Hallmark gate 6b (all on one centred axis) |
| `sparkle-logo` | antislop "Generic AI Icons" (sparkle, star, magic) |
| `vague-authority` | antislop "Fabricated Trust Claims"; Humanizer #17 "Borrowed authority" |
| `no-product-shown` | antislop "Demo Without a Product"; Hallmark gates 84 (fake product) / 81 (empty picture) |
| `chatbot-leftover` | Humanizer #24 "Chatbot residue" |

**Partial / adjacent — a related tell, not the same one (6):**

| SlopGate marker | Adjacent rule |
|---|---|
| `ai-subtext-boxes` | antislop "Eyebrow Badge Above the Headline" / Hallmark gate 54 (eyebrow) — related (meaningless text above a heading) but subtext boxes are blocks, not eyebrow pills |
| `emoji-opener`, `emoji-bullets` | Hallmark gate 30a (emoji standing in for an icon) — related, but the markers are about emoji as copy decoration, not icon replacement |
| `engagement-bait-closer` | Humanizer #2 "One-line closers and dramatic fragments" — related shape, different intent |
| `scarcity-framing` | Humanizer #16 "Sales language" — same family, not the same tell |
| `triple-slogan-headings` | Humanizer #6 "Forced triads" — same family, not the same tell |

**SlopGate-mined only — no named rule in the fetched lists (9):**
`comment-bait-cta`, `link-listicle`, `listicle-hook`, `roadmap-no-tradeoff`,
`day-serial`, `self-contradicting-copy`, `unresolved-sentence`,
`catch-all-persona`, `seo-scaffolded-page`. These come from the mined
corpus (v1 shitfa.st exhibits, v2 first-hand fetches); no fetched rule list
names them. That is a finding, not a defect: the corpus caught tells the
rulebooks miss.

## Gaps — named rules with NO SlopGate marker (v3 candidates, not added)

These are real, checkable tells SlopGate does not yet detect. They are
**not** in the corpus: adding one needs K≥2 mined examples first, per the
corpus method. Listed here so the next expansion knows where to look.

- **Contrast below WCAG AA** — antislop R-25, Hallmark gate 40 (Floor),
  Impeccable low-contrast rule. SlopGate has no contrast check. This one
  matters: the design system's own palette table had wrong ratios and two
  colours below AA for normal text; the table was corrected in
  `web/DESIGN-SYSTEM.md` this session (see the legit-audit note there).
- **Dead controls / fake send** — antislop R-26, Hallmark gate 70 (a form
  that prints "Sent" with no request behind it).
- **Nav links to nowhere** — antislop R-24.
- **Tracked-caps labels** — Hallmark gate 67; **one coloured word in a
  headline** — gate 38iii; **template punctuation** (middle dots, arrows
  glued to buttons) — gate 63; **AI nav / AI footer** — gate 42;
  **email sign-up as the last section** — gate 85; **wireframe page**
  (>5 empty slots) — gate 68; **the echo** (one fact in 4+ sections) —
  gate 69; **card in a card** — gate 4 (Floor); **mono as costume** —
  gate 64.
- **Template components** (antislop Part 1): bento grid, fake terminal
  window, "How It Works" always 3 steps, "Trusted By" logo bar, 4-column
  template footer, "Most Popular" pricing card, 3 pricing tiers, generic
  CTAs, small arrows on every button, AI capsule badges, coloured left
  stripe on cards.
- **Humanizer copy patterns with no marker:** #1 "Not X but Y", #3 sayings
  that sound deep, #4 staged run-up before the point, #7 repeated sentence
  openings, #9 stacked qualifiers, #10 hyphenated pairs everywhere, #11
  passive voice and missing subjects, #14 vague connection or association,
  #15 shallow -ing phrases, #18 avoiding is/are/has, #19 bold as
  decoration, #20/#21 OKRs/KPIs, #22 decorative headings, #23 curly
  quotation marks, #25 a heading repeated in its first sentence, #26
  re-explaining what the reader knows.

## What else from the list was used, and how

- **Design resources (already in the build, §4 of the source list):**
  prettysites.io, fontshare.com, phosphoricons.com, realtimecolors.com,
  horizonx.so, grainient.supply, uiarc.dev, uberdesigner.ai, bencho.dev —
  all documented with concrete use in `web/DESIGN-SYSTEM.md` (Fontshare
  woff2 files on disk in `web/public/fonts/`; `@phosphor-icons/react` in
  `web/package.json`; grain overlay in `web/src/app/globals.css`). The
  source list independently confirms the same nine sites from Vaibhav's
  saved posts.
- **Framer Motion** (#59): already a dependency (`framer-motion ^14.14.0`
  in `web/package.json`) and used for the dashboard/diagnosis motion.
  The saved post names it; the build already used it — no change made.
- **Taste Skill, Emil Kowalski, Stageshow, Vercel Web Design Guidelines:**
  named in `web/DESIGN-SYSTEM.md` as design-taste references for the
  landing/dashboard. The saved-posts list confirms Taste Skill
  (github.com/Leonxlnx/taste-skill) and Emil (github.com/emilkowalski) as
  ✅ verified; Stageshow (github.com/benjitaylor/skills) as ✅ verified.
  Their house rules (plain copy, one design system, real photos, browser
  verification before handover) are the acceptance criteria the
  screenshots in `screenshots/` were checked against. The skill repos
  themselves were **not** cloned into this repo — they are agent skills,
  not runtime dependencies, and cloning them would add no code to the
  product. The "cloned and read" wording in DESIGN-SYSTEM.md was
  corrected to state what was actually done (see below).
- **Scrapling** (#35, `D4Vinci/Scrapling`): designated corpus-building
  tool for the next expansion (v3). Not installed in this sprint — the v2
  corpus was built by hand-fetching. Recorded here so v3 starts with a
  scraper instead of manual fetches.
- **Excalidraw** (#46): credited sketch/diagram tool. The architecture
  diagram in `docs/ARCHITECTURE.md` is Mermaid (text, versioned with the
  repo); Excalidraw is the tool named for hand-drawn diagram iterations.
  The diagram was not drawn in Excalidraw and this file does not claim it
  was.
- **Limora Unslop Hero** (#5): its 10 research-backed hero checks are a
  second corroboration source for the `identical-hero` marker. Not
  installed (Claude skill, not a runtime dependency).
- **UI UX Pro Max** (#7): anti-pattern database noted as a second source
  of checkable design markers for v3. Not installed.
- **HyperFrames** (#20): noted as a demo-video pipeline alternative.
  Not adopted: the existing video pipeline (Puppeteer + ffmpeg, see
  `video/`) already records the real running app deterministically, and
  switching pipelines the day before submission would risk the video.
- **Awwwards MCP** (#13): reference-set idea noted — SlopGate's taste
  corpus should diff against real award-winning sites, not generic
  patterns. Not wired in (no MCP client in the product).

## What was NOT used, and why

- **React Bits, MotionSites, jiro.build, 21st.dev, threeui, GSAP,
  Codrops, vanta.supply, godly.website, landing.love and the other
  inspiration sites (§4):** design inspiration only. No components were
  installed: the landing/dashboard already have a fixed design system,
  and pulling in 165+ animated effects or a 3D layer the day before
  submission would add bloat, not quality. Listed here so nobody
  re-discovers them as "unused".
- **Orca, REA, claude-code-best-practice, Ponytail, Headroom, last30days,
  OpenHands, Langflow, Ollama, ComfyUI, Unsloth, nanochat,
  LLMs-from-scratch:** harness / training / infra references. None is a
  runtime dependency of the verifier or the dashboard; none was installed.
- **Gated / link-less entries (§5 of the source list):** the "30 vibe-code
  clichés" prompt, Apple Look / Apple Motion skills, @crispcoding's repo,
  @ahmdesign714's skill, the "12 Claude animations" prompts, and the
  "10 website effects" links are all gated behind a comment/DM on the
  original post. They were **not** recovered — recovering them needs
  Vaibhav commenting from his own account, which only he can do. The
  30-cliché list in particular is a slop-marker list in itself and is
  worth recovering for v3 (his action, not the build's).
- **316 Instagram saved posts the research pass could not fetch:** not in
  the source list, not in this file. Anything in them is still unsorted in
  Saved.

## Verification of DESIGN-SYSTEM.md skill claims (legit audit, 2 Dec 2026)

`web/DESIGN-SYSTEM.md` said the five named skill repos were "cloned
2 Dec 2026, read in full (152/381/684/191 lines)". No skill repo exists on
disk in this workspace, so each file was fetched live from GitHub on
2 Dec 2026 and checked:

- **Stageshow** — `benjitaylor/skills`, `stageshow/SKILL.md`: **152 lines,
  verified.** The five failure modes (too much, wireframe, boxed, flat,
  bland), the 3–7 real-strings budget and the poster rule are all real.
  The path in DESIGN-SYSTEM.md was wrong (`skills/stageshow/…`) — fixed.
- **Taste Skill** — `Leonxlnx/taste-skill`, `skills/taste-skill/SKILL.md`:
  **381 lines, verified.** "Never violet" is a real rule (lines 224, 373).
- **Emil** — `emilkowalski/skills`, `skills/emil-design-eng/SKILL.md`:
  **684 lines, verified.**
- **Vercel** — the skill lives in `vercel-labs/agent-skills`,
  `skills/web-design-guidelines/SKILL.md` (51 lines, verified; 100+ rules
  per the repo README). The DESIGN-SYSTEM.md draft named a `command.md`
  (191 lines) and a `vercel-labs/web-interface-guidelines` repo — **neither
  exists under those names**. Corrected in DESIGN-SYSTEM.md.
- **Anti UI Slop (uizze.com)** — site fetched 2 Dec 2026; the wording in
  DESIGN-SYSTEM.md already said "fetched", which is accurate.

The DESIGN-SYSTEM.md provenance lines now say "fetched", with the correct
paths. The palette table there was also corrected with recomputed contrast
ratios, and the gate/unconfirmed tokens were darkened to pass WCAG AA
(see the note in that file).
