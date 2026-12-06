"""Photo search and placement (slopgate.design.photos). Offline: the Openverse call is replaced in every test."""
import socket
import urllib.error

import pytest

from slopgate.design import photos


def hit(title, tags=(), license="cc0", provider="rawpixel", url=None, width=4000, height=2667, mature=False, n=[0]):
    n[0] += 1
    return {"title": title, "tags": [{"name": t} for t in tags], "license": license, "provider": provider,
            "url": url or f"https://images.example/{n[0]}.jpg", "foreign_landing_url": f"https://example.org/photo/{n[0]}",
            "license_url": "https://creativecommons.org/publicdomain/zero/1.0/", "creator": "Jo <Snap>",
            "width": width, "height": height, "mature": mature}


DOGS = [
    hit("Dog Walk", ["dog", "rules", "sign"], provider="stocksnap"),  # a sign
    hit("Border collie dog walking grass", ["dog", "collie"]),
    hit("Walking Dog", ["dog", "beach"], provider="stocksnap"),
    hit("Dog walking logo vector", ["dog", "logo"]),
    hit("Dog on a lead", ["dog", "walk"], license="by"),
    hit("Black dog walking grass", ["dog"], mature=True),
    hit("Small dog walking", ["dog"], width=640, height=480),
    hit("Insecure dog walking", ["dog"], url="http://images.example/x.jpg"),
    hit("Border collie dog walking grass", ["dog"]),  # same title again
    hit("City street at night", ["walking", "people"]),  # off topic: no dog
    hit("Two dogs in a park", ["dogs", "park"]),
]
BREAD = [hit("Loaf bread", ["bakery", "bread", "sourdough bread"]),
         hit("Free camembert Cheese table image", ["bakery", "bread", "camembert", "cheese", "sourdough"]),  # as served live
         hit("Santa Monica, United States", ["bakery", "sourdough", "french bakery"])]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    calls = []

    def fake(query, timeout):
        calls.append(query)
        return {"results": DOGS if "dog" in query else BREAD if "sourdough" in query else []}
    monkeypatch.setattr(photos, "_get", fake)
    photos._CACHE.clear()
    return calls


def test_dog_walking_returns_ranked_dog_photos_only():
    got = photos.search_photos("dog walking", 10)
    titles = [p["title"] for p in got]
    assert titles == ["Walking Dog", "Border collie dog walking grass", "Two dogs in a park"]  # stocksnap wins the tie
    assert set(got[0]) == {"url", "width", "height", "title", "creator", "license", "license_url", "source_url", "credit_html"}
    assert got[0]["license"] == "CC0" and got[0]["url"].startswith("https://") and got[0]["width"] == 4000


def test_off_topic_and_signs_are_dropped():
    assert [p["title"] for p in photos.search_photos("sourdough bread bakery")] == \
        ["Loaf bread", "Santa Monica, United States"]  # no camembert
    assert not any("Dog Walk" == p["title"] for p in photos.search_photos("dog walking"))


def test_licences_default_to_public_domain_and_can_be_widened():
    assert "Dog on a lead" not in [p["title"] for p in photos.search_photos("dog walking")]
    wide = photos.search_photos("dog walking", 10, licenses=("cc0", "by"))
    assert any(p["title"] == "Dog on a lead" and p["license"] == "CC BY" for p in wide)


def test_credit_is_escaped_and_links_to_the_photo_and_licence():
    c = photos.search_photos("dog walking", 1)[0]["credit_html"]
    assert "Jo &lt;Snap&gt;" in c and "<Snap>" not in c
    assert 'href="https://example.org/photo/' in c and 'rel="license noopener"' in c and c.endswith("via Openverse")


def test_count_is_respected_and_results_are_cached(offline):
    assert len(photos.search_photos("dog walking", 1)) == 1
    n = len(offline)
    assert len(photos.search_photos("dog walking", 1)) == 1 and len(offline) == n


