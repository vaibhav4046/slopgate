# Real sites vs slop sites: what we measured, and what it does not show

Date: 4 Dec 2026. Everything here is re-runnable (commands at the bottom). Raw results are committed next to this file.

## 1. How big is the problem? (research, with sources)

Full write-up with every URL: [`RESEARCH-REAL-VS-SLOP.md`](RESEARCH-REAL-VS-SLOP.md). Short version:

- **">1 million slop websites" is not supported as stated.** Nobody has measured "slop". The closest defensible statements:
  Bolt and Netlify reported more than 1,000,000 AI-built sites on Netlify by 26 Mar 2025 (vendor figure, no counting method);
  Ahrefs found 74.2% of 900,000 new pages (Apr 2025) contained some AI text but only 2.5% were purely AI;
  NewsGuard's strictest hand-verified count of AI content-farm news sites is 3,749 (updated 23 Jun 2026).
  AI-built is not the same as bad, and Google's own spam policy says so. We do not repeat "a million slop sites" anywhere.
- **Published slop "tells"** (purple gradients, default Inter, generic hero copy, uniform card grids) come from practitioner
  blogs, not studies. No peer-reviewed work validates them as a classifier.
- **Respected sites trip the same checks**: Stripe's homepage is built around a gradient, Linear uses Inter, and the baseline
  failure rates of the web are high (WebAIM 2026: 95.9% of home pages have detectable WCAG failures). A hard "fails = slop" rule
  would label about half the web.

## 2. Control experiment: does the page gate separate real products from slop?

We ran the same rendered gate (real browser at 1440/768/390 px) on 30 well-regarded product sites, chosen before the run
(Apple, Stripe, Linear, Vercel, Notion, Figma, Ramp, Cloudflare, GitHub, Anthropic, Perplexity, OpenAI, Supabase, Shopify, Slack,
Datadog, MongoDB, Twilio, HashiCorp, Tailscale, Raycast, Resend, PostHog, Clerk, Airbnb, Spotify, Mozilla, Wikipedia, Hacker News,
Basecamp), and on the 110-site slop sample (roast-list sites + hackathon entries with high marker scores).

| | control (30 respected sites) | slop sample (110 sites) |
|---|---|---|
| **v1 rules**: gate FAIL | **17 of 30 (57%)** | **59 of 109 (54%)** |
| **final rules**: gate FAIL | 5 of 30 (17%) | 18 of 110 (16%) |
| final: PASS / INCONCLUSIVE | 24 / 1 | 91 / 1 |

**The finding that matters: the pass/fail verdict of the page gate does not separate respected sites from the slop sample.**
At v1 it flagged 57% of respected sites; after fixing the false positives it flags 17% of them and 16% of the slop sample.
It is a defect lint (does the page work, is it consistent, is the copy sourced), not an AI-slop classifier, and we do not
describe it as one.

What the 17 control failures were at v1, and what we changed (decisions made after seeing these results, so the control set
is in-sample for them; the rules were changed only where the finding was demonstrably the wrong call):

| v1 finding on respected sites | Change | Why |
|---|---|---|
| `layout-template-fingerprint` as an error (Resend, Shopify, Supabase, Clerk) | now a warning unless `template_blocks=True` | README already says style notes never block; 4 of 30 respected sites reached the tell count |
| `stub-link`: 1 `href="#"` was an error (Slack, Twilio, Ramp, Raycast, Wikipedia, MongoDB) | error from 3 links, warning below | one or two are usually script-driven controls |
| `placeholder-text` matched "Todo" (Linear's feature name) and example.com demo email addresses (Stripe/Clerk demo forms) | TODO/FIXME case-sensitive; demo emails, "coming soon", "placeholder" warn | product words and demo data are not unfinished copy |
| OpenAI: HTTP 403 then `page-crash` (bot block) | new verdict `INCONCLUSIVE` (`site-blocked`) | a blocked load says nothing about the site |
| `asset-mime-mismatch` on Stripe (a tracker URL answered HTML) | error only if the page is also nearly empty | the rule exists to catch apps that ship blank |

Remaining control failures (kept, because the statement each makes is true of the page): Airbnb and Hacker News scroll
sideways at phone width; Basecamp has 44 images that failed to load in our headless browser (we have not checked whether a real
phone loads them); Datadog has 4 dead `#` links; Clerk's page contains "Acme Corp" (a sample organisation in a demo; arguably a
false positive, not changed). One run bug found along the way: a page that navigated mid-evaluation crashed the gate (Airbnb);
it now retries once.

### The marker engine (a different signal), same question

Scored on rendered HTML: control median **10** (range 3 to 35) against the human-nominated roast-list median **15**
(25th to 75th percentile 10 to 19, n=80). **40% of respected sites score at or above the roast-list median.** Separation is weak,
and the calibration file says its own holdout AUC of 0.94 is optimistic (labels are roast-list membership, not "AI-made",
and some markers were mined from those same sites). `docs/CONTROL-MARKER-SCORES.json`.

### What this means for how SlopGate is described

- Claimed, and measured: it finds specific, checkable defects with evidence (a dead link, an unsourced number, a test that asserts
  nothing, a report that cites a function that does not exist), and can rebuild a page without inventing claims.
- Not claimed: that it can tell whether a site is AI-made, or that a score above N means slop.
- A FAIL on a respected product is a statement about one property of one page load, not a verdict on the company.

## 3. Throughput (measured on one core, this machine; `docs/THROUGHPUT.json`)

| Part | Measured |
|---|---|
| marker engine on 11 real home pages (median 603 KB of static HTML) | 5.4 pages/s |
| same engine on 3 KB fixtures | 408 pages/s (not representative of real pages) |
| `code_scan` on `backend/slopgate` | 38 files in 0.3 s |
| `session_audit` on a 485 MB transcript | 87,171 events, 3,681 tool calls, 259 claims in 17 s |

At 5.4 pages/s a million **saved** pages is about 51 core-hours of static analysis. That is arithmetic from the measured rate:
we have not processed anything near a million pages, and fetching and rendering them would take far longer than analysing them.

## Re-run

```
uv run --with-requirements backend/requirements.txt --with playwright python scripts/gate_control.py 3
uv run --with-requirements backend/requirements.txt --with playwright python scripts/gate_slop100.py 3
uv run --with-requirements backend/requirements.txt --with playwright python scripts/control_marker_score.py
uv run --with-requirements backend/requirements.txt python scripts/throughput.py
```

Files: `CONTROL-RESULTS.json` (final), `CONTROL-RESULTS.v1-before-fixes.json`, `CONTROL-RESULTS.v2-mid-fixes.json`,
`SLOP100-BEFORE.json` (final), `SLOP100-BEFORE.v1-prior-rules.json`. Live sites change; expect small differences on a re-run.
