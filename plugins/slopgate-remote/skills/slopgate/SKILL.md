---
name: slopgate
description: Use when the user shares a website address or pasted page and wants it fixed, redesigned or made production quality, when you have just written a web page or UI yourself and are about to show it, when the user wants text made plainer and easier to read, or when the user pastes a bug report and asks whether it is real.
---

# Polira

Polira is connected as an MCP server (tools: `fix_site`, `check_site`, `fix_writing`, `verify_report`). The user should never have to paste HTML or write a prompt for it. Pick the tool from what they said.

## The user gives a site address, or says "fix my site"

1. Call `fix_site` with `url` (or `html` if they pasted a page).
2. Give the user the `preview_url` from the result. Say in one or two sentences what changed.
3. Ask the user each question in `needs_human`. Polira only keeps words that were already on the page, so it cannot answer those.
4. If they want a different look, call `fix_site` again with `variation` raised by one.
5. The result has a `style` code. When the same user asks for another page or site, pass that `style` so it keeps their look instead of a new one.

## You just wrote a page or UI

Before you show it, call `check_site` with the html. It lists design and honesty problems, each with a fix. Apply the fixes and call it again. Stop when it passes or when the only items left need facts from the user. Say which items were left.

## The user wants text easier to read

Call `fix_writing` with the text. Show the new text and the list of changes. It never adds facts, so if a sentence needed a fact that was missing, ask the user.

## The user pastes a bug report

Call `verify_report`. Report the verdict exactly as returned. This stores the report on a public host, so tell the user first and never send private reports.

## Rules

- Never invent copy, numbers, quotes or customer names to fill a gap. Ask the user.
- Do not describe Polira in marketing words. Say what the tool returned.
