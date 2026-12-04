# Restyle mode (opt-in, not the default)

SlopGate's default is **design-locked**: it audits what a site promises against what it does
(saves, sends, real logs, numbers, layout breaks) and never changes palette, type or motion.
See `docs/audit-continuity-original/` for that mode on an untouched site.

This folder keeps the earlier **opt-in restyle** experiments: three sites (Continuity, PocketPack,
Shipcheck) rebuilt in local clones, with before/after gate runs and screenshots. A restyle only
happens when its owner asks for one; it is never how a finding gets fixed.

- `docs/*-ORIGINAL.json`, `*-BEFORE.json` / `*-AFTER.json`, `*-SLOPGATE.json`: gate reports before and after.
- `docs/*-compare-*.png`: side-by-side captures.
- `screenshots/`: full captures per page and viewport.
- `compare/`: earlier slop-to-premium comparisons.

The originals were never edited; every restyle lived in a separate clone.
