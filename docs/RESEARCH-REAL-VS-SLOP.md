# SlopGate research: prevalence, what real sites do, slop tells, counter-evidence

Researched 2026-12-04. Every figure below was read on the cited page unless marked UNVERIFIED or SECONDARY. Nothing here is invented.

## 1. Prevalence: is ">1 million slop websites" true?

**Verdict: PARTLY SUPPORTED as "sites built with AI tools". UNSUPPORTED as "slop websites". Nobody has measured "slop".**

| Figure | Who / how | Date | URL |
|---|---|---|---|
| **3,749** AI content-farm news sites, 16 languages | NewsGuard, manual review against 4 criteria (AI-generated, no meaningful human review, looks human-run, no AI disclosure) | Last updated 23 Jun 2026 | https://www.newsguardtech.com/special-reports/ai-tracking-center/ |
| **>1,000,000** AI-generated websites built with Bolt and deployed on Netlify in 5 months (Nov 2024 to Mar 2025) | Joint Bolt/Netlify press release. Vendor claim, counting method not given | 26 Mar 2025 | https://www.netlify.com/press/bolt-netlify-1-million-ai-generated-websites.md |
| **70 million projects** built with Lovable, +1.2M/week | Lovable's own blog. "Projects" are created, not necessarily published | 18 Nov 2026 | https://lovable.dev/blog/two-years-of-lovable |
| "over 50 million projects", ~1M new/week | TechCrunch reporting Lovable's claim | 9 Jun 2026 | https://techcrunch.com/2026/06/09/lovable-says-it-has-hit-500m-in-annualized-revenue-with-1-million-new-projects-a-week/ |
| **74.2%** of 900,000 newly created English pages (1 per domain) contained some AI content; only **2.5%** "pure AI", 25.8% "pure human", ~71.7% mixed | Ahrefs, own detector "bot_or_not". Ahrefs says no detector is perfect | Study 19 May 2025 (pages from Apr 2025) | https://ahrefs.com/blog/what-percentage-of-new-content-is-ai-generated |
| AI-generated articles first outnumbered human ones in Nov 2024, then roughly flat (~39% about a year after ChatGPT). Sample: 43,000 Common Crawl URLs; Surfer detector; 4.2% false positive, 0.6% false negative (GPT-4o only). Page says it is **superseded** by a newer study (data to Q1 2026, 3 detectors, AI share 3.3 points lower) | Graphite | 14 Oct 2025 | https://graphite.io/five-percent/more-articles-are-now-created-by-ai-than-humans |
| 837 of 49,345 monitored sites (1.7%) deindexed after Google's March 2024 scaled-content-abuse policy | Ian Nuttall's sample, via SEJ/ppc.land. SECONDARY. Google publishes no total | 2024 | https://ppc.land/scaled-content-abuse/ |

