## How this was run

- **Requests.** 24 one-line requests, the kind a person types: 11 with no style named, 13 naming one (pixel, neon Y2K, retro cassette, brutalist, art deco, botanical, terminal, playful, Swiss, vaporwave, cyberpunk, dark academia, calm minimal). The full list is in `benchmarks/ab/prompts.tsv`.
- **Model.** Claude Haiku 5.5 through Claude Code 2.1.319 in headless mode (`claude -p --model haiku`). Every run started clean: no user settings, no CLAUDE.md files (`CLAUDE_CODE_DISABLE_CLAUDE_MDS=1`), no skills (`--disable-slash-commands`), no MCP servers except the one named below (`--strict-mcp-config`), and only the file tools allowed.
- **Three versions of each page.**
  - **A, Haiku alone.** Builds the page from the request.
  - **C, Haiku alone, second pass.** Gets its own A page back and is asked to redesign it so it looks premium and not like a template. This is the control: it shows what a second try is worth without Polira.
  - **B, Haiku with Polira.** Gets the same A page back and redesigns it with Polira's tools (design_brief, find_images, check_site) and nothing else new.
  - The exact text sent in each run is saved next to its page (`prompt.txt`), with Claude Code's own run record (`run.json`: turns, time, cost).
- **Measured the same way for all three.**
  - Chromium screenshots at 1440×900 and 390×844, with the headline font, the button colour, running animations, images, sideways scrolling on a phone and console errors read from the rendered page.
  - **Impeccable** (pbakaus/impeccable, Apache-2.0), an open-source design and slop detector we did not write, run as `impeccable detect --json --no-config` on every page.
  - Polira's own design lint and taste score. B saw check_site's findings while it worked, so for B these two are not independent; they are shown for completeness, and the comparisons that matter are the outside detector, the fonts and colours actually rendered, and the blind judging.
  - **Blind pairwise judging.** Each pair of screenshots was shown side by side in a random order, without labels, with the request text, to a judge model that did not know which side used Polira. It picked the page that better fits the request and looks more crafted and less like a template, or called a tie.
