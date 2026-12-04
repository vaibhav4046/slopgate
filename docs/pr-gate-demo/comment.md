<!-- slopgate-pr -->
## SlopGate: **clear**
Checked 2 page(s) in a real browser at 1440, 768 and 390 px. Merge is blocked on: errors.

### PASS · http://localhost:5174/
0 errors · 0 warnings · 0 advisories
Change since base: was FAIL (1 errors, 6 warnings) · fixed: `console-errors`, `layout-template-fingerprint`, `low-contrast`, `missing-favicon`, `missing-og-image`, `overused-font`, `unsourced-claim`

### PASS · http://localhost:5174/#app
0 errors · 0 warnings · 3 advisories
Change since base: was FAIL (2 errors, 5 warnings) · fixed: `console-errors`, `layout-template-fingerprint`, `missing-favicon`, `missing-h1`, `missing-og-image`, `mobile-overflow`, `overused-font`

| Severity | Rule | What was measured |
|---|---|---|
| advisory | `no-product-visual` | No product screenshot, demo or large visual above or below the fold. |
| advisory | `flat-type-hierarchy` | Three or fewer distinct text sizes: no real type scale. |
| advisory | `no-loading-or-error-state` | Form present but no loading/error state visible in the page. |

<details><summary>What this check does not cover</summary>

- Flows behind login, payment or multi-step state (the gate renders one URL; script those with Playwright).
- Whether the copy is true: only that numbers/quotes/logos have a source in the ledger.
- Taste. The gate checks properties (works, consistent, sourced), not style.
- Video/demo recordings.

</details>