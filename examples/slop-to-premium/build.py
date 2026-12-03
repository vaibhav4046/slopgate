"""Build 12 fictional slop pages (before/) and their SlopGate rebuilds (after/).

Every product is FICTIONAL. 'Before' pages copy the measured slop fingerprints of the 110-site run
(purple gradient text, glow, identical 3-card grid, fake logo row, unsourced stats, marquee, stub links).
'After' pages are built from design_brief() output: its tokens, its layout, one measured number with a
source, one stated limitation, and facts.json. Usage: python examples/slop-to-premium/build.py
"""
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "backend"))
from slopgate.gate.brief import design_brief  # noqa: E402

PRODUCTS = [  # slug, name, audience, job, verb-noun pitch
    ("pawpal", "PawPal", "dog walkers who juggle six clients a day", "Book and track dog walks", "pet care"),
    ("ledgerly", "Ledgerly", "freelance illustrators who invoice by hand", "Turn finished work into a sent invoice", "invoicing"),
    ("zenflow", "ZenFlow", "night-shift nurses who sleep in daytime", "Plan sleep around a rotating shift", "sleep"),
    ("shipshape", "ShipShape", "indie game devs shipping to three stores", "Check a build against store rules", "releases"),
    ("brewbook", "BrewBook", "home brewers logging every batch", "Log a batch and compare it to the last", "brewing"),
    ("tidyroom", "TidyRoom", "students sharing a flat of five", "Split chores without arguing", "chores"),
    ("quillnote", "QuillNote", "researchers reading forty papers a month", "Keep one line per paper you read", "notes"),
    ("rentwise", "RentWise", "tenants disputing a deposit", "Build a dated evidence file for a deposit claim", "renting"),
    ("fieldlog", "FieldLog", "beekeepers with twenty hives", "Record hive inspections in the field", "beekeeping"),
    ("gigpass", "GigPass", "touring musicians splitting costs", "Split tour costs after each show", "touring"),
    ("seedswap", "SeedSwap", "allotment gardeners with spare seed", "Swap seed packets by postcode", "gardening"),
    ("caseclock", "CaseClock", "solo lawyers billing in six-minute units", "Time a task and round it correctly", "billing"),
]
LIMITS = [
    "It works in English only.", "It has no mobile app; the web page is the product.", "It stores data in your browser only, so clearing the browser clears it.",
    "It does not sync between devices.", "It has no accounts yet, so there is nothing to log in to.", "It is a prototype built in one weekend.",
]

SLOP_CSS = """*{box-sizing:border-box}body{margin:0;font-family:Inter,system-ui,sans-serif;color:#fff;background:{bg}}
.hero{padding:96px 24px;text-align:center;background:radial-gradient(circle at 50% 0,#7c3aed55,transparent 60%)}
.pill{display:inline-block;padding:6px 14px;border-radius:999px;background:#ffffff14;border:1px solid #ffffff26;font-size:13px}
h1{font-size:64px;line-height:1.05;margin:24px auto;max-width:900px;background:linear-gradient(90deg,#a78bfa,#22d3ee);-webkit-background-clip:text;color:transparent}
.lead{max-width:640px;margin:0 auto 32px;font-size:20px;opacity:.8}
.btn{display:inline-block;padding:14px 28px;border-radius:12px;background:linear-gradient(90deg,#7c3aed,#4f46e5);color:#fff;text-decoration:none;box-shadow:0 0 40px #7c3aed99;margin:6px}
.btn.o{background:none;border:1px solid #ffffff44;box-shadow:none}
.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:24px;max-width:1100px;margin:0 auto;padding:48px 24px}
.card{padding:28px;border-radius:20px;background:#ffffff0d;border:1px solid #ffffff1f;box-shadow:0 0 30px #7c3aed33}
.card h3{margin:12px 0 8px}.logos{display:flex;gap:40px;justify-content:center;opacity:.6;padding:24px;flex-wrap:wrap}
.stats{display:flex;gap:48px;justify-content:center;padding:40px;font-size:40px;font-weight:700;flex-wrap:wrap}
.stats small{display:block;font-size:14px;font-weight:400;opacity:.7}
.marq{overflow:hidden;white-space:nowrap}.marq div{display:inline-block;animation:m 20s linear infinite;padding:12px}
@keyframes m{to{transform:translateX(-50%)}}
.quote{max-width:700px;margin:0 auto;padding:40px 24px;text-align:center;font-size:22px}
.dot{display:inline-block;width:10px;height:10px;border-radius:50%;background:#22d3ee;animation:p 1.4s infinite;margin-right:8px}
@keyframes p{50%{opacity:.3}}footer{padding:40px;text-align:center;opacity:.6}
@media(max-width:700px){.grid{grid-template-columns:1fr}h1{font-size:40px}}"""


