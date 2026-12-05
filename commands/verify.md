---
description: "Verify an AI-written bug report against the real code. Verdict comes from a fixed decision table, never from a model. Usage: /slopgate:verify <report file or text> [--repo <url or folder>] [--commit <sha>]"
argument-hint: "<report> [--repo <url|folder>] [--commit <sha>]"
---

Verify this bug report with SlopGate: $ARGUMENTS

1. If the argument is a file path, read it; otherwise treat it as the report text. Find the repository and commit from the flags or the report itself. If there is no repository, ask for one: a verdict needs real code.
2. Call the `audit_report` tool of the slopgate MCP server.
3. Report the verdict (CONFIRMED, HALLUCINATED, DUPLICATE or UNCONFIRMED) first, then the evidence for each claim: files, symbols, commits, reproduction result. Do not soften or upgrade the verdict the tool returned.
