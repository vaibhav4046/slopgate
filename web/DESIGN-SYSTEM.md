> **5 Dec 2026: black and yellow glass.** The minimal light look was replaced by black (`#0A0A0A`) with tiger yellow (`#FFD60A`) as the single accent, smoked-glass panels (`.glass`, `.glass-deep`) with a yellow edge, and slanted stripe texture (own motif). New logo: a yellow tile with a black gate post and a raised barrier arm. Token names are unchanged, so every page flipped at once. Verdict colours were lightened for dark ground (confirmed `#5EE29A`, hallucinated `#FF6B5E`, unconfirmed `#FF9F43`, duplicate `#B7A8FF`). The paragraphs below describe earlier systems.

# SlopGate Design System — one coherent system, built from the anti-slop library

> **4 Dec 2026: direction 09 "Minimal" replaced the paper/vermilion look.** Chosen by the
> owner from 10 first-screen directions. Tokens now: paper `#FBFBFD`, paper-dim `#F5F5F7`,
> ink `#1D1D1F` (16.3:1), muted `#6E6E73` (4.9:1), line `#E5E5EA`, gate/link blue
> `#0066CC` (5.4:1; white on it 5.6:1), verdict colours unchanged (all 5.1:1 or more); every text colour passes WCAG AA 4.5:1. Type: Inter Tight
> (next/font) for display and body, JetBrains Mono for evidence. Film grain removed; the
> hero uses a 1px dot grid (`.dots`). Logo is the symbol mark only in the nav. The sections
> below describe the earlier system and stay as the record of how it was built.

**Thesis:** the frontend is the visible proof that SlopGate kills slop. Every choice
below was read from the source — the skill files were fetched live and read
on 2 Dec 2026 (each section names its file and line count), the sites were
fetched and read — and then combined into ONE system, not fifteen decorations.
If a library's rule and another's conflict, the system below states which won and why.

**The system in one paragraph:** warm paper ground, ink text, one vermilion accent,
film grain over everything, Clash Display for display type, Satoshi for body,
JetBrains Mono for evidence and code. Editorial, dossier-like layout: numbered
sections, hairline rules, equal edges, one section per screen. Motion is purposeful
and fast: ease-out, under 300ms for UI, one spring for the verdict stamp. No purple
gradient, no sparkle icon, no AI-slop subtext box, no emoji icons, no fake numbers.
Evidence is shown as a checklist with counts passed — never a fake percentage.

**Palette (contrast-checked, realtimecolors.com method — ratios recomputed
2 Dec 2026 with the WCAG formula; see the note below the table):**
| Token | Hex | Use | Contrast on paper |
|---|---|---|---|
| paper | `#F5F1E8` | page ground | — |
| paper-dim | `#EDE7D9` | section ground | — |
| ink | `#17130E` | text, dark sections | 16.4:1 on paper |
| ink-soft | `#2A241C` | secondary text | 13.6:1 on paper |
| muted | `#6E6455` | captions, labels | 5.2:1 on paper |
| gate (vermilion) | `#C23A12` | the one accent | 4.8:1 on paper |
| confirmed | `#1E7A4C` | verdict green | 4.7:1 on paper |
| hallucinated | `#C22E1F` | verdict red | 5.0:1 on paper |
| unconfirmed | `#8A5E00` | verdict amber | 5.1:1 on paper |
| duplicate | `#5B4CAD` | verdict violet* | 6.0:1 on paper |

*Contrast note (legit audit, 2 Dec 2026):* the table as first written had
wrong ratios (ink 15.9, muted 5.9, gate 4.6, verdict colours "≥4.8"). The
true values are above. Worse, the original gate `#D9481C` (3.8:1) and
unconfirmed `#9A6A00` (4.2:1) both **failed WCAG AA 4.5:1 for normal text** —
and both are used as small text on paper (13px links, verdict chips) and as
button fills with paper text (`bg-gate … text-paper` is 15px, also normal
text). Both tokens were darkened on 2 Dec 2026 to pass AA everywhere they
are used: gate `#D9481C` → `#C23A12` (4.8:1), unconfirmed `#9A6A00` →
`#8A5E00` (5.1:1). The hover fill `gate-deep #B23410` already passed
(5.5:1 paper-on-gate-deep) and was left alone. Every token in the table now
passes AA 4.5:1 for normal text on paper, and paper text on every token
also passes (same ratios, symmetric).

