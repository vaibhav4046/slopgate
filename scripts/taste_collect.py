"""Build the taste-model dataset: fetch homepages once, keep raw HTML out of the repo, store only features.

Labels (see docs/TASTE-MODEL.md):
  slop    = rows of backend/data/crawl-545-sites.csv in set 'shitfa-roasted' (humans nominated them to a public
            roast list of AI-generated landing pages), HTTP 200 in the crawl, excluding shitfa.st itself.
  crafted = the 30 respected product sites of docs/CONTROL-RESULTS.json + the EXTRA list below (well-known product
            companies, picked by name before any page was fetched or scored).
Not used as labels: 'devpost-winner' / 'devpost-other' (hackathon entries: neither slop nor crafted by definition), and
the devpost rows of SLOP100/SLOP60 (picked by highest legacy slop_score, so labelling them slop would let the baseline
define the label). The 12 fictional fixtures are scored as a separate sanity set, never trained or tested on.

Fetch: robots.txt checked, one GET per homepage, 10 s timeout, normal browser User-Agent, >= 1 s between requests.
Usage: python scripts/taste_collect.py fetch <cache_dir>     (raw HTML -> cache_dir, NOT the repo)
       python scripts/taste_collect.py features <cache_dir>  (features -> backend/data/taste/dataset.json)
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
import time
import urllib.robotparser
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
OUT = ROOT / "backend" / "data" / "taste" / "dataset.json"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
TEST_EVERY = 4  # 1 in 4 of each source set goes to the held-out test split

EXTRA = ["framer.com", "readwise.io", "are.na", "tldraw.com", "arc.net", "culturedcode.com/things", "panic.com", "sketch.com", "craft.do", "bear.app", "obsidian.md", "pitch.com", "loom.com", "descript.com", "retool.com", "airtable.com", "webflow.com", "squarespace.com", "mailchimp.com", "dropbox.com", "atlassian.com", "intercom.com", "mercury.com", "brex.com", "plaid.com", "gusto.com", "rippling.com", "wise.com", "monzo.com", "netlify.com", "render.com", "fly.io", "railway.com", "prisma.io", "planetscale.com", "neon.com", "sentry.io", "superhuman.com", "calendly.com", "cal.com", "typeform.com", "tally.so", "canva.com", "miro.com", "whimsical.com", "spline.design", "rive.app", "duolingo.com", "headspace.com", "calm.com", "patagonia.com", "teenage.engineering", "nothing.tech", "sonos.com", "tesla.com", "rivian.com", "ouraring.com", "whoop.com", "allbirds.com", "warbyparker.com", "aesop.com", "lego.com", "nintendo.com", "play.date", "about.gitlab.com", "jetbrains.com", "code.visualstudio.com", "zed.dev", "warp.dev", "ghostty.org", "bun.sh", "deno.com", "astro.build", "svelte.dev", "react.dev", "tailwindcss.com", "nextjs.org", "vimeo.com", "fastly.com", "algolia.com", "mux.com", "sanity.io", "contentful.com", "hey.com", "37signals.com", "kagi.com", "1password.com", "bitwarden.com", "proton.me", "fastmail.com", "todoist.com", "flightyapp.com", "halide.cam", "pixelmator.com", "mymind.com", "cosmos.so", "amie.so", "mistral.ai", "huggingface.co", "cursor.com", "replit.com", "elevenlabs.io", "runwayml.com", "ycombinator.com", "cash.app", "substack.com", "ghost.org", "medium.com"]


def sources() -> list[dict]:
    ctrl = json.loads((ROOT / "docs/CONTROL-RESULTS.json").read_text(encoding="utf8"))["results"]
    rows = [{"name": r["name"], "url": r["url"], "label": "crafted", "source_set": "crafted-control30"} for r in ctrl]
    rows += [{"name": h.split("/")[0], "url": f"https://{h}" + ("" if "/" in h else "/"), "label": "crafted",
              "source_set": "crafted-extended"} for h in EXTRA]
    with open(ROOT / "backend/data/crawl-545-sites.csv", encoding="utf8") as f:
        rows += [{"name": r["name"], "url": r["url"], "label": "slop", "source_set": "slop-roasted"}
                 for r in csv.DictReader(f)
                 if r["set"] == "shitfa-roasted" and r["http_status"] == "200" and r["name"] != "shitfa.st"]
    seen, out = set(), []
    for r in rows:  # one row per host
        host = urlsplit(r["url"]).hostname.removeprefix("www.")
        if host not in seen:
            seen.add(host)
            out.append(r)
    return out


def key(url: str) -> str:
    return hashlib.sha1(url.encode()).hexdigest()[:16]


class Polite:
    def __init__(self, client):
        self.client, self.last = client, 0.0

    def get(self, url: str):
        wait = 1.0 - (time.monotonic() - self.last)
        if wait > 0:
            time.sleep(wait)
        try:
            return self.client.get(url)
        finally:
            self.last = time.monotonic()


def robots_allows(p: Polite, url: str) -> bool | str:
    s = urlsplit(url)
    try:
        r = p.get(f"{s.scheme}://{s.netloc}/robots.txt")
    except Exception as e:  # noqa: BLE001 - no robots answer: be conservative and skip
        return f"robots unreachable: {type(e).__name__}"
    if r.status_code in (401, 403, 429) or r.status_code >= 500:  # RFC 9309: unreachable robots.txt = disallow
        return f"robots {r.status_code}"
    if r.status_code >= 400:
        return True  # no robots.txt: allowed
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(r.text.splitlines())
    return rp.can_fetch(UA, url)


def fetch(cache: Path) -> None:
    import httpx
    cache.mkdir(parents=True, exist_ok=True)
    idx_path = cache / "index.json"
    idx = json.loads(idx_path.read_text(encoding="utf8")) if idx_path.exists() else {}
    todo = [r for r in sources() if r["url"] not in idx]
    with httpx.Client(headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml",
                               "Accept-Language": "en"}, timeout=10, follow_redirects=True) as c:
        p = Polite(c)
        for i, r in enumerate(todo, 1):
            rec = {"fetch_date": time.strftime("%Y-%m-%d", time.gmtime())}
            ok = robots_allows(p, r["url"])
            if ok is not True:
                rec["skipped"] = "robots.txt disallows" if ok is False else ok
            else:
                try:
                    resp = p.get(r["url"])
                    rec["http_status"] = resp.status_code
                    if resp.status_code == 200 and "html" in resp.headers.get("content-type", ""):
                        (cache / f"{key(r['url'])}.html").write_text(resp.text, encoding="utf8")
                except Exception as e:  # noqa: BLE001 - record and continue
                    rec["error"] = f"{type(e).__name__}: {str(e)[:80]}"
            idx[r["url"]] = rec
            tmp = idx_path.with_suffix(".tmp")  # atomic: a kill mid-write must not wipe the index
            tmp.write_text(json.dumps(idx, indent=1), encoding="utf8")
            tmp.replace(idx_path)
            print(i, len(todo), r["label"], rec.get("http_status", rec.get("skipped") or rec.get("error")), r["url"], flush=True)


def features(cache: Path) -> None:
    from slopgate.slop import diagnose_html, load_patterns
    from slopgate.taste.features import MIN_WORDS, extract, word_count
    pats = load_patterns()

    def baseline(html: str) -> dict:
        d = diagnose_html(html, patterns=pats, _load_labeled=False)
        return {"baseline_slop_score": d["slop_score"], "baseline_band": d["band"]}
    idx = json.loads((cache / "index.json").read_text(encoding="utf8"))
    rows, dropped, counters = [], [], {}
    for r in sources():
        rec = idx.get(r["url"], {})
        f = cache / f"{key(r['url'])}.html"
        if not f.exists():
            dropped.append({"url": r["url"], "label": r["label"], "why": rec.get("skipped") or rec.get("error")
                            or (f"HTTP {rec['http_status']}" if "http_status" in rec else "not fetched")})
            continue
        html = f.read_text(encoding="utf8")
        if word_count(html) < MIN_WORDS:
            dropped.append({"url": r["url"], "label": r["label"], "why": f"static HTML has < {MIN_WORDS} words (script shell)"})
            continue
        # stratified split: within each source set, order by a hash of the url, every TEST_EVERY-th row is held out
        rows.append({**r, "fetch_date": rec["fetch_date"], "_h": key(r["url"]),
                     **baseline(html), "features": extract(html)})
    for r in sorted(rows, key=lambda r: (r["source_set"], r["_h"])):
        n = counters[r["source_set"]] = counters.get(r["source_set"], 0) + 1
        r["split"] = "test" if n % TEST_EVERY == 0 else "train"
    fixtures = []
    for fx in sorted((ROOT / "examples/slop-to-premium/before").glob("*.html")):
        html = fx.read_text(encoding="utf8")
        fixtures.append({"name": fx.stem, "url": None, "label": "slop", "source_set": "fictional-fixture",
                         "split": "sanity", **baseline(html), "features": extract(html)})
    for r in rows:
        del r["_h"]
    out = {"version": 1, "built": time.strftime("%Y-%m-%d", time.gmtime()),
           "label_rule": __doc__.split("Labels (see docs/TASTE-MODEL.md):")[1].split("Fetch:")[0].strip(),
           "rows": sorted(rows, key=lambda r: r["url"]) + fixtures, "dropped": dropped}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf8")
    by = Counter((r["label"], r["split"]) for r in out["rows"])
    print(json.dumps({f"{a}/{b}": n for (a, b), n in sorted(by.items())}), "dropped:", len(dropped))


if __name__ == "__main__":
    cmd, cache_dir = sys.argv[1], Path(sys.argv[2])
    {"fetch": fetch, "features": features}[cmd](cache_dir)
