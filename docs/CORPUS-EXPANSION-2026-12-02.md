# Slop Corpus Expansion — 2 Dec 2026

True counts only. Nothing in this report is inflated, and nothing is
claimed that was not actually looked at.

## Headline numbers

- **Sites/pages examined: 29** (distinct)
- **Patterns distilled: 9** (all new — none duplicates the 23 signatures in
  `backend/data/slop-patterns.json` v1)
- **Distillation floor: K >= 2** (a marker must recur in at least 2 distinct
  sites, same rule as v1)
- **Output:** `backend/data/slop-patterns-v2.json` (new file; v1 untouched)

## Method

Three tiers of evidence, stated separately because they are not equally
strong:

1. **First-hand fetches (5 pages).** Fetched and read in full on
   2 Dec 2026 with the page-text reader:
   - `https://graph-maker.ai/` (homepage)
   - `https://yomio.app/` (homepage)
   - `https://backrun.co/` (homepage)
   - `https://www.rankspot.ai/` (homepage)
   - `https://www.medicaloutline.com/faq/can-lemon-cure-skin-allergy/`
     (article page, published 2023-04-24)
2. **Exhibit entries read (25 sites).** The shitfa.st archive
   (`https://shitfa.st/archive?sort=worst`) is a curated archive of
   AI-generated landing pages; each exhibit entry quotes the live page's
   copy verbatim and shows a hero screenshot. Exhibits read: 81
   graph-maker.ai, 77 anonisor.com, 97 rankspot.ai, 18 yomio.app, 63
   alliai.com, 34 customgpt.ai, 60 vibeotter.com, 74 wysera.ai, 18
   loova.ai, 22 latenode.com, 08 backrun.co, 15 postel.app, 70
   chartsignal.io, 66 aiclonevoicefree.com, 39 meet-lea.com, 75
   fluenta.space, 07 lin-k.to, 45 coursebox.ai, 62 newsletrix.com, 92
   tiun.io, 04 usevelo.ai, 99 openclawdir.com, 46 codeagent-mobile.com,
   71 outrank.so, 24 postsyncer.com. Four of these (graph-maker.ai,
   yomio.app, backrun.co, rankspot.ai) were also fetched first-hand,
   so they are counted once. The archive's
   self-roast entry (Exh 11, shitfa.st itself) was **excluded** — it is
   the archive roasting itself, not an independent slop site.
3. **Documented in reporting (3 sites).** AI content-farm sites whose
   pages I did not fetch, but whose exact page text is quoted verbatim in
   reputable reporting:
   - CountyLocalNews.com — chatbot refusal quoted by Mediastreet
     (`https://mediastreet.ie/tag/ai-generated-text/`), on NewsGuard
     findings.
   - AlaskaCommons.com — "As an AI language model, I cannot predict
     whether or not John Wick 4..." quoted by MIT Technology Review
     (via nsaneforums).
   - World-Today-News.com — headline "Sorry, I am an AI language model
     and I cannot rewrite the given title..." quoted in the same MIT
     Technology Review report.

Total distinct sites: 25 + 1 (MedicalOutline, not in the exhibits) + 3 = **29**.

Background reading that shaped the search but contributed no patterns
on its own: NewsGuard's AI content-farm tracking (3,749 sites by
Oct 2026, per AIServicesCompanies' summary of NewsGuard data);
Gizmodo, 27 Jun 2023, "Junk News Sites Are Abusing Ad Systems With
AI-Generated Content" (World-Today-News.com: 1,200+ articles/day;
MedicalOutline.com's "Can lemon cure skin allergy?" article opening
"As an AI language model..."; 217 junk news sites, 141 brands' ads on
55 of them); the Scult Tools programmatic-SEO analysis (template-with-
variable-substitution, e.g. ~42,000 near-identical law-firm city pages
losing 96% of traffic; Zapier's 50,000+ integration pages as the honest
counter-example).

## Patterns distilled (9)

| # | Pattern | K (of 29) | Weight | Precision |
|---|---------|-----------|--------|-----------|
| 1 | `chatbot-leftover` — chatbot refusal published as content | 4 | 3 | Very high |
| 2 | `self-contradicting-copy` — two claims on one page that disagree | 8 | 2 | High |
| 3 | `unitless-stats` — numbers with no unit, referent, or source | 5 | 2 | High (bare numbers); medium (vague units) |
| 4 | `no-product-shown` — no screenshot of the product anywhere | 5 | 2 | High (live product); lower (pre-launch) |
| 5 | `placeholder-testimonial` — "Sarah Doe" / "Tali Tester" / admitted AI testimonials | 2 | 3 | Very high |
| 6 | `unresolved-sentence` — sentence stops mid-thought / pronoun collapse | 3 | 1 | Medium — supporting only |
| 7 | `catch-all-persona` — "Others" / "Your Platform" as a persona | 2 | 2 | Medium-high (persona grids only) |
| 8 | `triple-slogan-headings` — three-beat slogan headings, repeated | 2 | 1 | Low — supporting only |
| 9 | `seo-scaffolded-page` — structure serves search, not readers | 3 | 2 | Medium-high |

