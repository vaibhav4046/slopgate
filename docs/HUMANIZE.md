# Plain-language fixer (`slopgate.humanize`)

`humanize()` rewrites AI-sounding product copy into plainer English. It is a
rule-based editor, not a trained model. It never calls a language model.

## The promise

It never adds a claim, number, name, feature, quote or fact. It can only:

1. **Swap** a word or phrase for a plainer one from a fixed table
   (`backend/data/plain_language.json`, 633 rows). Every row has a source.
2. **Delete** empty material: intensifiers ("truly", "incredibly"), stock
   openers ("In today's fast-paced world,"), stock sentences ("Experience the
   difference."), stock closers ("we've got you covered" when it stands alone),
   empty adjectives in a list, "and more" tails, rhetorical-question hooks,
   decorative emoji and stacked "!!!".
3. **Rewrite cadence templates** by deleting the template words only
   ("It's not just X, it's Y" becomes "It's Y").
4. **Split** a sentence over 25 words at a safe point (a semicolon, or ", and"
   or ", but" followed by a new subject). Only the capital letter changes.
5. **Report**, never rewrite: passive voice, unexplained acronyms, long
   sentences it could not split, and cadences it could not fix safely.

Every word in the output is a word of the input or a plain word from the
table. The tests check this on every input as a property. Each change is
logged as `{before, after, reason, rule_id}`.

Never edited: text in quotation marks (single, double, curly, across lines),
inline and fenced code, `name()` calls, URLs, e-mail addresses, domains,
@handles, abbreviations such as "e.g.", and Unicode private-use characters.
Text that no rule touched comes back byte for byte.

## API

```python
from slopgate.humanize import humanize, humanize_html_text_nodes

r = humanize(text, lang="en")
# r = {"text": ..., "changes": [{before, after, reason, rule_id}, ...],
#      "readability": {"before": {flesch, avg_sentence_words, long_sentences, ...},
#                      "after":  {...}},
#      "flags": [{type, text, rule_id, note}, ...]}

html_out, changes = humanize_html_text_nodes(html)
```

- Non-English text (or `lang` not starting with `en`, or `<html lang>` not
  English) comes back unchanged with a `note`.
- The HTML function edits visible text nodes only. Tags, attributes,
  comments and the contents of `script`, `style`, `textarea`, `code`, `pre`,
  `kbd`, `samp`, `svg`, `math`, `noscript` and `template` are copied byte for
  byte. Inline elements (`<b>`, `<a>`) do not end a sentence, so a name inside
  `<a>Pivotal</a>` is treated as a name, not a sentence start. An edited node
  keeps the entities it used (`&nbsp;` stays `&nbsp;`).

## Guards that keep grammar intact

A rewrite that breaks grammar is worse than no rewrite. These guards exist
because a real-user check and an adversarial review found each failure:

- **No verb is deleted.** The only rule that deleted a sentence's main verb
  ("Unlock the power of stress-free living ..." became a fragment) was
  removed. "Unlock/harness the power of" becomes "use" only when a
  determiner, possessive or name follows ("Unlock the power of your data"
  becomes "Use your data"). Otherwise the sentence is left and flagged.
  Table rows that delete are adverbs, adjectives or whole framing clauses
  ("it is worth noting that"); none is a sentence's main verb. A test checks that no
  rewrite removes the last auxiliary or present-tense verb from a sentence.
  This is a heuristic check, not a parser.
- **No repeated swap.** If a plain adjective is already in the sentence, the
  second buzzword is deleted instead ("our new ... innovative platform" keeps
  one "new").
- **No dangling words.** "Simply put" is deleted whole or not at all. An
  intensifier before "and", "to" or "with" is kept ("take security seriously
  and ..."). A deletion that would leave "is." or "it's an experience." is
  skipped.
- **Meaning-bearing symbols stay**: ticks, crosses, stars, the menu icon, en
  dashes in ranges ("3 – 5 days") and dashes next to numbers.
- **Names stay.** A capitalised word in mid-sentence, a word capitalised
  anywhere else in the text, and a capitalised word followed by a verb
  ("Pivotal was acquired") are never swapped.

## Sources

- **US Federal Plain Language Guidelines**, revision 1, May 2011, list "Use
  simple words and phrases". US government work, public domain. Formerly at
  plainlanguage.gov, now redirected to digital.gov's plain-language guides.
  Rows tagged `fplg-2011`. The old page could not be re-fetched when this
  table was built, so these rows are Polira's reading of that published
  list and should be spot-checked against an archived copy.
- **GOV.UK style guide, "Words to avoid"** (A to Z), Open Government Licence
  v3.0. Rows tagged `govuk-words-to-avoid`. The word to avoid comes from that
  list; the replacement is Polira's choice, guided by the list's advice.
- **Polira lists** (`slopgate-wordy`, `slopgate-buzzword`): wordy phrases
  and buzzwords seen in AI-written copy. These pairs are Polira's own
  editorial choices and are marked as such.
- **Flesch, R. (1948).** A new readability yardstick. *Journal of Applied
  Psychology*, 32(3), 221–233. The reading-ease score used below.
- **Nielsen Norman Group** research on how people read on the web (for
  example Jakob Nielsen's 1997 studies of web reading). Background only: it
  supports cutting promotional language and keeping text short; no rule or
  table row is taken from it.

## Measured effect

Flesch reading ease (higher is easier). Measured with
`readability()` in this module, before and after `humanize()`, on 151 texts:

| Set | Texts | Mean before | Mean after | Change |
|---|---:|---:|---:|---:|
| My own fictional sloppy paragraphs | 10 | 50.7 | 59.0 | **+8.3** |
| Fictional pages (`examples/slop-to-premium/before`, first 6 text blocks each) | 12 | 38.3 | 53.3 | **+15.0** |
| Crawl titles with slop words (`data/crawl-545-sites.csv`) | 129 | 42.5 | 42.5 | 0.0 |
| All | 151 | 42.7 | 44.4 | +1.7 |

The 22 prose texts (own paragraphs and pages) gain about +12 points on
average. Titles do not change at all: they are written in Title Case, and the
fixer does not edit capitalised words in mid-sentence because they are often
names. That is a deliberate trade-off (see failure cases).

Speed (Python 3.12, this machine): 2 KB of copy in 11.5 ms (best of 5).
200 KB of prose in 0.98 s; the worst adversarial 200 KB input measured
2.5 s. Every regex is bounded, and the tests run ten 200 KB attack inputs.

## Ten before-and-after pairs

All ten are my own fictional paragraphs (names, numbers and URLs are made
up). They live in `backend/tests/test_humanize.py` as `OWN_PARAGRAPHS`.

**1. CrumbCloud** (Flesch 52.7 → 65.8)
> Before: In today's fast-paced world, small bakeries are struggling to keep up with online orders. That's where CrumbCloud comes in. It's not just an ordering tool, it's a complete partner for your business. Our cutting-edge platform seamlessly integrates with Square and Shopify, empowering bakers to effortlessly streamline their workflow, and it frees up roughly 6 hours every week so you can focus on what truly matters: baking incredible bread!!!
>
> After: Small bakeries are struggling to keep up with online orders. That's where CrumbCloud comes in. It's a complete partner for your business. Our new platform integrates with Square and Shopify, helping bakers to simplify their workflow. It frees up roughly 6 hours every week so you can focus on what matters: baking incredible bread!

**2. Ledgerline** (55.0 → 63.5)
> Before: Whether you're a solo freelancer or a growing agency, Ledgerline helps you take your invoicing to the next level. Leverage our robust, intuitive, and powerful dashboard to track payments, send reminders, and more. Ready to get paid faster? Simply connect your bank in under 2 minutes and let our AI-powered engine do the heavy lifting — no spreadsheets required.
>
> After: Ledgerline helps you improve your invoicing. Use our dashboard to track payments and send reminders. Connect your bank in under 2 minutes and let our AI-powered engine do the heavy lifting: no spreadsheets required.

**3. Northstar Analytics** (25.1 → 38.0)
> Before: Unlock the power of your data with Northstar Analytics. In order to facilitate better decision-making, our innovative solution utilizes a holistic approach that delves into every metric, identifies trends prior to them becoming problems, and gives teams across your organization actionable insights so they can make a decision with confidence; it is important to note that all reports are generated automatically at 9 a.m. each day.
>
> After: Use your data with Northstar Analytics. To help better decision-making, our new solution uses an overall approach that explores every metric, identifies trends before them becoming problems, and gives teams across your organization insights so they can decide with confidence. All reports are generated automatically at 9 a.m. each day.
>
> Flags: one long sentence it could not split; passive voice ("are generated").

**4. Tandem** (60.9 → 67.6)
> Before: Tired of juggling five different apps? Meet Tandem — the all-in-one workspace that brings your notes, tasks, and calendar together in one beautiful place. Tandem isn't just a to-do list, it's a second brain for your team. Built with state-of-the-art encryption and a frictionless interface, it's truly a game-changing experience. Try it free at https://tandem.example.com/start.
>
> After: Meet Tandem — the workspace that brings your notes, tasks, and calendar together in one beautiful place. Tandem is a second brain for your team. Built with modern encryption and a smooth interface, it's a game-changing experience. Try it free at https://tandem.example.com/start.

**5. MedSlot** (67.1 → 67.4)
> Before: Our mission is simple: to revolutionize the way clinics manage appointments. With MedSlot, patients can book, reschedule, and cancel visits 24/7, and staff are able to see the whole day at a glance. It's no secret that missed appointments cost the NHS millions each year, which is why we built a robust reminder system that sends texts 48 hours prior to every visit. The best part? It's completely free for clinics with fewer than 3 doctors.
>
> After: Our mission is simple: to change the way clinics manage appointments. With MedSlot, patients can book, reschedule, and cancel visits 24/7, and staff can see the whole day at a glance. Missed appointments cost the NHS millions each year, which is why we built a strong reminder system that sends texts 48 hours before every visit. It's completely free for clinics with fewer than 3 doctors.

**6. Brightpath** (35.9 → 47.2)
> Before: At Brightpath, we believe that learning should be a journey, not a destination. Our platform empowers learners of all ages to embark on a personalized adventure through math, reading, and science. Leveraging cutting-edge adaptive technology, Brightpath meticulously tailors every lesson to each student's unique needs, ensuring that no child is left behind. Join over 12,000 families who have already discovered the Brightpath difference!
>
> After: At Brightpath, we believe that learning should be a journey, not a destination. Our platform helps learners of all ages to start a personalized adventure through math, reading, and science. Using new adaptive technology, Brightpath carefully tailors every lesson to each student's unique needs, making sure no child is left behind. Join over 12,000 families who have already discovered the Brightpath difference!

**7. Stackwise** (53.0 → 66.7)
> Before: Say goodbye to messy spreadsheets. Stackwise is a next-generation inventory platform designed to help warehouses of all sizes run better. It's not only fast, but also incredibly reliable. With real-time syncing, smart alerts, and seamless integrations with tools like NetSuite and `stackwise-cli`, Stackwise makes it effortless to know exactly what you have, where it is, and when you'll run out. Experience the difference.
>
> After: Say goodbye to messy spreadsheets. Stackwise is an inventory platform designed to help warehouses of all sizes run better. It's fast and reliable. With real-time syncing, smart alerts, and smooth integrations with tools like NetSuite and `stackwise-cli`, Stackwise makes it easy to know exactly what you have, where it is, and when you'll run out.

**8. TaxTide** (37.8 → 44.0)
> Before: Navigating tax season can be overwhelming. That's why TaxTide offers a comprehensive, user-friendly solution that guides you every step of the way. Our team of certified experts is available around the clock to assist you with any questions regarding deductions, credits, or filing deadlines, and our software automatically checks your return for over 350 common errors before you submit it to the IRS.
>
> After: Navigating tax season can be overwhelming. That's why TaxTide offers a comprehensive, user-friendly solution that guides you. Our team of certified experts is available around the clock to help you with any questions about deductions, credits, or filing deadlines. Our software automatically checks your return for over 350 common errors before you submit it to the IRS.

**9. Verdant** (58.5 → 69.9)
> Before: Imagine a world where your plants water themselves. With Verdant, that world is here. Our smart sensors check soil moisture in real time and automatically trigger watering when needed, so your garden thrives even when you're away. It's simple, elegant, and incredibly effective — and that's just the beginning. Whether you're a seasoned gardener or a total beginner, Verdant has you covered.
>
> After: Imagine a world where your plants water themselves. With Verdant, that world is here. Our smart sensors check soil moisture in real time and automatically trigger watering when needed, so your garden thrives even when you're away. It's simple and effective. Verdant has you covered.
>
> Flag: "has you covered" is a stock closer, but it holds a name, so it stays.

**10. Harbor** (61.2 → 60.2)
> Before: We are thrilled to announce that Harbor 3.0 is finally here! This release is a significant milestone in our journey to change how remote teams work together. Harbor now supports threaded video replies, a redesigned inbox, and dozens of performance improvements that make the app up to 40% faster. It is worth noting that existing workspaces will be migrated automatically, and no action is required on your part. We can't wait to see what you build!
>
> After: We are thrilled to announce that Harbor 3.0 is finally here! This release is a significant milestone in our journey to change how remote teams work together. Harbor now supports threaded video replies, a redesigned inbox, and dozens of performance improvements that make the app up to 40% faster. Existing workspaces will be migrated automatically, and no action is required on your part. We can't wait to see what you build!
>
> The score drops by 1 point: deleting "It is worth noting that" removed short words, so the average word got longer. The text is still better.

## Where it falls short

- **Headlines and titles are left alone.** 0 of 129 crawl titles changed.
  Title Case makes every word look like a name.
- **Some swaps read stiffly.** "In order to facilitate better
  decision-making" becomes "To help better decision-making". "Robust" becomes
  "strong", which suits a bridge better than a reminder system.
- **It cannot write.** Sentences that are all slop but contain a name or a
  number are flagged, not fixed: "Unlock the power of stress-free living",
  "Whether you're a seasoned foodie or simply looking for the perfect Saturday
  treat, we've got you covered", "a celebration of craft, community, and the
  timeless art of sourdough". A human has to say what the product does.
- **It keeps the source's own errors.** "Chores that just works" becomes
  "Chores that works". "Before them becoming problems" stays awkward.
- **"Not only X but also Y"** becomes "X and Y" only when the input already
  contains the word "and" (so no new word is added) and X is a short
  property, not a frequency or a contrast.
- **No grammar parser.** The finite-verb guarantee comes from which rules
  exist, plus a heuristic test. Passive voice and acronyms are found with
  patterns, so there are misses and false alarms.
- **English only.** Non-English detection uses common English words, so a
  text under 12 words is always treated as English.
- **Long sentences** are split only at a semicolon or at ", and" / ", but"
  followed by a clear subject. Other long sentences are only flagged.
- **HTML** is scanned with a tag pattern, not a full HTML5 parser. An
  article that sits in an earlier text node is not changed; instead the swap
  that would need a different article is skipped.

## Tests

```
cd backend
uv run --quiet --python 3.12 --with-requirements requirements.txt --with pytest \
    python -m pytest -q -p no:cacheprovider tests/test_humanize.py
```

`--python 3.12` (or 3.13) is needed on a machine whose default Python is
3.14: `psycopg-binary` 3.2.5 in `requirements.txt` has no 3.14 wheel, so uv
cannot resolve the requirements there.

The suite covers: the no-new-words property and idempotence on the whole
corpus (own paragraphs, adversarial strings, fictional pages, crawl titles
and 300 random texts); names, numbers, URLs and code surviving verbatim;
quotes never edited; the real-user regressions above; adversarial-review
regressions; HTML structure, entities and inline names; and speed (2 KB under
50 ms, 200 KB attack inputs under 8 s).