\* Violet is used only as a *data* colour for the DUPLICATE verdict, never as a
design accent, ground or gradient — the Taste Skill's "never violet" rule applies
to the page's own design, and a verdict colour is data, not decoration.

---

## 1. Stageshow — benjitaylor/skills (github.com/benjitaylor/skills)

**What it is:** a skill for building faux product UI that reads as a real product —
framed, cropped and animated the way a marketing page needs it. Read in full:
`stageshow/SKILL.md` (152 lines, fetched 2 Dec 2026 from
`benjitaylor/skills`, `main` branch).

**What I used:**
- *The five failure modes as a checklist:* too much, wireframe, boxed, flat, bland.
  The live demo panel was checked against each: real words only on what the story
  is about (the verdict, the evidence), placeholder lines nowhere near the eye,
  the window filling its frame instead of floating in a plate.
- *Restraint — a budget for words (3–7 real strings):* the hero carries one story
  ("AI writes the bug reports now…"), the demo carries the verdict and the
  evidence, nothing else competes.
- *The poster rule:* the first frame must tell the story alone. The demo's idle
  state shows the hallucinated preset already loaded, so a screenshot still reads.
- *No stock AI logos:* "sparkles, purple, a letter in a colored square" are listed
  as faults — none appear anywhere on the site.

**Where it shows:** the Live Demo panel (landing §03) — a full, structured screen
in quiet tones, the verdict stamp as the payoff, the pipeline rows as the story
beats; the dashboard detail panel, framed as a case file, not a screenshot pasted
in a card.

## 2. Anti UI Slop — uizze.com

**What it is:** "UI taste for AI agents" — UI reference tools with real screens,
journeys and licensed design materials, so an agent can be shown what good looks
like instead of generating the average. Fetched 2 Dec 2026 (uizze.com homepage).

**What I used:** the core idea — *show, don't describe*. The site does not claim
good taste in copy; it demonstrates it in the demo panel, the evidence checklist,
the receipt view. The before/after logic of Uizze's landing ("Without Uizze / With
Uizze") is mirrored in the Slop Diagnosis page: each finding shows the slop
evidence next to the human fix, side by side.

**Where it shows:** the Diagnose page's finding cards (evidence / why slop /
fix at root, three columns) and the landing page's own restraint — the page is the
proof, not a claim about the page.

## 3. Taste Skill — github.com/Leonxlnx (tasteskill 2.5.1)

**What it is:** the anti-slop frontend skill. Builds professional company sites at
the level of figma.com and x.ai: plain copy in a voice of its own, one system, one
section per screen, equal edges, real product UI, a hero entrance and one or two
dealt moments per page, and a checker + finish gate. Read in full:
`skills/taste-skill/SKILL.md` (381 lines, fetched 2 Dec 2026 from
`Leonxlnx/taste-skill`, `main` branch).

**What I used:**
- *House rules, applied literally:* one section per screen (every landing section
  is one or two screens at 1440×900); equal left/right content edges (one
  `.max-w-7xl` wrap, one grid); hover micro-animations (linked cards lift 2px,
  buttons step on hover and press on click — `active:scale-[0.97]`); the hero
  enters once on load (staggered word reveal); one dealt moment per page — the
  verdict stamp slam.
