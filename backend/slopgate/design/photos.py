"""Real photos from Openverse (Polira). No API key, no third-party dependency.

search_photos(query, count) is the reusable part, with no tie to restyle or rebuild. It returns relevance-ranked
photos, each a dict of url, width, height, title, creator, license, license_url, source_url and credit_html. It asks
Openverse for wide, large, non-mature photographs that allow commercial use. By default it keeps CC0 and the public
domain mark only.
- Ranking: signs, logos, illustrations, vectors and mockups are dropped. The first content word of the query must
  be in the photo's title or tags, so "sourdough bread bakery" drops a camembert. The rest are ranked by how many
  query words they hold.
- Fallback: when there are too few hits, it retries with shorter forms of the query.
- Budget: about 4 s in total. Results are cached in memory (LRU) by query. On any network or JSON failure it
  returns [] and never raises.

For pages: topic_query(html) gives a query only when the page is about something a camera can see (animals, food
and drink, places, trades, physical products, people at an activity). Abstract software (rent splitting, invoices,
habit apps) gets None, because a laptop stock photo is slop too. add_photos(page, source_html) puts one wide photo
right after the hero (eager) and, on longer pages, a pair further down (lazy). Each photo has width and height, alt
text from its own title, and a credit (<figcaption data-polira-credit>). Product mocks are left alone. decorate()
does the same for a restyle_html or rebuild_html result.
"""
from __future__ import annotations

import html as _html
import json
import re
import time
import urllib.parse
import urllib.request
from collections import OrderedDict

API = "https://api.openverse.org/v1/images/"
UA = "polira/0.1"
BUDGET_S = 4.0
LICENSES = {"cc0": "CC0", "pdm": "Public Domain Mark", "by": "CC BY", "by-sa": "CC BY-SA"}
FREE = ("cc0", "pdm")  # no attribution duty; the credit is still shown
_STOP = {"a", "an", "the", "of", "for", "in", "on", "and", "with", "at", "to", "by", "photo", "photos", "image", "images"}
_CACHE: OrderedDict[tuple, list] = OrderedDict()
_CACHE_MAX = 128
_BAD = re.compile(r"\b(?:signs?|logos?|illustrations?|vectors?|mock-?ups?|templates?|icons?|clipart|cartoons?|drawings?|"
                  r"posters?|renders?|3d|text|infographic|parade|flag|protest|screenshot)\b", re.I)

# word -> query term. Only these subjects make a page photographable.
_SUBJECT = {
    **dict.fromkeys(("dog", "dogs", "puppy", "puppies"), "dog"), **dict.fromkeys(("cat", "cats", "kitten", "kittens"), "cat"),
    **dict.fromkeys(("pet", "pets"), "pet"), **dict.fromkeys(("horse", "horses", "equestrian"), "horse"),
    **dict.fromkeys(("bee", "bees", "beekeeping", "beekeeper", "beekeepers", "hive", "hives", "honey"), "bees"),
    **dict.fromkeys(("bird", "birds", "birdwatching"), "bird"), **dict.fromkeys(("chicken", "chickens", "hens"), "chicken"),
    **dict.fromkeys(("bakery", "baker", "bakers"), "bakery"), **dict.fromkeys(("bread", "loaf", "loaves"), "bread"),
    "sourdough": "sourdough", **dict.fromkeys(("pastry", "pastries", "croissant", "croissants"), "pastry"),
    **dict.fromkeys(("cake", "cakes"), "cake"), **dict.fromkeys(("coffee", "espresso", "roastery"), "coffee"),
    **dict.fromkeys(("cafe", "café"), "cafe"), "tea": "tea", **dict.fromkeys(("wine", "winery", "vineyard"), "wine"),
    **dict.fromkeys(("beer", "brewery", "brewing", "homebrew", "homebrewing"), "beer"), **dict.fromkeys(("pizza", "pizzeria"), "pizza"),
    **dict.fromkeys(("restaurant", "bistro", "diner"), "restaurant"), **dict.fromkeys(("chef", "cooking", "kitchen"), "cooking"),
    "cheese": "cheese", "chocolate": "chocolate", **dict.fromkeys(("cocktail", "cocktails"), "cocktail"),
    **dict.fromkeys(("farm", "farmers", "vegetables", "harvest"), "farm"),
    **dict.fromkeys(("flower", "flowers", "florist"), "flowers"), **dict.fromkeys(("plant", "plants", "houseplants"), "plants"),
    **dict.fromkeys(("garden", "gardens", "gardening", "gardener"), "garden"),
    "hotel": "hotel", "cabin": "cabin", "beach": "beach", **dict.fromkeys(("mountain", "mountains"), "mountains"),
    **dict.fromkeys(("hike", "hiking", "trail", "trails"), "hiking"), **dict.fromkeys(("camping", "campsite"), "camping"),
    "lake": "lake", **dict.fromkeys(("surf", "surfing"), "surfing"), **dict.fromkeys(("ski", "skiing"), "skiing"),
    **dict.fromkeys(("barber", "barbershop"), "barber"), "salon": "hair salon",
    **dict.fromkeys(("carpenter", "carpentry", "woodworking", "joinery"), "woodworking"),
    **dict.fromkeys(("plumber", "plumbing"), "plumber"), **dict.fromkeys(("pottery", "ceramics", "potter"), "pottery"),
    "tailor": "tailor", **dict.fromkeys(("bike", "bikes", "bicycle", "cycling"), "bicycle"), "tattoo": "tattoo",
    "furniture": "furniture", **dict.fromkeys(("shoes", "sneakers"), "shoes"), **dict.fromkeys(("candle", "candles"), "candles"),
    **dict.fromkeys(("jewelry", "jewellery"), "jewelry"), "yoga": "yoga", **dict.fromkeys(("climbing", "bouldering"), "climbing"),
    "swimming": "swimming", **dict.fromkeys(("dance", "dancing"), "dance"), "tennis": "tennis", "golf": "golf",
}
_EXPAND = {"sourdough": "sourdough bread"}
_ACTIVITY = {"walk": "walking", "walks": "walking", "walking": "walking", "walker": "walking", "walkers": "walking"}


