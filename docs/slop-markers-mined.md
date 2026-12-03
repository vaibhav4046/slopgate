# Slop markers mined from the author's saved posts — SlopGate diagnosis corpus (draft 1)

**Purpose:** the pattern library behind Slop Diagnosis (POST /api/v1/diagnose).
The backend agent builds the diagnosis corpus from this file. This is a first draft,
written 2 Dec 2026 so the backend can start on it — it will grow as more examples are
analysed.

**Method (honest numbers, no inflation):**
- Sample: **95 saved posts** scanned 2 Dec 2026 — 45 from Threads (the author's account,
  `threads-cli saved-posts`) and 50 from Instagram (the author's account,
  `instagram-cli saved-posts`).
- Counts below are occurrences **in that 95-post sample**. A marker's recurrence is the
  evidence it is a shared pattern, not one person's opinion.
- Visual/design markers come from the anti-slop posts Vaibhav himself saved (they name
  the markers explicitly) plus the skill repos read for the design system
  (Stageshow, Taste Skill, Emil Design Engineering, Vercel Web Interface Guidelines).
  Those are labelled "named in saved anti-slop post" rather than counted in the sample.
- **Quality over quantity:** slop is highly repetitive. The value is the shared
  pattern, not the example count. The corpus reports the true numbers:
  `N examples analysed, M recurring patterns distilled, each pattern verified
  across K independent examples`. Never claim a billion. Never inflate N.

## How to read a row

| Field | Meaning |
|---|---|
| Marker | The repeatable tell |
| Where found | The saved post(s) it was mined from (username + link) |
| Recurrence | Count in the 95-post sample, or "named" for design markers |
| Why it is slop | What makes a human reader's pattern-matching fire |
| Human alternative | What a person would do instead — the fix at the root |

---

## A. Copy markers (counted in the 95-post sample)

### A1. Comment-bait CTA — "Comment X and I'll send you the Y"
- **Where found:** @aartii.py (Threads, "Comment 'Al' and I'll send you all the complete video links"), @instagram reel DgXaJtzNp6m ("Comment 'send' and I'll send the list to you"), @instagram reel DgCE_s_N4gj ("Comment TOKENS and I'll send you the repo"), @instagram reel Df4noFfgDHK ("Comment 'LINKS' and I'll DM you all 7 videos"), @instagram reel DgS-GIaSB0z ("Comment 'SITES' for all ten links"), @instagram reel DgaFawENoD2 ("6 free resources… in this order 👇")
- **Recurrence:** 13 of 95
- **Why it is slop:** the value is held hostage behind an engagement transaction. A human who wanted to help would put the link in the post. The pattern exists to farm comments for the algorithm, and readers have learned to read it as a funnel, not a favour.
- **Human alternative:** put the link, the list, or the file in the post itself. If it must live elsewhere, say where and why in one line.

### A2. Emoji opener — 🚀 🔥 💡 ✨ 🤯 as the first thing on the page
- **Where found:** @her_journal1427 (Threads, "🚀 My AI Engineer Roadmap"), @instagram reel Df_-r1atrSD, @instagram reel DfkZgfGykps ("Claude just got a SUPERPOWER upgrade! 🤯⚡"), @instagram reel DgSsuGIxJxD, plus 5 more in the sample
- **Recurrence:** 9 of 95
- **Why it is slop:** an emoji is doing the job a first sentence should do — tell the reader what this is and why it matters. Models default to it because it reads as energy without saying anything. Humans open with the fact.
- **Human alternative:** first line is the concrete claim ("Here are the 7 talks I'd start with" — no emoji needed).

### A3. Engagement-bait closer — "Save this", "Save this now", "Follow for more"
- **Where found:** @viktoroddy (Threads, "save this now! ⬇️", "If you design with AI, save this post"), @toooldeck ("Save this list to generate smooth motion graphics"), @heytanzil ("Save rn"), @instagram reel DgPrc96EypK ("Save this list and start l…"), plus 7 more
- **Recurrence:** 12 of 95
- **Why it is slop:** the post asks for the save before it has earned it, and says nothing about what the reader gets. It is a growth instruction pasted onto content, not part of the content.
- **Human alternative:** end on the useful thing itself. If it is worth saving, the reader will save it without being told.

