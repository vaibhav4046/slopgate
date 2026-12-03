# Remediation — from slop to premium

**Measured demo:** the sloppy fixture in `backend/tests/test_slop.py`
(`REMEDIATE_HTML`) scores **34/100, "reads as slop", 9 markers** before
remediation and **15/100, "some slop markers", 4 markers** after — 6
automated markers removed, 0 skipped. The 4 remaining markers need a
human (see below). Reproduce it with:

```bash
backend/.venv/bin/python scripts/remediate.py <page.html> [--out fixed.html]
```

## The honest limit

Automated remediation removes slop; it does not create premium.
Removing a chatbot leftover, a fake testimonial or a bait line gets a
page from slop to **clean**. Premium needs the human steps in the
guidance column: real numbers with units and sources, real product
imagery, a palette and typeface chosen from the product itself, and
copy rewritten plainly by someone who knows what the product does.
SlopGate never invents replacement copy, numbers or imagery — removal
only. A page that still needs a human says so in the API response
(`still_needs_human`), instead of pretending it is fixed.

## Marker map — root cause and fix for all 32 markers

| Marker | Root cause | Fix | Kind |
|---|---|---|---|
| **chatbot-leftover** (w3) | AI-generated draft published without a human read — the chatbot's own refusal text shipped. | Remove the leftover chatbot lines (they should not be there at all). | automated |
| **comment-bait-cta** (w3) | Value held hostage behind an engagement transaction — the author optimized for comments, not for helping the reader. | Remove the bait line; put the link, list or file in the page itself. | automated |
| **emoji-bullets** (w3) | Emojis used as UI icons in place of structure. | Strip the leading emojis and keep the text; use real structure instead. | automated |
| **emoji-opener** (w2) | An emoji used as a substitute for a real opening line. | Strip the leading emoji; the opening line must stand on its own. | automated |
| **engagement-bait-closer** (w2) | Closing lines written for the algorithm (saves/follows), not for the reader. | Remove the bait line; end with a real next step. | automated |
| **placeholder-testimonial** (w3) | Testimonials needed for the template, so placeholder names were filled in. | Remove the fake testimonial lines, then get real customers to quote. | automated |
| **ai-powered-headline** (w2) | 'AI-powered' used as the headline because the product itself is unnamed. | Name the user and the job. | guidance |
| **ai-subtext-boxes** (w2) | A soft grey subtext box under the hero carrying a generic AI sentence. | Delete it, or replace it with one concrete fact: what it does, for whom, by when. | guidance |
| **catch-all-persona** (w2) | A persona slot left generic ('your platform', 'your use case') because the actual user was never named. | Fewer, real personas — or none. A grid with two honest entries beats a grid of three where the third is 'everyone'. | guidance |
| **centred-template** (w2) | The whole page built from the one-column centred template: hero, cards, testimonial, CTA. | An editorial layout with a reason: numbered sections, hairline rules, asymmetry that follows the content. | guidance |
| **day-serial** (w1) | A numbered serial with no arc — content scheduled, not written. | Publish when there is something to say; number a series only when the parts build on each other. | guidance |
| **delve-emdash-copy** (w3) | AI-draft copy published unedited — stock phrases and em-dash chains left in. | Short, direct sentences in the founder's own words. Say what the product does, in plain verbs. | guidance |
| **fake-testimonials** (w3) | No real customers to quote, so testimonials were invented or templated. | One real customer, full name and company, with a specific result and a link. Or no testimonials until they exist. | guidance |
| **gradient-blobs** (w2) | Glassmorphism/gradient blobs used as decoration because the page has no real visual. | Real product imagery, or honest whitespace. Decoration should come from the product, not a blur filter. | guidance |
| **hype-superlative** (w2) | Superlatives used to create excitement the product cannot back up. | Name the specific effect and let the reader judge. | guidance |
| **identical-card-grids** (w2) | Feature cards generated from the same template with identical rhythm. | Vary the composition by the content: a wide evidence panel, a narrow receipt card, a full-width diagram. | guidance |
| **identical-hero** (w3) | The template hero (badge + centred headline + two generic CTAs) used unchanged. | Lead with the product itself — a screenshot, a live demo, a real number — instead of a headline about it. | guidance |
| **link-listicle** (w2) | A list of links with no verdict — curation without judgment. | One sentence per item with a verdict — what it is good for, what it is bad at, who should skip it. | guidance |
| **listicle-hook** (w2) | A round-number hook promising a list, with no substance behind it. | Lead with the one item that is actually surprising, and say why. | guidance |
| **no-product-shown** (w2) | No product imagery exists because the product was never screenshotted or demoed. | A screenshot or recording of the actual product, even if it is ugly. Real beats pretty. | guidance |
| **overused-fonts** (w2) | The default AI font stack used because no typeface was ever chosen. | One distinctive display face (e.g. from Fontshare) paired with a readable text face, chosen for the product's character. | guidance |
| **purple-gradient** (w3) | The default AI gradient (violet/purple) used because no brand colour was ever chosen. | A colour chosen from the product itself — a real photo, a brand colour with a reason, or plain neutrals with one deliberate accent. | guidance |
| **roadmap-no-tradeoff** (w1) | A learning path with no trade-off stated — every option presented as equally good. | Name the hard part and the skip list. | guidance |
| **scarcity-framing** (w2) | Artificial scarcity used to push action ('won't send you this list'). | Say where the list came from and what you actually tested. | guidance |
| **self-contradicting-copy** (w2) | Copy assembled from multiple AI passes with no one checking the numbers agree. | One set of numbers, used consistently. If a claim is made in the hero, the body proves it instead of contradicting it. | guidance |
| **seo-scaffolded-page** (w2) | Pages generated for search terms (Maker/Generator/Tool variants) with no real content behind them. | Pages that answer one real question each, with distinct content per page. SEO follows from usefulness; it is not the structure. | guidance |
| **sparkle-logo** (w2) | A sparkle/magic-wand icon used as the product's mark because no real logo exists. | A real wordmark in a characterful typeface, or a mark that means something about the product. | guidance |
| **triple-slogan-headings** (w1) | Three slogan headings generated to fill space, saying the same thing three ways. | Headings that say what the section contains: the feature, the number, the outcome. One slogan on the page is plenty. | guidance |
| **unitless-stats** (w2) | Stats written to look big, with no unit, timeframe or source. | One measured number with its unit and method ('median 4.2s per report, measured on 312 runs, Dec 2026') or no number at all. | guidance |
| **unresolved-sentence** (w1) | A heading generated and never finished — the sentence stops mid-thought. | Short, direct sentences in the founder's own words. Read the page aloud once before shipping. | guidance |
| **vague-authority** (w2) | An authority claim with no receipt — experience asserted, never shown. | Link the thing. One verifiable artefact beats any revenue figure. | guidance |
| **vague-stats** (w2) | Numbers invented or rounded to look impressive, with no source. | One measured number with its method ('median 4.2s per report, measured on 312 runs, Dec 2026') or none at all. | guidance |

Automated: 6 markers. Guidance (needs a human): 26 markers.

## API

`POST /api/v1/remediate` with `{"html": "..."}` returns the
remediated HTML, before/after diagnose summaries, the change list,
skipped items (with reasons), and `still_needs_human`. The diagnose
endpoint (`POST /api/v1/diagnose`) already carries `root_cause` and
`remediation` on every finding, so the dashboard can show the fix
next to each marker without a second call.

## What the Fixer does for code (not pages)

The code-side Fixer is separate: for a CONFIRMED bug report it drafts
a minimal patch plus a regression test and runs the suite (measured:
py divide cases — guard raising ValueError, 7 tests pass). For a
TypeError crash it declines outright ("no safe mechanical repair
applies — needs a human fix") rather than inventing a patch. Same
rule on both sides: automate only what is safe; say plainly what
needs a human.