def _texts(html: str) -> list[tuple[str, int]]:
    """(text, weight) for the title, the h1 (weight 2) and the meta description (weight 1)."""
    def one(rx):
        m = re.search(rx, html, re.I | re.S)
        return _html.unescape(re.sub(r"<[^>]+>", " ", m.group(1))) if m else ""
    return [(one(r"<title[^>]*>(.*?)</title>"), 2), (one(r"<h1\b[^>]*>(.*?)</h1>"), 2),
            (one(r"<meta\s[^>]*name=[\"']description[\"'][^>]*content=(\"[^\"]*\"|'[^']*')"), 1)]


def topic_query(html: str) -> str | None:
    """An Openverse query for the page's subject, or None when it is not something a camera can see."""
    score: dict[str, float] = {}
    first: dict[str, int] = {}
    act = None
    pos = 0
    for text, weight in _texts(html or ""):
        for w in re.findall(r"[a-zà-ÿ]+", text.lower()):
            pos += 1
            term = _SUBJECT.get(w)
            if term:
                score[term] = score.get(term, 0) + weight
                first.setdefault(term, pos)
            act = act or _ACTIVITY.get(w)
    if not score:
        return None
    terms = sorted(score, key=lambda t: (-score[t], first[t]))[:2]
    words = " ".join(_EXPAND.get(t, t) for t in terms).split()
    if act and score.get(terms[0]) and terms[0] in ("dog", "pet", "horse"):
        words.append(act)
    return " ".join(dict.fromkeys(words))


