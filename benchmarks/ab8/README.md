# Round 8: 24 fresh requests, plan fixed before any run

Written and committed before any page was built. Polira's code is frozen at the commit that contains this file
(the round-7 `check_site` scroll-reveal fix included); it is not changed during or after this round.

Arms (Claude Haiku, same base prompt, 3 passes at most): **X** asked for WCAG 2.2 AA with no tool, **Y** the same plus
the free axe-core checker in a loop (`axe.sh`), **P** the same plus Polira (design_brief, find_images, check_site,
hear_page). 24 requests in `prompts.tsv`, none used in rounds 1-7.

Pre-registered measures (all computed with tools the arms did not write, or that Y optimised against):
1. **Primary A: pages with no axe-core violation** (`axe_cli.py`, desktop and phone, as in round 7). P against Y, exact McNemar.
2. **Primary B: pages whose colour contrast axe-core can fully verify** (no `color-contrast` needs-review element,
   `axe_incomplete.py`). Round 7 suggested Polira's pages need less manual contrast review than the axe loop's (P 9 of 24
   pages with unverifiable contrast against Y 17, p about 0.06 on 24 pages): this round tests that claim on new requests. P against Y, exact McNemar.
3. Secondary: HTML_CodeSniffer errors (`htmlcs_run.mjs`), cost per page, Impeccable findings, reflow / text-spacing (`reflow_check.py`).
4. Blind design judging is not repeated: round 7 showed no preference either way.

Whatever comes out is reported, including a null or a loss. A claim of an edge needs P better than Y on Primary B at p < 0.05
with no worse result on Primary A.

## Addendum, written before the Z runs (after reading the round-6 judges' objections to the first results)

Round 8's first results (X, Y, P above) showed Polira ahead on the contrast-axe-can-verify measure in direction only
(p = 0.077). Judges objected that (a) the axe-loop arm was never shown the "needs review" items, and (b) Polira's pages
are about half the size, so fewer elements to be unverifiable. We add **arm Z**: the same axe-core loop as Y, but its
tool also lists the colour-contrast elements axe marks "needs review" and the prompt tells it to fix those too by putting the
text on a solid background (`axe_review.sh`, `axe_cli_review.py`). Same 24 requests, same model, 3 runs at most, run once.
We will report Z against P on the same measure (pages with no unverifiable contrast; exact McNemar), and page size for
all arms. If Z matches or beats P, Polira has no edge on this measure and the write-up says so.
