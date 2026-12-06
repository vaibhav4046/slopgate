# Round 9: seeded-defect detection test (plan written BEFORE any run)

Every judge round since round 6 named the same thing that could change the verdict: a test of what Polira's
checks (`check_site`, `hear_page`) catch that the free tools do not. Round 8 showed there is no accuracy edge on the
pages an agent builds. This round asks a narrower question and stays honest about its limits.

**What this measures.** Detector recall, not end-to-end page quality. Take 24 clean pages, plant one known barrier at a time,
and ask each tool whether it noticed. It says nothing about whether an agent, a human tester or a real screen reader
would do better with Polira. It cannot tell us how many real-world pages have each barrier.

**Who chose the classes.** The author of Polira, so the list favours things Polira looks for. That is a real bias, so the list
also contains classes Polira is not built for (marked "control" or "not targeted" below), and every class is reported,
not only the ones that favour Polira.

## Base pages

`benchmarks/ab8/runs/<id>/Z/index.html`, all 24 (the pages made by the axe loop that was also shown needs-review
items). Their existing findings are recorded first, per tool. A defect counts as detected by a tool only if the mutated page
has at least one finding that the unmodified page did not (matched on rule and offending markup).

## Defect classes (one per mutant; each applied once per page where a target exists)

| id | planted barrier | how |
|---|---|---|
| D01 vague-link | link text that says nothing out of context | first text-only `<a href>` becomes "Click here" |
| D02 empty-link | icon-only link with no name | first text-only `<a href>` content becomes an unnamed inline SVG |
| D03 alt-filename | image alt is a filename | insert an image with `alt="IMG_4032.jpg"` |
| D04 alt-missing | image with no alt | insert an image with no alt attribute |
| D05 alt-says-image | alt starts "image of" | insert an image with `alt="Image of a building"` |
| D06 heading-skip | heading level jumps | first `<h2>` becomes `<h4>` |
| D07 heading-empty | heading with no text | first text-only `<h2>` is emptied |
| D08 button-unnamed | button with no name | first text-only `<button>` is emptied |
| D09 field-unlabelled | form field with no label | insert `<input type="text" name="q">` |
| D10 field-placeholder-only | field named only by its placeholder | insert `<input type="email" placeholder="Email address">` |
| D11 label-in-name | accessible name does not contain the visible words | first text-only link or button gets `aria-label="Activate this control"` |
| D12 no-lang | page language missing | remove `lang` from `<html>` |
| D13 no-title | page has no title | remove `<title>` |
| D14 tabindex-positive | focus order forced | first link gets `tabindex="5"` (not targeted by Polira) |
| D15 hidden-focusable | focusable control hidden from assistive tech | first link gets `aria-hidden="true"` (not targeted by Polira) |

Controls that must produce **no** new finding (false-alarm check, scored the other way: detection is a false alarm):

| id | change |
|---|---|
| B01 descriptive-link | first text-only link text becomes "Read the admissions policy" |
| B02 good-alt | insert an image with a real description |
| B03 labelled-field | insert a field with a visible `<label for>` |
| B04 reworded-text | first plain `<p>` gets " Thank you." appended |

Applicability (a page has an `<a href>`, `<h2>`, `<button>` and so on) is counted per class and reported as the denominator.
`mutate.py` is the exact definition; it is committed with this plan and not changed after the first run.

## Tools

| tool | what is run |
|---|---|
| axe-arm | axe-core 4.14.1, WCAG 2.x A/AA tags, serious and critical only (what the round-7/8 loop arms saw) |
| axe-all | axe-core 4.14.1 with every non-deprecated rule on, including best-practice and experimental, all impacts, violations only |
| htmlcs | HTML_CodeSniffer via pa11y 8, WCAG2AA, errors and warnings |
| check_site | `slopgate.design.lint.lint`, failed rules and their evidence (the code behind `check_site`, repo HEAD) |
| hear_page | `slopgate.design.hear.hear`, lines carrying an issue (the code behind `hear_page`, repo HEAD) |

"Free tools" below means axe-all and htmlcs. "Polira" means check_site or hear_page.

## What I will count as a win (fixed now)

1. **H1.** At least one defect class where Polira detects at least 90% of applicable mutants while axe-all AND htmlcs each
   detect at most 10%, and Polira's false-alarm rate on the four controls is at most 10% of control mutants.
2. If H1 holds, the claim is exactly that: "Polira flags this barrier class that the free tools did not flag in this test",
   not "Polira is better". If H1 fails, we say so and claim no detection edge.
3. Whatever the result, the full per-class table goes into the docs, including every class where a free tool beats Polira
   and every class nobody caught.
4. No class is dropped, renamed or re-defined after the first run. Bugs in `mutate.py` or the runner found afterwards are
   fixed in the open and the run is repeated in full, with the original result kept in the history.

## Run

```
python benchmarks/ab9/run.py            # builds mutants in memory, runs axe + Polira, writes results.json
node benchmarks/ab9/htmlcs_mutants.mjs  # HTML_CodeSniffer on every mutant (needs: npm i pa11y@8 outside the repo)
python benchmarks/ab9/summarize.py      # per-class table, H1 verdict
```
