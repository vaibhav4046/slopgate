"""check_site's inner loop for pages built from a design_brief: findings, pass number and a SURGICAL delta.

A delta item names the failing rule, where it is, what to do, and the exact tokens from the page's own genome:
css to append after the page's CSS, rules to rewrite (replace: [old, new] pairs found in the page source) and
elements to delete (remove: a selector). Never "make it better": in our control a blind second pass made pages
worse (19.9 -> 22.5 findings), so the agent gets edits it can apply mechanically, and stops after MAX_PASSES.
"""
from __future__ import annotations

import threading
import re

from . import genome as G
from .brief import MAX_PASSES, decode, lint_rating, tokens
from .canon import allowed_rules
from .styles import FONTS, STYLES

MAX_STYLE_CHARS = 60_000  # per <style> block; the scan below is linear, this only bounds the work
_STYLE = re.compile(r"<style\b[^>]*>(.*?)</style>", re.S | re.I)
_HEADING_SEL = re.compile(r"\bh[1-3]\b|title|display|heading|hero", re.I)
_OUTLINE_OFF = re.compile(r"outline\s*:\s*(?:none|0(?:px)?)\s*(?:!important)?\s*;?", re.I)
_GENERIC = {"serif", "sans-serif", "monospace", "cursive", "fantasy", "inherit", "initial", "unset"}
REDUCE = ("@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important;"
          "scroll-behavior:auto!important}}")
A11Y_DO = {  # markup fixes: the replace pairs carry the exact tags, this line says what they do
    "label-in-name": "delete the aria-label that hides the visible text (each replace below is one tag)",
    "scrollable-focusable": 'make each scrolling box keyboard-reachable: tabindex="0" role="region" and an aria-label',
    "aria-naming-prohibited": 'give each labelled div/span role="img" so its aria-label is read out',
}


def _rules(html: str):
    """(selector, body) for every innermost CSS rule in the page's <style> blocks, in source order."""
    for block in _STYLE.findall(html or ""):
        block = block[:MAX_STYLE_CHARS]
        start = 0  # where the current selector begins: just after the last brace seen
        while True:
            open_at = block.find("{", start)
            if open_at < 0:
                break
            close_at = block.find("}", open_at + 1)
            if close_at < 0:
                break
            inner_open = block.find("{", open_at + 1, close_at)
            if inner_open >= 0:  # an at-rule wrapper (@media ...): step inside it
                start = open_at + 1
                continue
            sel = block[start:open_at].rsplit("}", 1)[-1].strip()  # drop closers of wrapping at-rules
            if sel:
                yield sel, block[open_at + 1:close_at]
            start = close_at + 1


def _first(stack: str) -> str:
    return stack.split(",")[0].strip().strip("\"'").lower()


def font_edits(html: str, t: dict) -> list[list[str]]:
    """[old rule, new rule] pairs: every font-family the brief did not choose becomes the brief's display or body stack."""
    f = t["fonts"]
    mine = {f["display"].lower(), f["body"].lower(), f["mono"].lower()}
    out = []
    for sel, body in _rules(html):
        m = re.search(r"font-family\s*:\s*([^;]+)", body)
        if not m or "var(" in m.group(1) or _first(m.group(1)) in mine | _GENERIC:
            continue
        mono = FONTS.get(_first(m.group(1)).title(), ("",))[0] == "mono" or "mono" in m.group(1).lower()
        stack = f["stacks"]["mono" if mono else "display" if _HEADING_SEL.search(sel) else "body"]
        old = f"{sel}{{{body}}}"
        out.append([old, old.replace(m.group(0), f"font-family:{stack}")])
    return out


def focus_edits(html: str) -> list[list[str]]:
    """[old, new] pairs deleting `outline: none` from :focus and global rules (a ring replaces it)."""
    out = []
    for sel, body in _rules(html):
        if _OUTLINE_OFF.search(body) and ":focus-visible" not in sel and (":focus" in sel or sel in ("*", "a", "button", "input")):
            old = f"{sel}{{{body}}}"
            out.append([old, f"{sel}{{{_OUTLINE_OFF.sub('', body)}}}"])
    return out


