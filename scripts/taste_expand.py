"""Grow the labelled set with the same labelling rule as taste_collect.py. Old rows are copied, never re-fetched.

  slop    = every site on the shitfa.st roast list (its sitemap) that dataset.json does not have yet
  crafted = backend/data/taste/crafted-names-v2.txt, committed before any of those pages was fetched

Split of a new row: locked test if sha1(host) % 10 < 3, else train. The host name fixes it before the fetch.
The crawl sends one request at a time, >= 1 s apart, checks robots.txt, and stops after the time box.
Raw HTML stays in <cache_dir>, outside the repo.

Usage: uv run --with httpx python scripts/taste_expand.py fetch <cache_dir> [minutes]
       uv run python scripts/taste_expand.py features <cache_dir>   -> backend/data/taste/dataset-v2.json
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "scripts")]
from taste_collect import UA, Polite, key, robots_allows  # noqa: E402

DATA = ROOT / "backend" / "data" / "taste"
ROAST = "https://shitfa.st"
LOCKED_PER_10 = 3


def host_of(url: str) -> str:
    return (urlsplit(url).hostname or "").removeprefix("www.")


def split_of(host: str) -> str:
    return "test" if int(hashlib.sha1(host.encode()).hexdigest(), 16) % 10 < LOCKED_PER_10 else "train"


def old_rows() -> list[dict]:
    return json.loads((DATA / "dataset.json").read_text(encoding="utf8"))["rows"]


def roast_hosts(p: Polite, cache: Path, known: set[str]) -> list[str]:
    """Hosts on the roast list that are not in the old set. The list is the sitemap's /roast/<host-slug> pages."""
    saved = cache / "roast.json"
    if saved.exists():
        return json.loads(saved.read_text(encoding="utf8"))
    if robots_allows(p, f"{ROAST}/sitemap.xml") is not True:
        raise SystemExit("shitfa.st robots.txt no longer allows this crawl")
    slugs = re.findall(r"<loc>https://shitfa\.st/roast/([^<]+)</loc>", p.get(f"{ROAST}/sitemap.xml").text)
    have = {h.replace(".", "-") for h in known} | {"shitfa-st"}
    hosts = []
    for slug in slugs:
        if slug in have:
            continue
        page = p.get(f"{ROAST}/roast/{slug}").text
        links = [host_of(u) for u in re.findall(r'href="(https?://[^"]+)"', page)]
        match = next((h for h in links if h.replace(".", "-") == slug), None)
        if match:
            hosts.append(match)
        print("roast", slug, "->", match, flush=True)
    print(f"roast list: {len(slugs)} entries, {len(hosts)} not in the old set", flush=True)
    saved.write_text(json.dumps(hosts), encoding="utf8")
    return hosts


def candidates(slop_hosts: list[str]) -> list[dict]:
    names = [s.strip() for s in (DATA / "crafted-names-v2.txt").read_text(encoding="utf8").splitlines()]
    out, seen = [], {host_of(r["url"]) for r in old_rows() if r["url"]}
    for label, source_set, hosts in (("slop", "slop-roasted", slop_hosts), ("crafted", "crafted-v2", names)):
        # hash order, so that a crawl cut short by the time box is still a random sample of the list
        for name in sorted((h for h in hosts if h and not h.startswith("#")), key=key):
            url = f"https://{name}" + ("" if "/" in name else "/")
            host = host_of(url)
            # a host on the roast list is slop even if someone also named it as crafted
            if host not in seen:
                seen.add(host)
                out.append({"name": host, "url": url, "label": label, "source_set": source_set})
    return out


