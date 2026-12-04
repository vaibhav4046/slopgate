<!-- slopgate-pr -->
## SlopGate: **blocking**
Checked 1 page(s) in a real browser at 1440, 768 and 390 px. Merge is blocked on: errors or warnings.

### FAIL · http://localhost:5173/
1 errors · 6 warnings · 5 advisories

| Severity | Rule | What was measured |
|---|---|---|
| error | `layout-template-fingerprint` | 5 template tells together (identical-card-grid, hero-eyebrow-chip, dark-glow, pulsing-dot, inter): reads as the default generated page. |
| warn | `console-errors` | 1 console error(s). |
| warn | `missing-og-image` | No og:image: shared links show a blank card. |
| warn | `missing-favicon` | No favicon link. |
| warn | `low-contrast` | 15% of sampled text fails WCAG AA contrast. |
| warn | `overused-font` | Top font(s) are the generation defaults: inter. |
| warn | `unsourced-claim` | 2 number/quote/logo claim(s) have no source in the facts ledger (no facts.json supplied, so all are unchecked). |
| advisory | `identical-card-grid` | 3+ same-shaped cards in a row (the three-feature-cards template). |
| advisory | `hero-eyebrow-chip` | Tiny label/pill above the hero headline. |
| advisory | `dark-glow` | Coloured glow shadows. |
| advisory | `pulsing-dot` | Decorative pulsing dot. |
| advisory | `em-dash-overuse` | 6 em-dashes in 404 words (AI cadence). |

<details><summary>What this check does not cover</summary>

- Flows behind login, payment or multi-step state (the gate renders one URL; script those with Playwright).
- Whether the copy is true: only that numbers/quotes/logos have a source in the ledger.
- Taste. The gate checks properties (works, consistent, sourced), not style.
- Video/demo recordings.

</details>