def _hero_selector(html: str) -> str:
    from .house import _hero, selector
    from .lint import Doc
    n = _hero(Doc(html or ""))
    return selector(n) if n is not None and n.tag not in ("#root", "body") else ".hero"


def _fix(rule: str, t: dict, html: str) -> dict:
    """{do, css, replace, remove} for one failing rule, in this genome's exact tokens. Empty when only words can fix it."""
    if rule in A11Y_DO:
        from .lint import Doc, a11y_edits
        return {"do": A11Y_DO[rule], "replace": a11y_edits(Doc(html or ""), rule)}
    p, f = t["palette"], t["fonts"]
    lh_d, _, lh_b = G.LAWS[f["law"]]
    fonts_do = f"use {f['display']} (headings) and {f['body']} (text); load them with: {f['link']}"
    table = {
        "contrast-aa": (f"text {p['ink']} on {p['bg']}, headings {p['heading']}, links {p['link']}",
                        f"body{{color:{p['ink']};background-color:{p['bg']}}}p,li,span,small,figcaption,label{{color:inherit}}"
                        f"h1,h2,h3{{color:{p['heading']}}}a{{color:{p['link']}}}"),
        "warm-offwhite-bg": (f"page background {p['bg']}, text {p['ink']}", f"body{{background-color:{p['bg']};color:{p['ink']}}}"),
        "italic-accent-headline": ("set the headline upright (drop the <em>/<i>, or keep it upright)",
                                   "h1 em,h1 i,h2 em,h2 i{font-style:normal;color:inherit}"),
        "focus-visible": (f"a 3px {p['accent']} ring on every focusable element; delete the outline:none rules",
                          f":focus-visible{{outline:3px solid {p['accent']};outline-offset:3px}}"),
        "reduced-motion": ("switch motion off for people who ask", REDUCE),
        "interaction-states": (f"hover {p['fill_hover']}, pressed 1px down",
                               f".btn:hover,button:hover{{background-color:{p['fill_hover']}}}.btn:active,button:active"
                               "{transform:translate3d(0,1px,0)}"),
        "text-wrap-pretty": ("pretty-wrap paragraphs", "p,li{text-wrap:pretty}"),
        "heading-balance": ("balance headline lines", "h1,h2,h3{text-wrap:balance}"),
        "contrast-forced-colors": ("support high-contrast modes", f"@media (prefers-contrast:more){{body{{color:{p['ink']}}}}}"
                                   "@media (forced-colors:active){.btn,button{border:1px solid ButtonText}}"),
        "line-length": ("cap the measure", "p,li{max-width:65ch}"),
        "measure-range": ("cap the measure", "p,li{max-width:65ch}"),
        "body-size": ("body text from the brief's scale", "body{font-size:clamp(1rem,.95rem + .25vw,1.125rem)}"),
        "line-height": (f"body line-height {lh_b}, headings {lh_d}", f"body,p,li{{line-height:{lh_b}}}h1,h2,h3{{line-height:{lh_d}}}"),
        "hero-size": ("h1 no larger than 6rem", "h1{font-size:clamp(2.5rem,1.6rem + 4.5vw,6rem)}"),
        # display only on links: a display on button/[class*=btn] beat .menu-btn{display:none} in round 4 pages
        "tap-targets": ("every control at least 44px high", "a.btn,nav a{display:inline-flex;align-items:center}"
                        "a.btn,button,nav a,[class*=btn]{min-height:44px}"),
        "glow-shadow": ("the brief's depth instead of glow", f".card,.btn,[class*=card]{{box-shadow:{STYLES[t['genome']['lineage']]['depth']}}}"),
        "scroll-reveal": ("reveal sections as they scroll in (paste as is)", None),
    }
    table["fluency-leading"] = table["line-height"]
    table["fitts-primary"] = table["tap-targets"]
    if rule in ("overused-font", "default-font", "default-font-stack", "font-count"):
        return {"do": fonts_do, "css": f"body{{font-family:{f['stacks']['body']}}}h1,h2,h3{{font-family:{f['stacks']['display']}}}",
                "replace": font_edits(html, t)}
    if rule == "focus-visible":
        do, css = table[rule]
        return {"do": do, "css": css, "replace": focus_edits(html)}
    if rule == "hero-whitespace":
        return {"do": "room above the headline and below the hero",
                "css": f"{_hero_selector(html)}{{padding-block:clamp(3rem,6vw,6rem) clamp(4rem,7vw,8rem)}}"}
    if rule == "scroll-reveal":
        from .recipes import RECIPES
        return {"do": table[rule][0], "css": RECIPES["scroll-reveal"]["css"]}
    if rule in table:
        do, css = table[rule]
        return {"do": do, "css": css}
    return {}


