---
description: "Ship gate for a page or project folder: broken links, script errors, sideways scroll, missing basics, unbacked numbers, template fingerprints. Usage: /slopgate:gate <url|folder>"
argument-hint: "<url|folder>"
---

Run the SlopGate ship gate on: $ARGUMENTS

1. If the argument is an http(s) URL, call `gate_page` with it. If it is a local folder, call `gate_repo` with it. If both a URL and a folder are given, run both.
2. Report PASS or FAIL first, then blocking findings with their proof, then advisory style notes (style never blocks), then what was not checked.
3. Fix blocking findings at the root with the smallest change, keep the design, and run the gate again until it passes or a finding needs the user's decision.
