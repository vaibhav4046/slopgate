---
description: "De-slop a project a Claude Code session already worked on. Audits the session's claims, finds fake/stub code, asks about a backup, fixes in a clone, verifies, then applies on your yes. Usage: /slopgate:fix [project folder] [--session <id>]"
argument-hint: "[project folder] [--session <id>]"
---

Run the SlopGate fix workflow on: $ARGUMENTS

Follow the `slopgate-fix` skill exactly. Default the folder to the current working directory. Start with the read-only audit (`session_audit`, `code_scan`), summarize it, then ask whether to make a backup and clone before changing anything. Edit only inside the clone, run `verify_changes`, show `apply_clone` in plan mode, and apply only after an explicit yes.