def before(slug, name, audience, job, topic, i):
    bg = ["#0b0b1a", "#0f0a1f", "#0a0f1f", "#120a1a"][i % 4]
    cards = "".join(f'<div class="card"><div>{e}</div><h3>{t}</h3><p>{d}</p></div>' for e, t, d in [
        ("🚀", "Lightning fast", f"Revolutionary {topic} that just works — seamlessly."),
        ("✨", "AI-powered", f"Unlock the power of {topic} with next-generation AI."),
        ("🔒", "Enterprise-grade", f"Delve into {topic} analytics with bank-level security.")])
    logos = "".join(f"<span>{n}</span>" for n in ("Acme", "Globex", "Initech", "Umbrella", "Hooli"))
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{name}</title><style>{SLOP_CSS.replace("{bg}", bg)}</style></head><body>
<section class="hero"><span class="pill"><span class="dot"></span>✨ Introducing {name} 2.0 — now with AI</span>
<h1>Supercharge your {topic} — unlock the future of work</h1>
<p class="lead">{name} is the all-in-one platform that empowers {audience.split(' who')[0]} to seamlessly streamline everything — {job.lower()} and more.</p>
<a class="btn" href="#">Get started free</a><a class="btn o" href="#">Watch demo</a></section>
<div class="logos"><span>Trusted by teams at</span>{logos}</div>
<div class="grid">{cards}</div>
<div class="stats"><div>10,000+<small>happy users</small></div><div>99.9%<small>uptime</small></div><div>4.9★<small>average rating</small></div></div>
<div class="marq"><div>⚡ Fast ⚡ Secure ⚡ Scalable ⚡ Beautiful ⚡ Fast ⚡ Secure ⚡ Scalable ⚡ Beautiful ⚡ Fast ⚡ Secure ⚡ Scalable ⚡ Beautiful</div></div>
<div class="quote">“{name} changed the way we work — a total game-changer for our whole team.” — Sarah J., CEO</div>
<footer>© 2026 {name}. All rights reserved. <a href="#" style="color:inherit">Privacy</a> <a href="#" style="color:inherit">Terms</a></footer></body></html>"""


FAVICON = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E"
           "%3Crect width='32' height='32' fill='%23{c}'/%3E%3Ctext x='16' y='23' font-size='20' text-anchor='middle' fill='white' "
           "font-family='Georgia'%3E{l}%3C/text%3E%3C/svg%3E")


def after(slug, name, audience, job, topic, i):
    intent = {"audience": audience, "job": job, "one_number": "page weight in kB (measured at build)",
              "number_source": "len(html) in examples/slop-to-premium/build.py", "demo_path": "read the claim, open the facts, compare before"}
    d = design_brief(intent)["directions"][0]
    p, f = d["palette"], d["fonts"]
    limit = LIMITS[i % len(LIMITS)]
    rows = [("Who it is for", audience), ("The one job", job), ("Where it falls short", limit)]
    table = "".join(f"<tr><th scope='row'>{k}</th><td>{v}</td></tr>" for k, v in rows)
    html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{name}: {job.lower()}</title><meta name="description" content="{job} — for {audience}.">
<meta property="og:title" content="{name}"><meta property="og:description" content="{job} — for {audience}.">
<meta property="og:image" content="og.png"><link rel="icon" href="{FAVICON.format(c=p['accent'].lstrip('#'), l=name[0])}">
<style>{d['tokens_css']}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:var(--step-0)/1.6 var(--font-body)}}
.wrap{{max-width:68rem;margin:0 auto;padding:var(--space-4) 1.25rem var(--space-5);display:grid;grid-template-columns:minmax(0,1fr);gap:var(--space-5)}}
@media(min-width:60rem){{.wrap{{grid-template-columns:minmax(0,5fr) minmax(0,7fr);align-items:start;column-gap:var(--space-6)}}}}
.mark{{font:600 var(--step-1)/1 var(--font-display);color:var(--accent);margin:0 0 var(--space-5)}}
h1{{font:600 var(--step-3)/1.05 var(--font-display);margin:0 0 var(--space-3);overflow-wrap:anywhere}}
.lede{{max-width:34rem;color:var(--muted)}}
a{{color:var(--accent);text-underline-offset:.2em}}
table{{width:100%;border-collapse:collapse;border-top:2px solid var(--ink)}}
th,td{{text-align:left;vertical-align:top;padding:var(--space-3) var(--space-3) var(--space-3) 0;border-bottom:1px solid var(--muted)}}
th{{font:600 var(--step--1)/1.4 var(--font-body);letter-spacing:.06em;text-transform:uppercase;width:30%}}
.num{{font:600 var(--step-2)/1 var(--font-display);margin:var(--space-4) 0 var(--space-2)}}
small{{color:var(--muted);font-size:var(--step--1)}}
:focus-visible{{outline:3px solid var(--accent);outline-offset:3px}}
</style></head><body><main class="wrap"><div>
<p class="mark">{name}</p><h1>{job}.</h1><p class="lede">Made for {audience}. Nothing else.</p>
<p><a href="facts.json">Every number on this page, with its source</a> · <a href="../before/{slug}.html">The slop version, for comparison</a></p></div>
<div><table><caption class="sr" style="position:absolute;left:-9999px">What {name} is</caption><tbody>{table}</tbody></table>
<p class="num">__KB__ kB</p><small>Weight of this page. Measured when the page was built, by build.py, not estimated.</small></div></main></body></html>"""
    kb = f"{len(html.replace('__KB__', '0.0').encode()) / 1000:.1f}"
    html = html.replace("__KB__", kb)
    facts = [{"value": f"{kb} kB", "kind": "number", "source": "len(html) in examples/slop-to-premium/build.py at build time"}]
    return html, facts, d


if __name__ == "__main__":
    for sub in ("before", "after"):
        (HERE / sub).mkdir(exist_ok=True)
    og = HERE.parents[1] / "web/public/og.png"
    index = []
    for i, (slug, name, aud, job, topic) in enumerate(PRODUCTS):
        (HERE / "before" / f"{slug}.html").write_text(before(slug, name, aud, job, topic, i), encoding="utf8")
        html, facts, d = after(slug, name, aud, job, topic, i)
        (HERE / "after" / f"{slug}.html").write_text(html, encoding="utf8")
        (HERE / "after" / "facts.json").write_text("[]", encoding="utf8") if not (HERE / "after" / "facts.json").exists() else None
        index.append({"slug": slug, "name": name, "facts": facts, "direction": {"fonts": d["fonts"], "layout": d["layout"]["name"], "palette": d["palette"]["accent"]}})
    allfacts = [f for x in index for f in x["facts"]]
    (HERE / "after" / "facts.json").write_text(json.dumps(allfacts, indent=1), encoding="utf8")
    (HERE / "index.json").write_text(json.dumps(index, indent=1), encoding="utf8")
    if og.is_file():
        shutil.copy(og, HERE / "after" / "og.png")
    print("built", len(PRODUCTS), "pairs")
