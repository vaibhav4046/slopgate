"""Round 7: what Polira's hear_page reports on each arm's page (screen-reader issues axe may not flag).

Caveat, stated in the write-up: hear_page is Polira's own approximation of a screen reader, and arm P saw it while
building, so this is not an independent measure. It shows what remains on pages that pass axe.
Needs the Polira backend on 127.0.0.1:8000. Writes hear.json next to each page and prints the totals.
"""
import json
import urllib.request
from collections import Counter
from pathlib import Path

D = Path(__file__).resolve().parent
ids = [l.split("\t")[0] for l in (D / "prompts.tsv").read_text(encoding="utf8").splitlines() if l.strip()]
HEADERS = {"Content-Type": "application/json", "Origin": "http://localhost"}


def hear(html: str) -> dict:
    req = urllib.request.Request("http://127.0.0.1:8000/api/v1/hear", data=json.dumps({"html": html}).encode(),
                                 headers=HEADERS, method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


for arm in "XYPQ":
    pages_with, total, kinds = 0, 0, Counter()
    for rid in ids:
        res = hear((D / "runs" / rid / arm / "index.html").read_text(encoding="utf8"))
        (D / "runs" / rid / arm / "hear.json").write_text(json.dumps({"issues": res["issues"], "summary": res["summary"],
            "lines": [x for x in res["lines"] if x["issue"]]}, indent=1), encoding="utf8")
        n = res["issues"] if isinstance(res["issues"], int) else len(res["issues"])
        total += n
        pages_with += n > 0
        for x in res["lines"]:
            if x["issue"]:
                kinds[x["wcag"]] += 1
    print(f"{arm}: {pages_with}/{len(ids)} pages with at least one hear_page issue, {total / len(ids):.2f} issues per page; by WCAG criterion {dict(kinds.most_common())}")