@pytest.mark.parametrize("err", [urllib.error.URLError("down"), socket.timeout("slow"), ValueError("bad json")])
def test_network_failure_gives_an_empty_list(monkeypatch, err):
    def boom(query, timeout):
        raise err
    monkeypatch.setattr(photos, "_get", boom)
    assert photos.search_photos("dog walking") == []
    assert photos._search("dog walking", 3, 4.0, photos.FREE) == ([], True)


def test_empty_or_odd_input_is_safe():
    assert photos.search_photos("") == [] and photos.search_photos("   ") == []
    assert photos.rank(None, "dog") == [] and photos.rank([{"license": "cc0"}, "x"], "dog") == []


@pytest.mark.parametrize("page,query", [
    ("<title>Pawtrail: Walks, tracked live</title><h1>Your dog's walk, on the map.</h1>", "dog walking"),
    ("<title>Crumbly | Sourdough and Pastries</title><meta name=\"description\" content=\"A Leeds bakery. It's sourdough.\">"
     "<h1>Slow sourdough, baked for one morning a week.</h1>", "sourdough bread pastry"),
    ("<title>TallyUp: split rent and bills</title><h1>Rent and bills, split without the group chat.</h1>", None),
    ("<title>QuoteForge: Quotes to Invoices</title><h1>Quote in two minutes. Get paid.</h1>", None),
    ("<title>Streakly: habit streaks</title><h1>Tick it off. Keep the chain unbroken.</h1>", None),
])
def test_only_photographable_subjects_get_a_query(page, query):
    assert photos.topic_query(page) == query


PAGE = """<!doctype html><html><head><title>Pawtrail</title><style>.wrap{max-width:1120px;margin:0 auto;padding:0 24px}</style></head>
<body><header><nav><a href="/">Pawtrail</a></nav></header><main>
<section class="hero"><div class="wrap"><h1>Your dog's walk, on the map.</h1><a class="btn" href="/book">Book a walk</a>
<div class="mock"><svg width="10" height="10"></svg></div></div></section>
<section><h2>How it works</h2><p>Book.</p></section><section><h2>Live</h2><p>Track.</p></section>
<section><h2>Photos</h2><p>See.</p></section><section><h2>Price</h2><p>$9.</p></section></main>
<footer><p>Pawtrail</p></footer></body></html>"""


def test_photos_go_right_after_the_hero_and_keep_the_mock():
    page, info = photos.add_photos(PAGE, PAGE)
    hero_end, first = page.index("</section>"), page.index("<figure")
    assert hero_end < first < page.index("How it works")
    assert '<div class="mock">' in page and page.count("<figure") == 3 and len(info["photos"]) == 3
    imgs = page.split("<img")[1:]
    assert 'loading="eager"' in imgs[0] and all('loading="lazy"' in i for i in imgs[1:])
    assert all('width="' in i and 'height="' in i and 'src="https://' in i for i in imgs)
    assert 'alt="Walking Dog"' in imgs[0] and "object-fit:cover" in page and "width:min(1072px" in page
    assert page.count("<figcaption data-polira-credit>") == 3
    assert any("stock photos" in n for n in info["needs_human"]) and info["fixed"]


def test_no_photos_for_an_abstract_page_and_a_note_when_the_library_fails(monkeypatch):
    saas = PAGE.replace("Your dog's walk, on the map.", "Rent and bills, split.").replace("<title>Pawtrail", "<title>TallyUp")
    assert photos.add_photos(saas, saas) == (saas, {"photos": [], "fixed": [], "needs_human": []})

    def boom(query, timeout):
        raise urllib.error.URLError("down")
    monkeypatch.setattr(photos, "_get", boom)
    page, info = photos.add_photos(PAGE, PAGE)
    assert page == PAGE and info["photos"] == [] and "did not answer" in info["needs_human"][0]


def test_decorate_adds_photos_to_an_engine_result():
    out = photos.decorate({"html": PAGE, "fixed": ["a"], "needs_human": []}, PAGE)
    assert len(out["photos"]) == 3 and out["fixed"][0] == "a" and "<figure" in out["html"]
    assert set(out["photos"][0]) == {"url", "creator", "license", "license_url", "source_url"}
