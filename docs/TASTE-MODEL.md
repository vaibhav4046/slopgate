# Taste model: what it is, how it was trained, how well it works

Date: 5 Dec 2026. Model `taste-lr-1.20261205`. Every number below is copied from `backend/data/taste/model.json`,
which the training script writes; re-run commands are at the bottom.

**Retrained 5 Dec 2026.** Two bugs in the rule-based detector `slopgate/slop.py`, whose markers are model features,
were fixed, and the dataset and model were regenerated. The `link-listicle` marker no longer counts links inside
nav, header and footer, because ordinary landing pages tripped it. The `fake-testimonials` marker no longer matches
"5.0" inside SVG path data, only in visible text. Pages, split and λ are unchanged. Held-out AUC went from 0.826 to
0.830, accuracy from 0.745 to 0.702, and the baseline AUC from 0.626 to 0.613.

## What it is, in one paragraph

A logistic regression with an L2 penalty, trained on **196 labelled home pages** (149 train, 47 held out): 75 pages
that people publicly roasted as AI-generated slop, and 121 home pages of well-known product companies. It reads
**60 numbers computed from static HTML** (copy statistics, the existing slop markers, simple markup and CSS counts) and
outputs `p_slop`, the probability that a page belongs with the roasted set rather than the product set. It measures
**resemblance to two labelled groups of pages**. It does not judge beauty, creativity or quality, it cannot tell whether
a page was made with AI, and a low score is not a verdict on a company.

## Labels (the labelling rule)

| Label | Source | Rule | Pages fetched / used |
|---|---|---|---|
| slop | `backend/data/crawl-545-sites.csv`, set `shitfa-roasted` | site was nominated by people to the shitfa.st public roast list of AI-generated landing pages; HTTP 200 in the crawl; `shitfa.st` itself excluded (it is the archive, not an exhibit) | 79 / 75 |
| crafted | `docs/CONTROL-RESULTS.json` (30 sites) + 108 extra names in `scripts/taste_collect.py` | home page of a widely known product company, picked **by name, before any page was fetched or scored** | 138 / 121 |

Not used as labels, and why:

- `devpost-winner` and `devpost-other` are hackathon entries. Being a hackathon entry makes a page neither slop nor
  crafted, so neither set supports a label.
- The devpost rows in `SLOP100-BEFORE.json` and `SLOP60-RESULTS.json` were **selected by highest legacy `slop_score`**.
  Labelling them slop would let the baseline define the label (circular), so they are excluded.
- The 12 fictional pages (`examples/slop-to-premium/before`) are about 3.7 KB each and are near-identical templates.
  They are scored as a separate sanity check and never trained or tested on: all 12 get `p_slop` of 0.997 or 0.998.

Label noise is real. Roast-list membership is a human nomination, and some roasted sites are established companies
(brevo.com, mailerlite.com, taplio.com). The crafted list is our pick of "respected", not a measured quality judgment.

## Data collection

- `scripts/taste_collect.py fetch` checks `robots.txt`, then sends one GET per home page (10 s timeout, a normal
  desktop-browser User-Agent with no personal data, at least 1 s between all requests, redirects followed). No login,
  and only the home page.
- Raw HTML stays in a local cache outside the repo. The repo keeps only derived features, URL, label, source set,
  fetch date, split and the baseline score (`backend/data/taste/dataset.json`). No third-party HTML is redistributed.
- Dropped 21 of 217: 16 pages whose static HTML has under 80 words (client-rendered shells: airbnb, perplexity,
  spotify, canva, duolingo, ouraring, whoop, allbirds, lego, nintendo, ghostty, medium, and 4 roasted sites), plus 5
  where robots.txt or the server refused (tldraw: robots disallow; gusto, tesla, warbyparker: robots.txt 403;
  aesop: HTTP 403).
- Split: within each source set (crafted-control30, crafted-extended, slop-roasted), rows are ordered by a hash of the
  URL and every 4th is held out. One row per host, and no URL appears in both splits (a test checks this).
- The model never sees the URL, domain, hosting provider, analytics ids or builder badges. It sees only the features
  below.

## Features (`backend/slopgate/taste/features.py`, pure and deterministic)

The HTML is first reduced: script bodies, inline-SVG internals, comments and base64 data URIs are blanked. The same
reduction runs at training time and at runtime. Then:

- **Existing slop markers**: one 0/1 feature per `slopgate.slop.detect_markers` marker (38), plus their count
  `n_markers`. Eight markers never fired on the training pages and were dropped as constant.