Other things I checked:
- **v0:** no reliable count of deployed sites. "100M apps generated" is a Vercel marketing claim, UNVERIFIED. Source list: https://www.saastr.com/saastr-ai-app-of-the-week-v0-by-vercel-the-vibe-coding-tool-that-4-million-people-use-to-ship-real-software-not-just-demos
- **Lovable live sites:** Wappalyzer lists ~52,000 live Lovable sites (https://www.wappalyzer.com/technologies/page-builders/lovable/). Undated and a crawl sample, so SECONDARY. It is a floor, not a total.
- **Cloudflare:** I found no Cloudflare report counting AI-generated or low-quality sites. Its reports cover AI crawler traffic only.
- **Vendor scan data** (118,775 scans: Lovable 307, Bolt 9, v0 6) is an AI-website-detector vendor's own sample, not prevalence: https://www.indiehackers.com/product/ai-website-detector

**Closest defensible statement:**
> "Over a million sites have been built with AI site builders (Bolt and Netlify alone reported more than 1M by March 2025, a vendor figure), and roughly half of new web articles are AI-generated (Graphite, 2025). The strictest, hand-verified count of unlabelled AI content-farm news sites is about 3,700 (NewsGuard, June 2026)."

Do not say "1M+ slop websites". AI-built is not slop, and no study measures slop. Also do not turn Ahrefs' 74% into a site count: it is a share of new pages, and 71.7% were mixed human/AI.

## 2. Measurable traits of respected product sites (script-checkable)

| Trait | Evidence (1 URL each) | What it supports |
|---|---|---|
| Core Web Vitals thresholds: LCP <= 2.5s, INP <= 200ms, CLS <= 0.1 at p75 | https://web.dev/articles/vitals | The standard to test against |
| Perf work has measurable business value: Vodafone 31% better LCP (8.3s to 5.7s) gave +8% sales (A/B, 17 Mar 2021) | https://web.dev/case-studies/vodafone | Fixes: SSR critical HTML, resized hero image, lazy images |
| Page-weight discipline: Notion marketing site Lighthouse ~50 to 97; initial JS 9.1MB to 847KB; page 12.5MB to 3.1MB (11 Aug 2021) | https://www.notion.com/blog/migrating-notion-marketing-to-next-js | Lighthouse and JS/page-weight budgets |
| Layout stability: Notion marketing "averages 0.09 or better" CLS (Vercel customer story; SECONDARY) | https://vercel.com/blog/how-notion-powers-rapid-and-performant-experimentation | CLS check |
| Cheap animations and reduced motion: Stripe animates `transform`/`opacity` only, most animations under 500ms, `prefers-reduced-motion` disables decorative motion (19 Jun 2017) | https://stripe.com/en-br/blog/connect-front-end-experience | Static check for motion properties and the reduced-motion media query |
| Deliberate typography and tokens: Linear uses Inter Display for headings and Inter for body; themes built from 3 inputs (base, accent, contrast) instead of 98 variables, in LCH (28 Mar 2024) | https://linear.app/blog/how-we-redesigned-the-linear-ui | CSS custom-property token systems, a deliberate type pairing |
| Open design tokens: GitHub Primer ships `@primer/primitives` | https://github.com/primer/primitives | Presence of a token layer |
| Contrast as a hard rule: Primer requires WCAG AA, 4.5:1 normal text, 3:1 large text and UI icons/borders | https://primer.style/foundations/color/accessibility | Contrast ratio check |
| Proprietary or distinctive type: Vercel ships its own open-source Geist family | https://vercel.com/font/geist | Custom font, not a default stack |
| Public status page with component list and incident history | https://www.githubstatus.com/ | Existence of status/changelog (see caveat) |
| Public changelog | https://linear.app/changelog/2024-03-20-new-linear-ui | Existence check |

**Gaps (be honest in the pitch):**
- I found no engineering write-up for Apple, Perplexity, Ramp, Figma, Cloudflare or Anthropic on measurable front-end traits. My Perplexity/Ramp search returned nothing relevant.
- For "real product UI instead of stock art" and "attributable customer proof", I found no published write-up. These are design conventions you can observe on the live sites, not documented practices. Treat them as hypotheses.
- Status pages and changelogs are verified as existing on those sites. No write-up says they signal quality.

## 3. Published slop "tells" (recurring)

Most sources are practitioner blogs. I found no systematic study measuring how common these tells are. I did not find a source that proves the Tailwind-indigo origin story (the dev.to author gives no measurements; the Adam Wathan tweet claim is UNVERIFIED).

1. **Purple/indigo-to-blue gradients**, often on hero and CTA: https://dev.to/alanwest/why-every-ai-built-website-looks-the-same-blame-tailwinds-indigo-500-3h2p
2. **Default typography (Inter plus system fallback)**, "nobody made a decision": https://world.hey.com/kostac/spot-the-slop-a-ui-designer-s-guide-to-fixing-ai-defaults-4c448c9c (23 Jul 2026)
3. **Generic headline copy** ("Build the future of work"): same Canatselis post
4. **Uniform layout** (same padding, radius, card height everywhere), centred hero plus three-column icon card grid: same post, plus the dev.to post above
5. **Gradient text, rounded ~0.5rem corners, low-opacity shadows, light-grey backgrounds:** dev.to post above
6. **Missing empty/loading/error states and identical fade-in motion:** Canatselis post
7. **Incomplete OpenGraph metadata, missing alt text, default favicons** on vibe-coded sites. Author's sample was 100 sites from builder showcases and Twitter, chosen non-randomly, no counts given (6 Aug 2025): https://dev.to/kaplich/i-analyzed-100-vibe-coded-websites-and-found-these-common-mistakes-5275
8. **Design homogenisation:** academic, qualitative only (no quantitative measurement). Shin et al., "Interrogating Design Homogenization in Web Vibe Coding", arXiv:2603.13036, 13 Mar 2026: https://arxiv.org/abs/2603.13036
9. Fake testimonials: I found no credible source with measurements for this tell. UNVERIFIED as a documented slop marker.

## 4. What contradicts or weakens the approach

- **Big sites trip the same checks.**
  - Stripe's homepage is built around an animated WebGL gradient (reverse-engineered by third parties, not an official Stripe post; https://www.bram.us/2021/10/13/how-to-create-the-stripe-website-gradient-effect). "Has a gradient" is not a slop signal on its own.
  - Linear uses Inter, a "tell" above, and its dark-glow look is copied across SaaS ("the Linear effect", opinion pieces such as https://rectangle.substack.com/p/the-linear-effect). An Ask HN thread claims LLMs default to this style in Lovable, Bolt and v0 (https://hn.svelte.dev/item/46179202). Opinion only.
  - Notion's marketing site scored about 50/100 Lighthouse before its 2021 rebuild, so a respected brand has failed performance checks (source in section 2).
- **Baseline failure rates are high, so absolute thresholds would flag most of the web.**
  - WebAIM Million 2026: 95.9% of 1,000,000 home pages have detectable WCAG 2 failures; 83.9% have low-contrast text; 53.1% miss alt text; 56.1 errors per page on average (Feb 2026 data): https://webaim.org/projects/million/
  - HTTP Archive Web Almanac 2025: only 48% of mobile and 56% of desktop origins pass Core Web Vitals; even the top 1,000 sites pass only 51% mobile / 59% desktop (July 2025 data): https://almanac.httparchive.org/en/2025/performance
  - Implication: a hard "fails CWV/contrast, so slop" rule would label about half the web. Score relative to a baseline instead, or use these as fix suggestions rather than slop verdicts.
- **Inter base rate is low.** Inter appears on only ~1.4-1.5% of pages (Web Almanac 2025 fonts chapter: https://almanac.httparchive.org/en/2025/fonts), so it discriminates, but Linear-style quality products use it too. Weight it as weak evidence.
- **AI detectors have a record of failure.**
  - OpenAI shut its text classifier in July 2023 for "low rate of accuracy" (about 26% detection, ~9% false positives, per a secondary report): https://techcrunch.com/2023/07/25/openai-scuttles-ai-written-text-detector-over-low-rate-of-accuracy
  - Ahrefs and Graphite both state their own detectors are imperfect (Graphite: 4.2% false positive on pre-ChatGPT human articles).
  - The IMC '25 paper on LLM-dominant websites says state-of-the-art text detectors are unreliable on web content (arXiv:2507.13933, https://arxiv.org/abs/2507.13933). It reports 100% accuracy on small test sets (120 sites), which is too small to trust.
- **Design-slop scorers admit false positives:** a SlopCop review says disciplined human designers using strict systems can score high (SECONDARY: https://aiindigo.com/blog/is-your-design-authentic-a-deep-dive-into-slopcop-in-2026). The Slopdar maker says it was never meant to answer "was AI used?" (https://www.indiehackers.com/product/slopdar). Text-detector witch-hunt coverage: https://404media.co/substackers-say-new-ai-detection-tool-is-a-witch-hunt.
- **Google's stance:** AI use is not itself spam; the test is whether the primary purpose is ranking manipulation (https://developers.google.com/search/blog/2024/03/core-update-spam-policies). So "AI-made" is not the same as "bad", which supports scoring quality and proof, not authorship.
- I did not find any peer-reviewed study validating design "tells" as a classifier. Frame SlopGate as a lint with explainable, fixable findings, not a verdict on whether AI made the site.