def _item(rule: str, where, fallback: str, fix: dict) -> dict:
    return {"rule": rule, "where": "; ".join(str(e) for e in (where or [])[:2]), "do": fix.get("do") or fallback,
            "css": fix.get("css"), "replace": fix.get("replace") or [], "remove": fix.get("remove")}


def surgical_delta(html: str, t: dict, failed: list[dict], tells: list[dict]) -> list[dict]:
    """One item per failing rule: {rule, where, do, css, replace, remove}."""
    from .house import kicker_node, pill_pair_nodes, selector
    from .lint import Doc
    d = Doc(html or "")
    items = []
    for tell in tells:
        fix = _fix(tell["id"], t, html)
        if tell["id"] == "kicker-above-h1":
            n = kicker_node(d)
            sel = selector(n) if n is not None else None
            fix = {"do": f"delete the kicker element{f' ({sel})' if sel else ''}; move its fact into the line under the h1",
                   "remove": sel}
        elif tell["id"] == "pill-pair-hero":
            pair = pill_pair_nodes(d)
            sel = selector(pair[1]) if pair else None
            p = t["palette"]
            fix = {"do": f"keep one primary button; make the second ({sel}) a plain text link",
                   "css": (f"{sel}{{border:0;border-radius:0;background-color:transparent;box-shadow:none;padding-inline:0;"
                           f"color:{p['link']};text-decoration:underline;text-underline-offset:.25em}}") if sel and "." in sel else None}
        items.append(_item(tell["id"], tell["evidence"], tell["fix"], fix))
    seen = {i["rule"] for i in items}
    seen |= allowed_rules(t["genome"]["lineage"])  # what the style canon does on purpose (glow, poster type) is no finding
    for f in failed:
        if f["id"] in seen or (f["id"] == "hero-eyebrow" and "kicker-above-h1" in seen):
            continue
        fix = _fix(f["id"], t, html)
        if f["id"] == "hero-eyebrow":
            n = kicker_node(d)
            fix = {"do": "delete the label above the h1", "remove": selector(n) if n is not None else None}
        items.append(_item(f["id"], f.get("evidence"), f["fix"], fix))
    return items


_PASS_LOCK = threading.Lock()  # one process; across serverless instances the store read in sync() is the limit


