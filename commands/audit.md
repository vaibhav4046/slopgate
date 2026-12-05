---
description: "Check a running site against its own promises (reload, send, click, scroll at 375/768/1440 px). Usage: /slopgate:audit <url> [more urls] [--repo <folder>] [--read-only]"
argument-hint: "<url> [--repo <folder>] [--read-only]"
---

Run the SlopGate claim-vs-reality audit on: $ARGUMENTS

1. Split the arguments into URLs, an optional `--repo <folder>`, and an optional `--read-only` flag. If the site is not the user's own (a third-party or production site), use read-only even if the flag is missing, and say so.
2. Call the `audit_site` tool of the slopgate MCP server with `urls` (comma separated), `repo` and `read_only`.
3. Report the verdict first. Then each blocking finding in one line: the page's own sentence, what really happened, the proof (screenshot path, request count, bundle file). Then warnings. Then what was not checked.
4. For each blocking finding on the user's own code, propose the smallest fix that makes the claim true or the copy honest. Never redesign the page.
