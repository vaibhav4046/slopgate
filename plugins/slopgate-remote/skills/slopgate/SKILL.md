---
name: slopgate
description: Use whenever you are about to build, redesign or restyle a web page, landing page, app screen, dashboard, portfolio, store or docs page, and before you show a page or UI you just wrote. Polira gives a design direction, CC0 photos, WCAG 2.2 AA checks with exact fixes and a screen-reader-style readout (hear_page). Also covers fixing a site the user links, making text plainer, and checking a pasted bug report.
---

# Polira

Polira is the accessibility harness for AI coding agents, connected as an MCP server. You build the page; Polira gives you the direction, real photos, WCAG 2.2 AA checks with exact fixes, and `hear_page`, which reads the page back the way a screen-reader user would hear it. (Polira was formerly SlopGate; the plugin and skill ids keep the old name.)

Main tools: `design_brief`, `find_images`, `check_site`, `hear_page`, `rate_design`. After the last `check_site`, call `hear_page` on the finished page and fix every `!` line. Older tools on the same server: `fix_site`, `fix_writing`, `verify_report`. The user should never have to paste HTML or write a prompt for Polira. Pick the tool from what they said.

## You are about to build or redesign a page

1. Call `design_brief` with `product` (what the page is for, in a few words). Add `style` if the user named one, and `page` if it is not a landing page (`app`, `dashboard`, `portfolio`, `store`, `docs`). Keep the `genome_id` it returns.
2. Build from the brief exactly: its fonts link, `:root` tokens, base CSS, grid CSS, layout plan, motion blocks and SVG art. Do not swap in other fonts or colours. Follow its style canon, banned patterns and Watch out list.
3. Photos: use the real photo URLs already in the brief. For any other photo slot, call `find_images` with a query that puts the subject noun first ("bread loaf", not "fresh bread"). Use each photo's width, height, alt text and `credit_html` (in a figcaption). If nothing is found, use the brief's SVG art. Never leave an empty frame or a placeholder image.
4. Call `check_site` with the page `html` and the `genome_id`. Apply exactly the surgical delta it returns (the replace, delete and css lines) and nothing else. Call it again. Stop when it says Clean or after 3 passes.
5. Show the user the page. Ask for 1 to 5 stars and send them with `rate_design` (`genome_id`, `stars`). The optional note is not stored.
6. For a different direction, call `design_brief` again without a `genome_id`. To rebuild the same direction, pass the old `genome_id`.

## You just wrote a page or UI without a brief

Before you show it, call `check_site` with the html. It lists design and honesty problems and the AI house-style tells, each with a fix. Apply the fixes and check again. Stop when it passes or when the only items left need facts from the user. Say which items were left.

## Older tools (use only when asked for)

- **The user gives a site address and wants that site fixed:** `fix_site` with `url` (or `html`). Give them the `preview_url`, say in one or two sentences what changed, and ask each question in `needs_human`. `variation` raised by one gives a different look; the `style` code keeps the same look on another page.
- **The user wants text easier to read:** `fix_writing` with the text. It never adds facts; if a sentence needed one, ask the user.
- **The user pastes a bug report and asks if it is real:** `verify_report`. Report the verdict exactly as returned. It stores the report on a public host where anyone can read it, so tell the user first and never send private reports.

## Rules

- Never invent copy, numbers, quotes, reviews or customer names to fill a gap. Ask the user.
- Do not describe Polira in marketing words. Say what the tool returned.
- Do not fall back to the look most generated pages share: a cream background, an italic accent word in the headline, a small uppercase label above it, a pair of pill buttons, a default font stack. `check_site` flags each one.
