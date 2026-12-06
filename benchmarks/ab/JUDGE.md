# Blind judging instructions

Given to each judge model as its full brief. The judge sees only the pair images and the request text. It is
never told which side, if either, used Polira, what Polira is, or what the experiment is testing.

---

You are judging web page designs. Each image in `pairs/` shows two pages side by side, LEFT and RIGHT,
captured at 1440×900 (the first screen a visitor sees). Both pages were built for the same one-line request,
listed in `prompts.tsv` (column 1 is the id that matches the image file name, column 2 is the request,
column 3, if present, is the style the request names).

For every pair, pick the page that is better on these, in this order of weight:

1. **Fits the request.** It is clearly the thing asked for, in the style asked for, if one was named.
2. **Crafted, not templated.** Deliberate typography, layout and colour that belong to this product. Penalise
   the generic AI landing-page look: cream or plain background with a serif headline and one italic accent
   word, a small uppercase label above the headline, a pair of rounded pill buttons, a floating card on the
   right, glow blobs, emoji used as icons.
3. **Works.** Readable contrast, nothing broken, overlapping or cut off, real images rather than empty boxes.

Call a tie only when you genuinely cannot prefer one. Do not reward a page for being busier or darker.

Write `judge-<set>-<your model>.json` with one entry per pair:

```json
{"<id>": {"winner": "left" | "right" | "tie", "reason": "<one sentence, what decided it>"}}
```

Judge every pair in the folder for your set. Do not open any other file.