Full definitions, markers, examples with sources, and precision notes:
`backend/data/slop-patterns-v2.json`.

Each pattern lists `markers` (detectable signals), `example_sites`,
`example_urls` (only URLs actually fetched or linked verbatim — for
reporting-documented sites the reporting article is cited in
`provenance` instead), and a `precision_note` stating when it fires
and when it should not.

## What did NOT make the cut (observed once, K=1)

Deliberately not distilled — a tight high-precision library beats a big
noisy one. Candidates for a future round if a second instance turns up:

- **Duplicated content inside one page** — openclawdir.com: two top
  skills share a copy-pasted description; all six featured plugins have
  exactly 372,333 stars.
- **"Coming Soon" on a core feature** — anonisor.com: third core feature
  carries a Coming Soon badge.
- **Fake beta scarcity** — meet-lea.com: "Only 20 people will be
  selected for the closed beta", phone number demanded on signup.
  (Overlaps v1 `scarcity-framing`.)
- **Denial as proof** — fluenta.space: "Not AI slop. Real market
  signals." followed by a 6-LLM, 60+ step pipeline. (Counted under
  `self-contradicting-copy` for the fluenta instance.)
- **Outsourced explanation** — usevelo.ai: the final CTA is "Request an
  AI summary of Velo" with ChatGPT/Claude/Gemini icons.
- **Invented author byline** — AlaskaCommons.com: writer "Chelsea
  Waller", "dedicated journalist with a passion for uncovering the
  truth" (MIT Technology Review).
- **Ad-stuffed made-for-advertising pages** — Gizmodo documents "more
  than a dozen Google AdSense widgets" on farm pages. Not a pattern
  here: ad counts cannot be verified from a text fetch.

## Caveats — read before reusing these numbers

- **Pages change.** Three homepages had changed between their shitfa.st
  roast and my first-hand fetch on 2 Dec 2026:
  - yomio.app: "Join 10,000+ smart shoppers" is now "Join 5,000+ smart
    shoppers"; the "Sarah Doe" / "Tali Tester" testimonials no longer
    appear in the fetched text. The roast evidence stands as documented
    at roast time.
  - backrun.co: homepage is now a "quiet automation" studio page; the
    "Freelancers, Agencies, Others" persona grid was on the HTML
    Publisher product page as documented in the roast.
  - rankspot.ai: hero is now "AI answers draw on many sources. Get
    named in more of them." (was "Get customers from Google &
    Gemini"); "Trusted by 50+ founders" no longer appears in the
    fetched text. The live fetch still supports the
    `seo-scaffolded-page` pattern (the product writes and publishes SEO
    articles and drafts forum replies "to post as yourself").
  Pattern evidence is therefore cited to its source (roast vs live
  fetch) in the JSON's `provenance` field.
- **Secondary evidence.** 25 of the 29 sites were analysed via shitfa.st
  exhibit entries (quoted copy + hero screenshots), not by fetching the
  live page. That is genuine evidence about real pages, but it is one
  step removed; the 5 first-hand fetches anchor it.
- **Reporting evidence.** The 3 content-farm sites in tier 3 rest on
  NewsGuard/MIT Technology Review reporting, not on my own fetch. The
  one farm article I did fetch first-hand (MedicalOutline) matched the
  reporting exactly, including the opening line.
- **N is 29, not thousands.** The v1 corpus (117 analysed / 23
  distilled) is larger. v2's value is that every pattern is new and
  every example is a real page that was actually looked at. Do not add
  v1 and v2 counts together without saying so: they overlap in method
  but were built from different samples on the same day.
- **No pattern here proves a page is AI-generated.** These are slop
  markers — signs the page reads as generated and unreviewed. The
  `chatbot-leftover` and `placeholder-testimonial` patterns come
  closest to proof; the weight-1 patterns (`unresolved-sentence`,
  `triple-slogan-headings`) are supporting evidence only and must never
  decide a verdict alone.

## Relationship to v1

v2 adds 9 patterns to v1's 23. Two v2 patterns refine v1 patterns
without duplicating them: `unitless-stats` refines `vague-stats`
(numbers with no referent vs unverifiable claims); `placeholder-
testimonial` refines `fake-testimonials` (placeholder/test identities
vs generic praise). `no-product-shown` is distinct from the Python
detector `stock-hero` (absence of any product image vs a stock photo
in the hero). The Python SlopGate for Zyrelyx (Sun 6 Dec) loads v1
from `slop-patterns.json`; v2 is a separate file so the Day 1 build is
not disturbed — merging v2 into the diagnosis path is a follow-up
after Zyrelyx, not part of this expansion.