- **Copy**: log word count, sentence length mean and spread, Flesch reading ease, and rates per 100 words of
  buzzwords (the gate's `BUZZ` list), stock AI phrases (`slop._AI_PHRASES`), superlatives, generic CTAs, template
  phrases ("everything you need", "no credit card required", "how it works" and similar), exclamation marks, emoji
  and em dashes. Also the unique-trigram ratio and the type/token ratio of the first 500 words.
- **Markup and CSS**: distinct font families, whether the most-used family is one of the gate's overused fonts, the
  violet-gradient pattern (`slop._GRADIENT_RE` or Tailwind purple/violet/indigo gradient classes), distinct colours,
  text-to-markup ratio, H1 count, heading count, skipped heading levels, image count, alt-text coverage, inline SVG
  count, links per 100 words, and the presence of meta description, og:image and `lang`.

## Model and training (`scripts/taste_train.py`)

- Features are standardised with the training mean and standard deviation, and z is clipped to ±5. The runtime does
  the same.
- Balanced class weights. Newton's method on mean weighted log-loss plus λ/2·‖w‖² (the bias is not penalised).
- λ is chosen by 5-fold cross-validated **log-loss** on the training split only, with folds stratified by source set.
  Grid: 0.003 to 10, chosen λ = 0.1. Choosing by CV AUC alone picks the edge of the grid (λ = 10 on the current
  data) and squeezes every probability toward 0.5.
- Cross-check: scikit-learn's `LogisticRegression` on the same objective agrees to within 2e-7 on every weight and
  gives the same held-out AUC (0.8295). scikit-learn is used only in the training script; the runtime is pure Python.

## Results

### Cross-validation (training split, 5 folds, λ = 0.1)

| accuracy | precision (slop) | recall (slop) | ROC-AUC | log-loss |
|---|---|---|---|---|
| 0.730 ± 0.066 | 0.653 ± 0.107 | 0.685 ± 0.036 | 0.840 ± 0.040 | 0.492 ± 0.058 |

### Held-out test (47 pages: 18 slop, 29 crafted), threshold p_slop ≥ 0.5

| | model | baseline: band rule | baseline: score ≥ 7 |
|---|---|---|---|
| accuracy | **0.702** | 0.617 | 0.596 |
| precision (slop) | **0.600** | 0.500 | 0.484 |
| recall (slop) | 0.667 | 0.056 | **0.833** |
| ROC-AUC | **0.830** (95% CI 0.68 to 0.94) | 0.613 (95% CI 0.44 to 0.77), the AUC of `slop_score` itself | same score |
| confusion (slop→slop, slop→crafted, crafted→slop, crafted→crafted) | 12, 6, 8, 21 | 1, 17, 1, 28 | 15, 3, 16, 13 |

- **Baseline**: the existing rule-based `diagnose_html` slop score, computed on the same static HTML and the same
  split. "Band rule" is its documented reading: band "reads as slop" or "heavy slop" means slop. "Score ≥ 10" is the
  threshold with the best balanced accuracy on the training split (now 7, was 10 before the detector fix).
- **Did training help?** Probably, but this test set is too small to be sure. The paired bootstrap (2,000 resamples
  within each class) puts model AUC minus baseline AUC at **+0.22, 95% CI −0.01 to +0.42**, and the model is better
  in 97% of resamples. The interval still includes zero, only just.
- **Calibration** (held out): Brier 0.165, log-loss 0.495.

  | p_slop bin | n | mean p_slop | observed slop rate |
  |---|---|---|---|
  | 0.0–0.2 | 7 | 0.11 | 0.00 |
  | 0.2–0.4 | 17 | 0.30 | 0.24 |
  | 0.4–0.6 | 9 | 0.51 | 0.22 |
  | 0.6–0.8 | 9 | 0.65 | 0.78 |
  | 0.8–1.0 | 5 | 0.90 | 1.00 |

  These bins hold 5 to 17 pages each, so treat the table as rough.
- **Per source set** (held-out accuracy): crafted-control30 0.83 (n=6), crafted-extended 0.70 (n=23),
  slop-roasted 0.67 (n=18).

### What the model leans on

The 10 largest weights (standardised units; + pushes toward slop):

| feature | weight |
|---|---|
| template_phrase_per100w | +0.36 |
| flesch (easier-to-read copy) | +0.35 |
| emdash_per100w | +0.33 |
| unique_trigram_ratio | +0.29 |
| emoji_per100w | +0.25 |
| m:cookie-pricing | +0.25 |
| has_meta_description | −0.25 |
| m:bento-grid | +0.22 |
| text_markup_ratio | +0.22 |
| m:unitless-stats | +0.22 |

The full list is `top_features` in `model.json`.

**Single-feature check** (held-out AUC of one raw feature on its own): `template_phrase_per100w` 0.791, `n_markers`
0.726, `m:bento-grid` 0.713. One feature, template-phrase density, gets most of the way to the full model's 0.830.
That phrase list was written by hand before any page was fetched, so it carries our prior about what slop copy sounds
like. The unweighted marker count (0.726) also ranks pages better than the weighted `slop_score` (0.613).

Two results go against intuition, and both are real properties of this data:

- `buzz_per100w` has a **negative** weight. The gate's buzzword list is slightly more frequent on the crafted pages
  (training AUC 0.44), because enterprise copy uses "streamline", "seamless" and "empower" too. A page's
  `top_reasons` can therefore say that buzzwords pushed it toward crafted.
- Weights of correlated features are conditional on each other, so read them as "what this fit used", not as causes.

## Runtime

```python
from slopgate.taste import taste_score
taste_score(html) -> {"p_slop": 0.0-1.0, "score": 0-100 (100 = resembles the crafted set),
                      "top_reasons": [{"feature", "value", "effect"}],   # 5 largest; effect in logit units, + = toward slop
                      "in_domain": bool,                                 # False if under 80 words of static text
                      "model": {"version", "n_train", "auc_heldout"}}
```

- Deterministic, with no network and no numpy. It raises `TypeError` for non-string input.
- Running the runtime extractor on the raw cached HTML of all 196 pages reproduces the stored training features
  exactly (0 mismatches).
- **Speed is around the 100 ms target on 500 KB pages, not reliably under it.** Two runs over all 196 real pages
  (median size 289 KB) on this machine, which other processes were also using, gave a median of 77 / 68 ms and p90 of
  254 / 217 ms. The 56 pages between 300 and 700 KB had a median of **112 / 89 ms**, p90 211 / 177 ms and max
  366 / 548 ms. About half of that is `slop.detect_markers`, which this package reuses unchanged. The test only
  guards against pathological slow-downs (under 1.5 s on 500 KB of dense copy).
- `in_domain` is False when the static HTML has under 80 words. The model never trained on such pages, so their score
  is meaningless. Feed it rendered HTML, or ignore the score.

## Limits (read before using the score)

- **Small data.** There are 196 pages, and 47 of them are held out. The held-out AUC's 95% interval is 0.68 to 0.94,
  and the improvement over the baseline is not significant at the 5% level.
- **Label noise and selection bias.** Slop means "someone put it on a roast list"; crafted means "we picked a famous
  company". The groups also differ in company size and age. Size-linked signals (meta description, og:image, links,
  number of fonts) carry part of the signal. The model partly learns "established company home page vs young AI-tool
  landing page", not only taste.