### A4. Listicle hook with a round number and no substance in the hook — "7 free videos", "5 secret sites", "12 Claude animations"
- **Where found:** @instagram reel DgFwEtQiIJH ("7 free videos that teach you AI engineering"), @instagram reel DgVTm-EtGXo ("5 Forensic ML projects"), @_therahulyadav__ (Threads, "12 Claude animations that look expensive. Each one is a single prompt"), @viktoroddy ("these 5 are my secret")
- **Recurrence:** 4 of 95 with the exact hook shape; the numbered-list body appears in 20+ posts in the sample
- **Why it is slop:** the number is the whole promise. The hook contains no claim that can be checked — only a count and a superlative. Readers have learned that the list that follows is usually interchangeable.
- **Human alternative:** lead with the one item that is actually surprising, and say why. The count is a detail, not the headline.

### A5. Hype superlative with nothing behind it — "hidden gem", "insane", "instantly", "secret"
- **Where found:** @viktoroddy ("Sharing 2 hidden-gem design websites that will instantly take your AI's design aesthetics up a notch!!"), @instagram reel DgVTm-EtGXo ("5 Forensic ML projects"), @chiefaii ("The expensive tools all have free versions")
- **Recurrence:** 2 of 95 in the strong form; "instantly / secret / hidden" phrasing in 6
- **Why it is slop:** superlatives are cheap. "Instantly" and "hidden gem" promise a transformation the post cannot deliver in one scroll, so the reader discounts the whole thing.
- **Human alternative:** name the specific effect ("the grain overlay that makes a flat gradient look printed") and let the reader judge.

### A6. Numbered "Day N" / "Step N" serial with no arc — "Tools You Need to Know (Day 346)"
- **Where found:** @toolfoliooo (Threads, "Best UI component library for Agentic tools — Tools You Need to Know (Day 346)"), @charliehills ("The 18 parts of my Claude Code harness")
- **Recurrence:** 2 of 95
- **Why it is slop:** the serial number is doing the work of a reason to read. Day 346 of anything is a treadmill, not a story — it signals content produced on schedule, not because something was worth saying.
- **Human alternative:** publish when there is something to say; number a series only when the parts build on each other.

### A7. "Won't send you this list" / scarcity framing — "Anthropic won't send you this list"
- **Where found:** @charliehills (Threads, "Anthropic won't send you this list. The 18 parts of my Claude Code harness")
- **Recurrence:** 1 of 95 in this exact form; fake-scarcity phrasing ("before it's gone", "don't miss") in 1 more
- **Why it is slop:** manufactured insider status. The list is public knowledge dressed as a leak; the framing asks the reader to feel chosen instead of informed.
- **Human alternative:** say where the list came from and what you actually tested. "I run this harness daily; here is what it is" beats "they won't send you this".

### A8. Roadmap / "learn in this order" with no trade-off stated
- **Where found:** @aartii.py ("Learn RAG, LLMs, prompting, embeddings, AI agents, fine-tuning, and AI coding tools in the right order"), @her_journal1427 ("My AI Engineer Roadmap: 0. Computer & Programming Basics ↓ 1. Python ↓ 2. Git, GitHub & Linux …"), @instagram reel DgFwEtQiIJH ("7 free videos that teach you AI engineering")
- **Recurrence:** 3 of 95
- **Why it is slop:** a list of topics in an order is not a plan — it never says what to skip, what is hard, or what the reader gives up. It reads as generated because any model can order the same ten nouns.
- **Human alternative:** name the hard part and the skip list. "Skip fine-tuning until you have shipped one RAG app" is a human sentence; a topic list is not.

### A9. Vague authority claim with no receipt — "I spent the past year… $9M in contracted ARR"
- **Where found:** @instagram post DgbHNpzm3OO ("AI engineering in 2027 explained in 5 steps… I spent the past year learning everything in this roadmap and applying it while building real AI systems… to $9M in contracted ARR")
- **Recurrence:** 1 of 95 in this exact form; unverifiable authority claims in 3 more
- **Why it is slop:** a big number with no verifiable anchor (no company, no product, no link) functions as a credential the reader cannot check — and therefore discounts.
- **Human alternative:** link the thing. One verifiable artefact beats any revenue figure.

