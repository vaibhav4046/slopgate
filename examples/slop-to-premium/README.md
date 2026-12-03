# Slop to premium: a reproducible run

What this is: 12 fictional products, each built twice. `before/` copies the slop fingerprints measured on 109 real sites
(`docs/SLOP100-BEFORE.json`). `after/` is built from a `design_brief()` direction, one measured number with a source
(`after/facts.json`), and one stated limitation. Both sides are rendered and gated at 1440, 768 and 390 px.

"Premium" means exactly: verdict PASS, 0 errors, 0 warnings, no sideways scroll, facts ledger satisfied. It is not a design-quality score.

## Reproduce

```powershell
python scripts/gate_slop100.py 4        # 110 real sites -> docs/SLOP100-BEFORE.json (needs network, ~15 min)
python examples/slop-to-premium/build.py
python scripts/gate_pairs.py            # -> docs/SLOP-TO-PREMIUM.json
python examples/flows/run.py            # broken vs fixed login -> docs/FLOW-BROKEN-VS-FIXED.json
python scripts/export_evidence.py       # -> web/src/data/gate-evidence.json + web/facts.json
```

## Limits (read these)

- The slop pages are fictional and written by us from measured patterns. This is not a redesign of anyone's real site.
- All 12 rebuilds share one layout skeleton. Palette and type pairing come from the brief; layout archetype does not vary yet.
- The 109-site sample is roast-list sites plus the highest legacy slop scores among hackathon entries. It is not a random sample of the web.
- The gate measures what it measures (see `docs/GATE.md`, "not checked"). Passing it does not make a product good or a winner.
- Repo-claim audit ran on the author's own repositories; only counts are published.
