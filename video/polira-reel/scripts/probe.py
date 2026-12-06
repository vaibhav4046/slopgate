from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(args=["--mute-audio"])
    pg = b.new_page(viewport={"width":1440,"height":900})
    pg.goto("https://slopgate-ten.vercel.app", wait_until="networkidle")
    print(pg.title())
    for el in pg.query_selector_all("input,textarea,button,h1,h2"):
        print(el.evaluate("e=>e.tagName+' | '+(e.id||'')+' | '+(e.getAttribute('placeholder')||'')+' | '+e.innerText.slice(0,60)+' | y='+Math.round(e.getBoundingClientRect().top+scrollY)"))
    print(pg.evaluate("document.body.scrollHeight"))
    b.close()