def fetch(cache: Path, minutes: float) -> None:
    import httpx
    cache.mkdir(parents=True, exist_ok=True)
    idx_path = cache / "index.json"
    idx = json.loads(idx_path.read_text(encoding="utf8")) if idx_path.exists() else {}
    start = time.monotonic()
    with httpx.Client(headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml",
                               "Accept-Language": "en"}, timeout=10, follow_redirects=True) as c:
        p = Polite(c)
        known = {host_of(r["url"]) for r in old_rows() if r["url"]}
        todo = [r for r in candidates(roast_hosts(p, cache, known)) if r["url"] not in idx]
        for i, r in enumerate(todo, 1):
            if time.monotonic() - start > minutes * 60:
                print(f"time box of {minutes:g} min reached; {len(todo) - i + 1} candidates not fetched")
                break
            rec = {"fetch_date": time.strftime("%Y-%m-%d", time.gmtime())}
            try:
                ok = robots_allows(p, r["url"])
                if ok is not True:
                    rec["skipped"] = "robots.txt disallows" if ok is False else ok
                else:
                    resp = p.get(r["url"])
                    rec["http_status"], rec["final_host"] = resp.status_code, host_of(str(resp.url))
                    if resp.status_code == 200 and "html" in resp.headers.get("content-type", ""):
                        (cache / f"{key(r['url'])}.html").write_text(resp.text, encoding="utf8", errors="replace")
            except Exception as e:  # noqa: BLE001 - record and continue
                rec["error"] = f"{type(e).__name__}: {str(e)[:80]}"
            idx[r["url"]] = rec
            tmp = idx_path.with_suffix(".tmp")  # atomic: a kill mid-write must not wipe the index
            tmp.write_text(json.dumps(idx), encoding="utf8")
            tmp.replace(idx_path)
            print(i, len(todo), r["label"], rec.get("http_status", rec.get("skipped") or rec.get("error")), r["url"], flush=True)
    print(f"crawl time {(time.monotonic() - start) / 60:.1f} min")


def features(cache: Path) -> None:
    from slopgate.slop import diagnose_html, load_patterns
    from slopgate.taste.features import MIN_WORDS, extract, word_count
    pats = load_patterns()
    old = old_rows()
    idx = json.loads((cache / "index.json").read_text(encoding="utf8"))
    slop_hosts = json.loads((cache / "roast.json").read_text(encoding="utf8"))
    seen = {host_of(r["url"]) for r in old if r["url"]}
    rows, dropped = [], []
    for r in candidates(slop_hosts):
        rec, f = idx.get(r["url"], {}), cache / f"{key(r['url'])}.html"
        final, why, html = rec.get("final_host") or r["name"], None, ""
        if not f.exists():
            why = rec.get("skipped") or rec.get("error") or (
                f"HTTP {rec['http_status']}" if "http_status" in rec else "not fetched (time box)")
        elif final != r["name"] and final in seen:
            why = f"redirects to a host already in the set: {final}"
        else:
            html = f.read_text(encoding="utf8")
            if word_count(html) < MIN_WORDS:
                why = f"static HTML has < {MIN_WORDS} words (script shell)"
        if why:
            dropped.append({"url": r["url"], "label": r["label"], "why": why})
            continue
        seen |= {r["name"], final}
        d = diagnose_html(html, patterns=pats, _load_labeled=False)
        rows.append({**r, "fetch_date": rec["fetch_date"], "split": split_of(r["name"]), "cohort": "v2",
                     "baseline_slop_score": d["slop_score"], "baseline_band": d["band"], "features": extract(html)})
    out = {"version": 2, "built": time.strftime("%Y-%m-%d", time.gmtime()),
           "label_rule": "see scripts/taste_collect.py and scripts/taste_expand.py",
           "rows": [{**r, "cohort": "v1"} for r in old] + sorted(rows, key=lambda r: r["url"]), "dropped": dropped}
    (DATA / "dataset-v2.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf8")
    by = Counter((r["cohort"], r["label"], r["split"]) for r in out["rows"])
    print(json.dumps({"/".join(k): n for k, n in sorted(by.items())}))
    print("new rows:", len(rows), "dropped:", len(dropped))
    print("drop reasons:", dict(Counter(re.sub(r":.*", "", d["why"]) for d in dropped).most_common()))


if __name__ == "__main__":
    cmd, cache_dir = sys.argv[1], Path(sys.argv[2])
    if cmd == "fetch":
        fetch(cache_dir, float(sys.argv[3]) if len(sys.argv) > 3 else 45)
    else:
        features(cache_dir)