def _get(query: str, timeout: float) -> dict:
    """One Openverse search. Tests replace this."""
    qs = urllib.parse.urlencode({"q": query, "license_type": "commercial", "category": "photograph", "aspect_ratio": "wide",
                                 "size": "large", "mature": "false", "page_size": 20})
    req = urllib.request.Request(f"{API}?{qs}", headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - fixed https host
        return json.loads(r.read(2_000_000).decode("utf8"))


def _clean(s, cap: int = 200) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip()[:cap]


def _has(word: str, hay: str) -> bool:
    """`word` as a whole word in `hay`, plural or -ing forms included ("dog" finds "dogs", "walking" finds "walk")."""
    stem = word[:-3] if word.endswith("ing") and len(word) > 5 else word
    return bool(re.search(rf"\b{re.escape(stem)}(?:s|es|ing)?\b", hay))


def credit_html(p: dict) -> str:
    """"Photo: creator, license, via Openverse" with links to the photo's page and its licence."""
    e = _html.escape
    lic = f'<a href="{e(p["license_url"])}" rel="license noopener">{e(p["license"])}</a>' if p.get("license_url") else e(p["license"])
    return f'Photo: <a href="{e(p["source_url"])}" rel="noopener">{e(p["creator"])}</a>, {lic}, via Openverse'


def rank(results, query: str, licenses: tuple = FREE) -> list[dict]:
    """Usable photos for `query`, best first (see the module docstring)."""
    words = [w for w in re.findall(r"[a-zà-ÿ0-9]+", query.lower()) if w not in _STOP]
    if not words:
        return []
    terms = {_SUBJECT.get(w, w) for w in words}
    out, seen = [], set()
    for r in results if isinstance(results, list) else []:
        if not isinstance(r, dict) or r.get("license") not in licenses or r.get("license") not in LICENSES or r.get("mature"):
            continue
        url, page, lic_url = (_clean(r.get(k), 2000) for k in ("url", "foreign_landing_url", "license_url"))
        title = _clean(r.get("title"))
        tags = " ".join(_clean(t.get("name"), 60) for t in r.get("tags") or [] if isinstance(t, dict))
        hay = f"{title} {tags}".lower()
        w, h = r.get("width"), r.get("height")
        if (not url.startswith("https://") or not page.startswith("https://") or not title or _BAD.search(hay)
                or not isinstance(w, int) or not isinstance(h, int) or w < 1000 or h < 500 or title.lower() in seen
                or not _has(words[0], hay)):  # the subject itself must be in the picture's title or tags
            continue
        named = {_SUBJECT[x] for x in re.findall(r"[a-zà-ÿ]+", title.lower()) if x in _SUBJECT}
        if named and not named & terms:
            continue  # the title is about something else (a cheese tagged "bread"): off topic
        seen.add(title.lower())
        score = sum(_has(x, hay) for x in words) + 0.5 * _has(words[0], title.lower()) + 0.3 * (r.get("provider") == "stocksnap")
        p = {"url": url, "width": w, "height": h, "title": title, "creator": _clean(r.get("creator") or r.get("source") or r.get("provider"), 80) or "unknown",
             "license": LICENSES[r["license"]], "license_url": lic_url if lic_url.startswith("https://") else "",
             "source_url": page}
        out.append((score, {**p, "credit_html": credit_html(p)}))
    return [p for _, p in sorted(out, key=lambda x: -x[0])]


def _search(query: str, count: int, budget: float, licenses: tuple) -> tuple[list[dict], bool]:
    """(photos, failed). Tries the query, then shorter forms of it, while there is time left."""
    query = " ".join(re.findall(r"[^\s]+", (query or "").lower()))[:100]
    key = (query, tuple(licenses))
    if not query:
        return [], False
    hit = _CACHE.get(key)
    if hit and (hit[1] or len(hit[0]) >= count):  # (photos, every fallback tried)
        _CACHE.move_to_end(key)
        return hit[0][:count], False
    end, words, got, done = time.monotonic() + budget, query.split(), [], True
    for n in sorted({len(words), min(2, len(words)), 1}, reverse=True):
        left = end - time.monotonic()
        if left < 0.3:
            return got[:count], not got  # out of time: use what came back, do not cache a partial answer
        q = " ".join(words[:n])
        try:
            res = _get(q, left)
        except Exception:  # noqa: BLE001 - any network or JSON failure means "no photos", never an error
            return [], True
        known = {p["url"] for p in got}
        got += [p for p in rank(res.get("results") if isinstance(res, dict) else None, q, licenses) if p["url"] not in known]
        if len(got) >= count:
            done = n == 1
            break
    _CACHE[key] = (got, done)
    while len(_CACHE) > _CACHE_MAX:
        _CACHE.popitem(last=False)
    return got[:count], False


def search_photos(query: str, count: int = 6, *, timeout: float = BUDGET_S, licenses: tuple = FREE) -> list[dict]:
    """Up to `count` (1-20) relevance-ranked Openverse photos for `query`, or [] on any failure. `licenses` is any of
    "cc0", "pdm", "by" and "by-sa"; the default keeps CC0 and public domain only."""
    return _search(query, max(1, min(20, int(count))), max(0.5, min(10.0, float(timeout))), tuple(licenses))[0]


# ---------------------------------------------------------------- placement

def _figure(p: dict, cls: str, eager: bool) -> str:
    e = _html.escape
    load = 'loading="eager" fetchpriority="high"' if eager else 'loading="lazy"'
    return (f'<figure class="pl-photo {cls}"><img data-polira-photo src="{e(p["url"])}" alt="{e(p["title"])}" '
            f'width="{p["width"]}" height="{p["height"]}" {load} decoding="async">'
            f'<figcaption data-polira-credit>{p["credit_html"]}</figcaption></figure>')


def _box(d, hero, h1) -> tuple[float, float]:
    """(content width at 1440, side gutter at 390) of the hero's container, so photos line up with the page."""
    from .restyle_fit import _ev
    chain = [h1, *h1.ancestors()]
    chain = chain[:chain.index(hero) + 1] if hero in chain else chain
    for a in reversed(chain):
        raw = d.get(a, "max-width", inherit=False) or d.get(a, "width", inherit=False) or ""
        wide = _ev(d, a, raw, 1440.0, 1)
        if wide and 480 <= wide < 1440:
            pads = [sum(_ev(d, a, d.get(a, s, inherit=False) or "", base, vp) or 0.0 for s in ("padding-left", "padding-right"))
                    for base, vp in ((1440.0, 1), (390.0, 0))]
            narrow = min(390.0, _ev(d, a, raw, 390.0, 0) or 390.0) - pads[1]
            return wide - pads[0], max(12.0, (390.0 - narrow) / 2)
    return 1120.0, 20.0


def _css(width: float, gutter: float, radius: str) -> str:
    return ("<style data-polira-photos>"
            f".pl-photo{{width:min({width:.0f}px,100% - {2 * gutter:.0f}px);margin:clamp(40px,6vw,88px) auto 0}}"
            f".pl-photo img{{display:block;width:100%;height:auto;aspect-ratio:4/3;object-fit:cover;border-radius:{radius};"
            "background:color-mix(in oklab,currentColor 8%,transparent)}"
            ".pl-photo figcaption{margin-top:10px;font-size:12px;line-height:1.5;text-align:right}"
            ".pl-photo figcaption a{color:inherit;text-decoration:underline;text-underline-offset:2px}"
            ".pl-pair{display:grid;gap:16px}.pl-pair .pl-photo{width:auto;margin:0}"
            "@media(min-width:768px){.pl-hero img{aspect-ratio:21/9}"
            ".pl-pair{grid-template-columns:1.35fr 1fr;gap:24px}.pl-pair img{aspect-ratio:5/4}}"
            "</style>")


def _blocks(d, h1):
    """Top-level blocks (children of main, else body) and the one holding the h1."""
    hero = h1
    while hero.parent is not None and hero.parent.tag not in ("main", "body", "html", "#root"):
        hero = hero.parent
    par = hero.parent
    kids = [c for c in (par.children if par is not None else []) if c.tag not in ("script", "style", "template", "nav")]
    return hero, kids


def add_photos(page: str, source_html: str, radius: str = "12px") -> tuple[str, dict]:
    """Insert photos into `page` (restyled or rebuilt HTML) for the subject of `source_html`.
    Returns (html, info) with info = {"photos": [...], "fixed": [...], "needs_human": [...]}."""
    from .lint import Doc
    from .restyle_dom import _Scan
    info: dict = {"photos": [], "fixed": [], "needs_human": []}
    query = topic_query(source_html)
    if not query:
        return page, info
    found, failed = _search(query, 3, BUDGET_S, FREE)
    if failed:
        info["needs_human"].append(f"The photo library (Openverse) did not answer in time, so no photos of {query} were added. "
                                   "Add your own photos: real ones work best.")
        return page, info
    if not found:
        info["needs_human"].append(f"No free photos of {query} were good enough to use. Add your own photos.")
        return page, info
    scan, d = _Scan(page), Doc(page)
    h1 = next((n for n in d.nodes if n.tag == "h1"), None)
    if h1 is None or len(scan.els) != len(d.nodes):
        return page, info
    hero, kids = _blocks(d, h1)
    width, gutter = _box(d, hero, h1)
    used = found[:1]
    edits = [(scan.els[hero.idx - 1].end, _figure(found[0], "pl-hero", True))]
    later = [k for k in kids[kids.index(hero) + 1:] if k.tag != "footer"] if hero in kids else []
    if len(found) >= 3 and len(later) >= 3:
        used = found[:3]
        pair = "".join(_figure(p, "", False) for p in found[1:3])
        edits.append((scan.els[later[1].idx - 1].end, f'<div class="pl-photo pl-pair">{pair}</div>'))
    head = page.lower().find("</head>")
    edits.append((head if head >= 0 else 0, _css(width, gutter, radius)))
    for at, text in sorted(edits, key=lambda e: -e[0]):
        page = page[:at] + text + page[at:]
    info["photos"] = [{k: p[k] for k in ("url", "creator", "license", "license_url", "source_url")} for p in used]
    info["fixed"].append(f"Added {len(used)} real photo{'s' * (len(used) > 1)} of {query} "
                         "(free to use, credited under each one)")
    info["needs_human"].append("These are stock photos (CC0 or public domain, via Openverse). Swap in your own photos: "
                               "your real work builds more trust.")
    return page, info


def decorate(result: dict, source_html: str) -> dict:
    """add_photos for a rebuild_html result: a new dict with the photos in html, photos, fixed and needs_human."""
    if not isinstance(result, dict) or not isinstance(result.get("html"), str):
        return result
    page, info = add_photos(result["html"], source_html)
    return {**result, "html": page, "photos": info["photos"], "fixed": [*result.get("fixed", []), *info["fixed"]],
            "needs_human": [*result.get("needs_human", []), *info["needs_human"]]}