def check_genome(html: str, genome_id: str, ledger=None, extra: list[dict] | None = None) -> dict:
    """Inner loop: findings, pass number, surgical delta from this genome's tokens. With a ledger: logs the pass's
    finding count and rewards the genome. Empty or placeholder image frames (frames.py) are always checked.
    extra: further delta items found elsewhere (content findings)."""
    from .house import house_tells
    from .lint import lint
    from .frames import frame_findings
    g, page_index, salt, cream = decode(genome_id)
    t = tokens(g, page_index, salt, cream)
    lint_r = lint(html or "")
    tells = house_tells(html or "", allow_bg=t["palette"]["bg"])
    delta = surgical_delta(html, t, lint_r["failed"], tells) + [
        {"replace": [], "remove": None, **f} for f in frame_findings(html)] + [
        {"replace": [], "remove": None, "css": None, **e} for e in (extra or [])]
    count = len(delta)
    previous: list[int] = []
    pass_no = 0
    genome_id = str(genome_id).strip().lower()  # one ledger key per genome, however the caller spells it
    if ledger is not None:
        with _PASS_LOCK:  # concurrent calls for one genome must get distinct pass numbers
            ledger.sync()  # another server instance may have issued this brief or logged earlier passes
            previous = [x for x in ledger.passes.get(genome_id, []) if x >= 0]
            pass_no = ledger.log_pass(genome_id, count)
        # Only genomes a brief actually issued earn rewards, and only for the first MAX_PASSES checks: a caller
        # cannot invent ids or loop one id to tilt the sampler.
        if genome_id in ledger.emitted and pass_no < MAX_PASSES:
            rating = max(1, lint_rating(lint_r["score"], len(tells)) - (1 if pass_no >= 2 else 0))
            ledger.reward(genome_id, g, rating)
            ledger.record_findings(genome_id, [i["rule"] for i in delta])
    done = count == 0 or pass_no + 1 >= MAX_PASSES
    return {"genome_id": genome_id, "pass": pass_no, "findings": count, "previous": previous, "score": lint_r["score"],
            "tells": tells, "delta": delta, "done": done, "max_passes": MAX_PASSES}


def apply_delta(html: str, delta: list[dict]) -> str:
    """What a careful agent does with a delta: rewrite the named rules, delete the named elements, append the css.
    Used by the tests and the benchmark harness; agents do the same by hand."""
    from .house import Doc
    for item in delta:
        for old, new in item.get("replace") or []:
            html = html.replace(old, new)
        sel = item.get("remove")
        if sel:
            d = Doc(html)
            tag, _, rest = sel.partition(".")
            classes = set(rest.split(".")) if rest else set()
            for n in d.nodes:
                if n.tag == tag.split("#")[0] and classes <= set(n.classes):
                    text = n.full_text()
                    html = re.sub(rf"<{n.tag}\b[^>]*>\s*{re.escape(text)}\s*</{n.tag}>", "", html, count=1)
                    break
    css = "".join(i["css"] for i in delta if i.get("css"))
    return html.replace("</head>", f"<style>{css}</style></head>", 1) if css else html


def check_text(r: dict) -> str:
    lines = [f"Genome {r['genome_id']}, pass {min(r['pass'] + 1, r['max_passes'])} of {r['max_passes']}: {r['findings']} findings "
             f"(design score {r['score']}/100, house-style tells: {len(r['tells'])})"
             + (f"; earlier passes: {' -> '.join(str(x) for x in r['previous'])}" if r["previous"] else "") + "."]
    if r["delta"]:
        lines.append("Surgical delta: apply exactly these edits and change nothing else (a blind rewrite made pages worse "
                     "in our control: 19.9 -> 22.5 findings). Put every css line in one <style> after your own CSS.")
        shown: dict[tuple, str] = {}
        for i in r["delta"]:
            key = (repr(i.get("replace")), i.get("remove"), i.get("css"))
            if any(key[1:]) or i.get("replace"):
                if key in shown:
                    lines.append(f"- {i['rule']}" + (f" at {i['where']}" if i["where"] else "") + f": same edit as {shown[key]}")
                    continue
                shown[key] = i["rule"]
            lines.append(f"- {i['rule']}" + (f" at {i['where']}" if i["where"] else "") + f": {i['do']}")
            lines += [f"  replace: {old!r} -> {new!r}" for old, new in i.get("replace") or []]
            if i.get("remove"):
                lines.append(f"  delete the element: {i['remove']}")
            if i.get("css"):
                lines.append(f"  css: {i['css']}")
    if r["done"]:
        lines.append(("Clean. " if not r["findings"] else f"Stop: {r['max_passes']} passes reached. ")
                     + f'Show the user the page, ask for 1-5 stars and send them with rate_design(genome_id="{r["genome_id"]}").')
    else:
        lines.append(f'Apply the delta, then call check_site again with genome_id="{r["genome_id"]}".')
    return "\n".join(lines)
