# SlopGate Gate (v2)

One MCP server, one skill file (`claude-code/skills/slopgate-gate/SKILL.md`), works in any MCP client.

| Tool | Does | Deterministic? |
|---|---|---|
| `design_brief` | Real facts in → 3 divergent directions (layout × fonts × contrast-checked palette, seeded from the facts), `tokens.css`, rejected defaults, enforced rules | yes |
| `gate_page` | Renders a URL/HTML in Chromium at 1440/768/390 px, measures computed styles + layout + runtime errors, checks the facts ledger → PASS/FAIL | yes |
| `gate_flow` | Runs a scripted login/checkout/any path in Chromium: per-step PASS/FAIL, dead clicks (no navigation, DOM change or request), script errors, 5xx, alert() as the feature. Password/card fields only on dev hosts (localhost, *.test, staging/dev/qa/sandbox/preview); secrets via `$ENV:NAME`, never in the step file | yes |
| `gate_repo` | README claims vs code (AI needs a model call, N tests need N tests), stubs, mocks, repo hygiene, 10 judge questions answered from evidence or marked UNBACKED | yes |
| `list_rules` | Every combined rule, its source, whether the gate measures it | yes |
| older: `audit_report`, `diagnose_slop`, … | Bug-report verification and the regex marker detector (now a supporting signal) | yes |

## Why a rendered gate
The regex detector can be dodged by swapping a font, a colour and a few banned words. The gate reads computed layout, so a template stays a template.
Fixture test (`backend/tests/test_gate.py`): textbook page FAIL, same page with font/colour/words swapped still FAIL (legacy score 15, below the 30 threshold), hand-written specific page PASS.

## What it will not do
- Promise "100% / no bugs". Reports list `not_checked`.
- Choose your style. It checks properties; the brief supplies divergence.
- Verify facts are true. The ledger checks they have a source.
- Predict winners. On the 545-site crawl the same signals scored holdout AUC 0.53 for winner vs non-winner (see `backend/data/slop-calibration.json`).

## Calibration (`python -m slopgate.gate.calibrate`)
Logistic regression over the legacy marker ids, 70/30 stratified split, seed 7, threshold chosen on train only. Label = roast-list membership, not "AI-made". Optimistic because some markers were mined from roast-list sites.

## Frozen-set rule for "it improves itself"
Any change to rules or weights must keep `tests/test_gate.py` green and must not lower holdout AUC in `slop-calibration.json`. Do not retrain on the gate's own outputs.

## Self-improvement log (rules born from real bugs)
Each entry is a bug the gate met in a real product, then learned to name. Every one has a test in `backend/tests/test_gate_runtime.py` or `test_gate.py`.

| Date | Found while gating | Gate gap | Fix |
|---|---|---|---|
| 4 Dec 2026 | Humpty & Dumpty `npm start` | Production served `/assets/app.js` as `text/html` (SPA catch-all + wrong static root). The gate only said "page crash". | New error `asset-mime-mismatch` names the script/stylesheet URL and the likely cause. |
| 4 Dec 2026 | Same site, load-time exception | `script-error` carried only the message ("reading 'length'"). | Evidence now includes the top stack frames (file:line). |
| 4 Dec 2026 | Same site, 390px | `mobile-overflow` said "390" and nothing else. | Evidence now names the elements whose right edge passes the viewport. |
| 4 Dec 2026 | Same repo | `mocked-ui-data` fired on a dev harness folder and on a README that already says the data is synthetic. | Dev-harness folders (`*-lab`, `examples`, `scripts`, ...) are skipped; a README that discloses fake/synthetic/demo data satisfies the rule. |

Frozen-set rule held: no weights or calibration changed, `slop-calibration.json` untouched.