- **Topic.** Most roasted sites are AI-tool startups. Only 8 of the 121 crafted pages are AI-company home pages
  (Anthropic, OpenAI, Mistral, Hugging Face, Cursor, Replit, ElevenLabs, Runway).
- **Static HTML only.** No rendering, layout, images, motion or visual design is seen. Client-rendered pages were
  dropped. Running the model on rendered HTML is a shift from its training data that we have not measured.
- **English-centric.** The copy features (word regexes, Flesch, phrase lists) assume English.
- **One fetch per site on one day.** Pages change, so a re-fetch will move some features.
- **The held-out set was scored four times.** First on the initial fit. Second after λ selection changed from AUC to
  log-loss, a change prompted by λ sitting at the edge of the CV grid and by probabilities bunched near 0.5. Third
  after a unit test found a bug: double-quoted `font-family` names were not parsed. Fourth after the detector fix
  described at the top (`link-listicle` and `fake-testimonials`). None of these changes were tuned toward held-out AUC
  (0.741, then 0.797, then 0.826, then 0.830 for the retrain after the detector fix), but the set is no longer
  untouched.
- **Drift.** Features reuse `slopgate.slop.detect_markers` and `gate/checks.py` word lists. If those change, the model's
  inputs change. `test_heldout_auc_regression` re-scores the stored features, so it catches weight or format drift but
  not detector drift.

## Re-run

```
# raw HTML goes to a cache directory OUTSIDE the repo
uv run --quiet --with httpx python -I scripts/taste_collect.py fetch <cache_dir>
uv run --quiet python -I scripts/taste_collect.py features <cache_dir>          # -> backend/data/taste/dataset.json
uv run --quiet --with numpy --with scikit-learn python -I scripts/taste_train.py   # -> backend/data/taste/model.json
cd backend && uv run --quiet --python 3.12 --with pytest python -I -m pytest tests/test_taste.py -q
```