- *Never violet:* the page's own design contains no violet or lavender accent,
  ground, gradient or tint. (See palette note: violet survives only as the
  DUPLICATE verdict's data colour.)
- *Copy rules:* the h1 names the category and the buyer; a noun in every heading;
  buttons are a verb and an object ("Run the gate", "Connect to Claude", "Diagnose
  this page"); no slop words, no stock phrases, no invented figures — every
  statistic is cited with source and date, and unmeasured numbers are labelled
  "pending".
- *Tech pages may have effects:* SlopGate is a developer tool, so one effect is
  allowed — the film grain + the verdict stamp. No shader hero, no WebGL scene:
  the product's own UI is the visual.
- *No caption under any visual:* the verdict ticker has no explanatory caption
  box; the one-line note under it is a data label, not a caption.

**Where it shows:** everywhere structural — the section rhythm, the hero entrance,
the button press states, the copy voice, the absence of violet.

## 4. Emil Design Engineering — github.com/emilkowalski/skills

**What it is:** Emil Kowalski's design-engineering philosophy (ex-Vercel, ex-Linear;
author of Sonner). 20 skills; the main one, `emil-design-eng`, is mostly about
animation with general design advice. Read: `skills/emil-design-eng/SKILL.md`
(684 lines, fetched 2 Dec 2026 from `emilkowalski/skills`, `main` branch).

**What I used:**
- *The animation decision framework, in order:* should it animate (the verdict
  stamp: rare, first-time — yes; nav hover: tens of times a day — reduced to a
  colour step); what is the purpose (the stamp slam = state indication + payoff;
  the pipeline rows = explanation); which easing (custom cubic-bezier
  `cubic-bezier(0.23, 1, 0.32, 1)` — strong ease-out — for entrances; springs
  for the stamp); how fast (UI under 300ms; the stamp spring settles in ~500ms
  because it is the payoff, not a control).
- *Never ease-in for UI; never animate from scale(0):* the stamp springs from
  scale 2.4 with a rotate, never from nothing; dropdowns and tabs use ease-out.
- *Buttons must feel responsive:* `transform: scale(0.97)` on `:active` on every
  pressable element; `transition: transform 160ms var(--ease-out)` — exact
  properties listed, never `transition: all`.
- *Springs for the decorative, duration for the functional:* the stamp uses a
  framer-motion spring (stiffness 260, damping 17, bounce ~0.2); the pipeline
  progress uses timed steps.
- *Unseen details compound:* focus-visible rings on every control, tabular
  numerals in the eval table, `aria-label`s on icon-only buttons, labels on
  every input.

**Where it shows:** the verdict stamp animation, every button's press state, the
pipeline's staged timing, the focus rings.

## 5. Vercel Web Design Guidelines — github.com/vercel-labs

**What it is:** Vercel's living list of the hundreds of small decisions that make
interfaces succeed — interactions, animations, layout, content, forms,
performance, design — plus the `web-design-guidelines` agent skill that audits
code against them. Read: the skill in `vercel-labs/agent-skills`
(`skills/web-design-guidelines/SKILL.md`, 51 lines, fetched 2 Dec 2026;
100+ rules per the repo README, rules in the skill's `references/`).
Correction 2 Dec 2026: an earlier draft of this section named a `command.md`
(191 lines) and a `vercel-labs/web-interface-guidelines` repo — neither exists
under those names, so both were removed.

**What I used — the rules that changed code:**
- Keyboard works everywhere; visible `:focus-visible` rings; never
  `outline-none` without a replacement.
- Semantic HTML before ARIA: real `<button>`, `<a>`, `<label>`, `<table>` (the
  eval section is a real table).
- Animate `transform`/`opacity` only; never `transition: all`; honour
  `prefers-reduced-motion` (Lenis smooth scroll and the hero entrance both
  disable under reduced motion).
- Typography: `…` not `...`; curly quotes; `text-wrap: balance` on headings
  (`text-balance`); tabular numerals in number columns.
- Forms: labels on every input, `spellCheck={false}` on the URL/code inputs,
  placeholders end with `…`, errors inline next to fields.
- Content: text containers handle long content (`truncate`, `break-words`);
  empty states render instead of broken UI (the queue's "No reports with this
  verdict" state).
- Copy: active voice, Title Case headings, numerals for counts, specific button
  labels, error messages with a next step.
- Design: layered shadows, crisp semi-transparent borders, nested radii
  (child radius ≤ parent), hue-consistent borders on dark grounds.

**Where it shows:** the eval table, the form labels and focus states, the
typography details, the reduced-motion handling.

## 6. prettysites.io

**What it is:** website designs with complete prompts, source files and media to
adapt — "Choose a design. Copy its prompt. Paste it into your AI website builder."
Fetched 2 Dec 2026 (homepage lists 70+ designs).

**What I used:** the composition lesson from its best designs — one strong idea
per page, carried by a single interaction (a draggable shelf, a scroll-driven
walk, a before/after reveal). SlopGate's one idea per screen is the same
discipline: the hero is the line; the demo is the kill; the pipeline is the
decision table. I did not copy any template's look.

**Where it shows:** the landing page's one-idea-per-section structure; the demo
as the page's single interaction.

## 7. prettysites.io/backgrounds

**What it is:** "a fitting room for your website" — backgrounds tried on designs
before committing.

**What I used:** the fitting-room method: the background is tried against the
content, not chosen first. The paper ground was chosen because the product is a
dossier — evidence, receipts, stamps — and paper is the material of dossiers.
The dark ink sections are the "evidence room" counterpart, used only where the
content is a verdict or a config (pipeline, MCP setup).

**Where it shows:** the paper/ink alternation of the landing sections; the dark
pipeline and MCP panels.

## 8. fontshare.com

**What it is:** free fonts with character. Fetched via the Fontshare CSS API,
2 Dec 2026; woff2 files self-hosted in `public/fonts/`.

**What I used:** the pairing — **Clash Display** (500/600/700) for display type,
**Satoshi** (400/500/700) for body, **JetBrains Mono** (400/500/700) for code,
evidence, receipts and labels. Self-hosted with `font-display: swap` and a
preload-friendly local path; no Google Fonts dependency at runtime.

**Where it shows:** every headline (Clash Display), all body copy (Satoshi),
all evidence/receipts/code (JetBrains Mono).

## 9. phosphoricons.com

**What it is:** clean SVG UI icons in 6 weights. Used via `@phosphor-icons/react`
(npm, v2.1.10).

**What I used:** one family, one weight per context — `duotone` for feature
icons, `bold` for check/cross marks, regular for navigation. No emoji icons
anywhere on the site (that is itself a slop marker, B7 in the corpus).

**Where it shows:** every icon on the site — pipeline agents, verdict checks,
copy buttons, nav, dashboard.

## 10. realtimecolors.com

**What it is:** a palette generator that shows a palette on a real page and
checks contrast as you pick.

**What I used:** the method, not a generated palette — every colour pair in the
system was checked for contrast before use (see the palette table at the top:
ink on paper 16.4:1, muted on paper 5.2:1, gate on paper 4.8:1, all verdict
colours ≥4.7:1). The palette itself was chosen for the product (paper dossier +
one vermilion), then verified, not generated by the tool.

**Where it shows:** the palette table above; the fact that muted small text
still passes WCAG AA.

## 11. horizonx.so

**What it is:** UI kits, textures, shaders and mockups for vibe coders — 1,000+
products, editable finishes, MCP access. Fetched 2 Dec 2026.

**What I used:** the texture/shader thinking — a page needs a material, not a
flat fill. HorizonX's "remix it, then export" approach is why the grain is a
system token (one overlay, everywhere) rather than a one-off effect, and why
the dark sections use stepped surfaces (ink → black/40 → black/50) instead of
one flat dark.

**Where it shows:** the film-grain overlay, the stepped dark surfaces in the
pipeline/MCP/dashboard panels.

## 12. grainient.supply

**What it is:** grainy gradients, animated gradients, AI backgrounds and a
shader tool — "Grainient combines grainy and smooth gradients". Fetched
2 Dec 2026.

**What I used:** the grain principle, implemented without the product: an inline
SVG `feTurbulence` noise overlay (`.grain::after`, fixed, 5% opacity) plus a
masked noise texture on the verdict stamp so the stamp reads as printed, not
drawn. No gradient is used as a hero or a background anywhere — grain is the
texture, paper is the ground.

**Where it shows:** the grain overlay on every page; the stamp's distressed edge.

## 13. uiarc.dev (Arc UI)

**What it is:** a React UI library "your AI agents can build with" — 259 animated
components, 134 blocks, shadcn CLI or MCP install, reduced-motion behaviour
built in. Fetched 2 Dec 2026.

**What I used:** the motion patterns, not the components — Arc's animated
components are the reference for how the pipeline rows light up in sequence
and how the verdict stamp lands (spring, origin-aware, interruptible). The
components themselves were not installed: SlopGate's panels are bespoke, and
installing a 259-component library for six panels would be the opposite of the
system's restraint.

**Where it shows:** the staged pipeline animation, the stamp spring, the
reduced-motion handling.

## 14. uberdesigner.ai

**What it is:** award-level website templates as prompts, Vite + React projects
and Figma files — "so what you ship never looks like slop". Fetched 2 Dec 2026.

**What I used:** the editorial-hero lesson — its templates start from a finished,
award-level design and work backwards, which is why SlopGate's hero is a
typeset editorial statement (big Clash Display, hairline rule, verdict ticker)
rather than a product screenshot with a gradient. The "nightshelf" pattern —
one strong visual idea, carried through the whole page — is the verdict stamp.

**Where it shows:** the hero's editorial structure; the stamp as the page's one
recurring visual idea.

## 15. bencho.dev

**What it is:** a library of interactive React components and micro-interactions
("VPN — Press", "Thinking orb — Hover", "Crumpled receipt — Drag") — every block
live, tunable, copyable. Fetched 2 Dec 2026.

**What I used:** the micro-interaction vocabulary — press, hover, drag and
loading states as first-class design, not afterthoughts. The copy button's
press → check feedback, the preset pills' press scale, the "Running the gate…"
spinner, the receipt card's drag-free calm: each state was designed, following
Bencho's premise that the interaction *is* the component.

**Where it shows:** the copy-feedback states (MCP config, GitHub comment
export), the preset pills, the running spinner, the stamp's landing.

---

## Also mined from Vaibhav's saved posts (Threads + Instagram)

These were found in his saved content and folded into the same system; the full
mining notes are in `docs/slop-markers-mined.md`.

| Resource | What it is | Used for |
|---|---|---|
| reactbits.dev | 165+ free animated text effects and backgrounds | Split-text hero entrance (implemented, not installed); animated counters pattern |
| motionsites.ai / 60fps.design | Motion prompts; 60fps design | Motion timing discipline (ease-out, <300ms UI) |
| jiro.build | 1,600+ AI-ready design prompts + MCP | Section composition reference |
| landdding.com, header.design, footer.design | Landing-page, header and footer inspiration | Nav + footer structure |
| osp.fyi/anti-slop | Rulebook against AI slop in code | The diagnosis corpus's design half (markers B1–B10) |
| vanta.supply, godly.website, landing.love, tympanus.net/codrops | Animated visuals; best websites; landing inspiration; web animation | Motion reference — what "award-level" actually looks like, so the bar is real |
| uicolors.app | Tailwind palette generator | Cross-check on the verdict colour scale |
| svgrepo.com, heroicons.com, lucide.dev | Open vector libraries | Not used — Phosphor won on weight consistency |

## What was deliberately NOT used

- **No purple gradient, no glassmorphism, no gradient text** — the three most-copied
  "premium" effects; each is a slop marker in the corpus (B1, B8).
- **No emoji icons, no sparkle marks** — markers B3, B7.
- **No installed component library** (Arc UI, shadcn) — the site's panels are
  bespoke; a library would have added 259 components of weight for six panels.
- **No stock photography** — the product's own UI is the visual; Taste Skill's
  rule that software shows its own UI as live HTML.
- **No invented numbers** — every statistic is cited; unmeasured numbers are
  labelled "pending". The eval section reports per-class results, never a blended
  accuracy.

## Tokens (the whole system, in one place)

See `src/app/globals.css` (`@theme`): `--font-display`, `--font-sans`,
`--font-mono`; `--color-paper`, `--color-paper-dim`, `--color-ink`,
`--color-ink-soft`, `--color-muted`, `--color-line`, `--color-line-dark`,
`--color-gate`, `--color-gate-deep`, `--color-verdict-*`. Components:
`.stamp` (rubber-stamp verdict), `.grain` (film grain), `.rule` / `.rule-dark`
(hairline rules), `.codeblock`, `.leader`, `.animate-marquee`, `.animate-caret`.
Motion: `--ease-out: cubic-bezier(0.23, 1, 0.32, 1)` (Emil), spring
`stiffness 260, damping 17` for the stamp.