### A10. "AI tools" listicle where every item is a link and no verdict — "6 free resources to learn AI agents, in this order"
- **Where found:** @instagram reel DgaFawENoD2 (Stanford CS329Z, Anthropic "Building effective agents", Hugging Face Agents Course…), @chiefaii (excalidraw · AFFiNE · vaultwarden · coolify…), @instagram reel DgCE_s_N4gj (Headroom)
- **Recurrence:** 3 of 95
- **Why it is slop:** curation without a verdict is just a search result with better formatting. The reader still has to do all the work the list pretends to have done.
- **Human alternative:** one sentence per item with a verdict — what it is good for, what it is bad at, who should skip it.

---

## B. Visual / design markers (named in Vaibhav's saved anti-slop posts)

These are not counted in the 95-post caption sample — they are visual patterns, and
they are named explicitly in the anti-slop posts Vaibhav saved. Each is corroborated
by at least one of the skill repos read for the design system (noted per marker).

### B1. Generic purple / violet gradient hero
- **Where found:** named in @adrien.ninet (Threads, "f*ck SLOP landing heros — this free claude skill rebuilds it so it actually converts"), @marcelodesignxh ("5 libraries that kill AI slop"), @mazharadesign ("I build websites with AI. They just don't look like it"), @dannystuart ("Designers building hero sections, steal this list"); Taste Skill house rule: "never violet" (SKILL.md §6, Never)
- **Recurrence:** named in 4 saved posts; the single most-cited visual tell in the sample
- **Why it is slop:** it is the default gradient of every AI site generator. A reader who has seen fifty landing pages this year has seen this exact hero fifty times — the colour itself now signals "generated".
- **Human alternative:** a palette with a reason — warm paper + one vermilion (SlopGate's own palette), a colour taken from the product's real material, or a photograph. Taste Skill: deal a palette for the trade, never violet.

### B2. AI-slop subtext boxes — the grey rounded box under the hero with a soft sentence in it
- **Where found:** named in @adrien.ninet (hero rebuild skill, "scores your hero on 10 research backed checks"); Stageshow SKILL.md: "Boxed. A whole window shrunk into a card with even margins: a screenshot pasted in, not a product shot"; Taste Skill: "no second section heading peeking in", one section per screen
- **Recurrence:** named in 2 saved posts; the pattern is the default hero sub-block of AI builders
- **Why it is slop:** it is filler that exists to fill the space under the headline. It says nothing a reader needs, in a box that signals "the generator put something here".
- **Human alternative:** delete the box. If the sentence matters, put it in the body copy at full size. If it doesn't, cut it.

### B3. Sparkle / magic-wand icon as the product's mark, or a letter in a coloured square as the logo
- **Where found:** named in Stageshow SKILL.md (Faults: "Stock AI and made-up logos: sparkles, purple, a letter in a colored square"); @githubprojects (Threads, "A rulebook that stops AI coding agents shipping generic UI and filler copy", osp.fyi/anti-slop)
- **Recurrence:** named in the Stageshow fault list; sparkle icons appear across the saved AI-tool posts
- **Why it is slop:** the sparkle is the visual equivalent of saying "AI" — it describes the tool, not the product. A letter in a square is a logo a generator makes when it has no mark to draw.
- **Human alternative:** a real wordmark in a characterful typeface (SlopGate: Clash Display wordmark + a gate motif drawn once, properly) or a mark that means something about the product.

### B4. Centred everything, one column, hero → three feature cards → testimonial → CTA
- **Where found:** named in @adrien.ninet (hero scoring skill); Taste Skill §2–§3 (one section per screen, equal edges, dealt compositions, never two sections round one picture); @dannystuart (hero list: vanta.supply, godly.website, reactbits.dev, landing.love, tympanus.net/codrops)
- **Recurrence:** the default layout of AI-generated landing pages; named in 2 saved posts
- **Why it is slop:** it is a template wearing a product's name. Nothing on the page could only belong to this product — the same skeleton fits a SaaS, a bakery, and a crypto wallet.
- **Human alternative:** an editorial layout with a reason: numbered sections, hairline rules, a dossier / case-file structure (SlopGate), asymmetry that follows the content.

### B5. Fake numbers and hype stats with no source — "10x faster", "trusted by 10,000+ teams", invented testimonials
- **Where found:** named in @githubprojects (Threads, osp.fyi/anti-slop: "Filters out fake numbers and hype"); Taste Skill §5 checklist: "Invented reviews, quotes, customers or figures" under Never; Vercel Web Interface Guidelines: numerals for counts, one fact one wording
- **Recurrence:** named in 2 saved posts; invented figures are a standing rule in both skills
- **Why it is slop:** a number with no source is a claim the reader cannot check, so the honest reader treats every other number on the page as equally unchecked.
- **Human alternative:** cite the source next to the number, or show the honest placeholder ("adversarial suite: pending") until the number is measured.

### B6. Stock AI copy voice — "seamless", "effortless", "supercharge", "unlock", "in today's fast-paced world", "delve"
- **Where found:** named in Taste Skill `copy-tells.md` / `copy-voice.md` (slop words, stock phrases, copy-residue) and in @githubprojects (osp.fyi/anti-slop rulebook); zero occurrences of the exact filler phrases in the 95-post sample — the saved creators write in their own voice, which is itself the evidence
- **Recurrence:** named in the skill references; 0 of 95 saved captions contain "delve / in today's fast-paced world" — the sample's own authors avoid them
- **Why it is slop:** these words are the model's filler when it has nothing specific to say. A reader who has read AI copy recognises the register in the first sentence.
- **Human alternative:** plain, specific, humanised English with the fact first. SlopGate's voice: short, direct, slightly imperfect, like a person writes.

### B7. Emoji as UI icons, and emoji bullet lists in place of structure
- **Where found:** @her_journal1427 roadmap uses "↓" and emoji bullets; @instagram reel DgXaJtzNp6m; Taste Skill: "Real full-colour icons (a known product's real icon, never a drawn one)"; Phosphor Icons named in @krishnadesign.ui ("Phosphor Icons → phosphoricons.com") and @mazharadesign ("phosphoricons.com — clean UI icons in 6 weights")
- **Recurrence:** emoji bullets in 6 of 95 saved posts
- **Why it is slop:** emoji are decoration pretending to be structure. A real icon set (Phosphor, 6 weights) gives every item the same visual weight and a consistent meaning.
- **Human alternative:** one icon family, one weight, used consistently; bullets are structure (a list, a table, a checklist), not decoration.

### B8. Gradient text on everything, glassmorphism panels, "premium" glow
- **Where found:** named in @mazharadesign ("5 are worth bookmarking: prettysites.io, fontshare.com, phosphoricons.com…"), @dannystuart (reactbits.dev animated text effects); Stageshow: "Flat. Every object the same weight in the same bordered card"; Taste Skill: one effect only, on tech pages, and only where the trade has a technical subject
- **Recurrence:** named in 3 saved posts
- **Why it is slop:** gradient text and glass panels are the two most-copied "premium" effects of 2024–26. Used everywhere, they signal that no decision was made about the page's own material.
- **Human alternative:** one material, used consistently — SlopGate: warm paper, ink, one vermilion, film grain. Effects only where they explain something (the verdict stamp, the pipeline animation).

### B9. "AI-powered" as the headline, with the product unnamed
- **Where found:** @githubprojects (osp.fyi/anti-slop); Taste Skill copy rules: "the h1 names the category and the buyer", "a noun in every heading", "buttons as a verb and an object"
- **Recurrence:** named in 1 saved post; 0 of 95 saved captions lead with "AI-powered"
- **Why it is slop:** "AI-powered" describes how it was built, not what it does or for whom. It is the headline a generator writes when it does not know the user.
- **Human alternative:** name the user and the job. SlopGate's line: "AI writes the bug reports now. Somebody has to check them. This is the checker."

### B10. Identical card grids with identical icons and identical copy rhythm
- **Where found:** Stageshow ("Flat. Every object the same weight in the same bordered card. The eye has nowhere to land"); Taste Skill ("one card style, one radius scale"; "a different picture each section, never one view twice"); @krishnadesign.ui ("Fast building blocks for modern product UI")
- **Recurrence:** named in both skills; the default output of every component library used without a decision
- **Why it is slop:** sameness is the tell. When every card has the same icon, the same two lines and the same button, the reader knows no one chose anything — the grid chose itself.
- **Human alternative:** vary the composition by the content: a wide evidence panel, a narrow receipt card, a full-width pipeline diagram. One card style, but different structures.

---

## C. Design-tool markers (from the saved design posts — what to use instead)

Not slop markers, but the positive pattern library mined from the same saved posts.
The frontend uses these; the diagnosis UI points at them as the fix.

| Resource | What it is | Used for in SlopGate |
|---|---|---|
| fontshare.com | Free fonts with character | Clash Display (display), Satoshi (body), JetBrains Mono (code) — self-hosted woff2 |
| phosphoricons.com | Clean SVG icons in 6 weights | All UI icons via @phosphor-icons/react |
| realtimecolors.com | Palette generator with contrast checking | Paper/ink/vermilion palette, contrast-checked |
| grainient.supply | Grainy gradients, shader tool | Film-grain overlay (SVG turbulence, same principle) |
| horizonx.so | UI kits, textures, shaders, mockups | Layout/pattern reference; dark "evidence room" sections |
| uiarc.dev (Arc UI) | 259 animated React components, shadcn/MCP | Motion patterns for the verdict stamp + pipeline animation |
| uberdesigner.ai | Award-level templates as prompts/projects | Editorial hero structure reference |
| bencho.dev | Interactive React micro-interactions | Press/hover micro-interactions (button press scale, copy feedback) |
| prettysites.io | Design prompts + source files | Hero composition reference |
| prettysites.io/backgrounds | "A fitting room for your website" | Background treatment reference |
| jiro.build | 1,600+ AI-ready design prompts + MCP | Section composition reference |
| landdding.com / header.design / footer.design | Landing-page, header and footer inspiration | Nav + footer structure |
| reactbits.dev | 165+ animated text effects/backgrounds | Split-text hero entrance, animated counters |
| motionsites.ai / 60fps.design | Motion prompts + 60fps design | Motion timing (ease-out, <300ms UI, spring verdict stamp) |
| osp.fyi/anti-slop | Rulebook against AI slop in code | The diagnosis corpus's design half |

---

## D. Corpus status (for the backend)

- **Examples analysed (N): 117 (v1)** — 95 mined posts (45 Threads + 50
  Instagram saved posts, scanned 2 Dec 2026) plus 22 live homepages
  fetched from the Tranco top list by `scripts/build-corpus.py`.
- **Recurring patterns distilled (M): 23 (v1)** — the 20 below (10 copy
  markers A1–A10 + 10 design markers B1–B10) plus 3 added after this list
  was written: `overused-fonts` and `identical-hero` (named in the
  anti-slop sources, K=0 in the mined sample, corroborated by the live
  crawl: 5 and 4 live examples) and `fake-testimonials` (split out of B5,
  which covered both fake numbers and invented testimonials; K=2 mined,
  K=11 after 9 live examples). The backend data file
  (`backend/data/slop-patterns.json`) is the authority for the 23.
- **Verification rule:** a pattern only enters the corpus when it recurs across
  independent examples (K ≥ 2) or is named in a saved anti-slop source AND
  corroborated by a skill repo. Every finding the diagnosis UI shows carries its
  recurrence count ("seen in 13 of 117 analysed examples") so the reader can see the
  proof, not just the claim.
- **What this file is not:** it is not a claim about the whole internet, and it is
  not a billion examples. It is a tight, high-precision pattern library distilled
  from a real, named sample. As the backend analyses more examples, N grows and
  the per-pattern counts update — the UI reads them from the diagnose response,
  never from a hardcoded boast.
- **Next:** grow N with the backend's own crawl (target: up to one million, quality
  over quantity — extract the shared recurring patterns, report the true number
  trained on, lead with pattern-recurrence evidence).
