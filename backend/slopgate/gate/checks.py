"""Deterministic checks over rendered facts. Each returns Finding dicts.

Rule IDs that mirror a published rule keep that rule's id and name its
source (see data/rule-modules.json + docs/CREDITS.md). Detector code here
is original; nothing is copied from those projects.
"""
# slopgate: ignore-file (defines the patterns it scans for)
from __future__ import annotations

import re

OVERUSED_FONTS = {"inter", "roboto", "poppins", "montserrat", "open sans", "geist", "plus jakarta sans",
                  "space grotesk", "dm sans", "manrope", "outfit", "fraunces", "lato"}
DEFAULT_STACKS = {"system-ui", "-apple-system", "arial", "helvetica", "helvetica neue", "segoe ui",
                  "sans-serif", "times new roman", "serif", "ui-sans-serif", "blinkmacsystemfont"}
BUZZ = ("unlock the power", "elevate your", "seamless", "seamlessly", "leverage", "game-changer", "game changer",
        "revolutionize", "revolutionise", "cutting-edge", "next-generation", "next-gen", "supercharge",
        "streamline", "empower", "world-class", "enterprise-grade", "best-in-class", "in today's fast-paced",
        "take your .{1,20} to the next level", "unleash", "harness the power", "reimagine", "delve",
        "tapestry", "navigate the landscape", "robust and scalable", "all-in-one platform", "transform the way")
STUB_LINK_ERROR_AT = 3
# Unfinished copy: blocks. A demo email or a roadmap's "coming soon" can be deliberate on a real product page: warns.
PLACEHOLDER = re.compile(r"(?i:lorem ipsum|dolor sit amet|your (?:text|title|name|company) here|john doe|jane doe|"
                         r"sample text|acme (?:corp|inc))|\bTODO\b|\bFIXME\b")
PLACEHOLDER_SOFT = re.compile(r"(?i:[\w.+-]+@example\.(?:com|org)|coming soon|placeholder)")
CADENCE = re.compile(r"(?:^|[.\n]\s*)(?:No [A-Za-z ]{2,20}\. (?:No|Just) [A-Za-z ]{2,20}\.|[A-Z][a-z]+\. [A-Z][a-z]+\. [A-Z][a-z]+\.)")
NOT_X_ITS_Y = re.compile(r"\b(?:it'?s not|not just|more than just|isn'?t just)\b[^.\n]{3,60}[,;—-]\s*(?:it'?s|but)\b", re.I)

# rule id -> (source, category). 'slopgate' = original to this project.
META = {
    "page-crash": ("slopgate", "integrity"), "http-error": ("slopgate", "integrity"), "site-blocked": ("slopgate", "integrity"),
    "script-error": ("impeccable", "integrity"), "broken-image": ("impeccable", "integrity"),
    "stub-link": ("slopgate", "integrity"), "placeholder-text": ("slopgate", "integrity"),
    "mobile-overflow": ("impeccable", "hygiene"), "missing-h1": ("slopgate", "hygiene"),
    "missing-title": ("slopgate", "hygiene"), "missing-meta-description": ("slopgate", "hygiene"),
    "missing-og-image": ("slopgate", "hygiene"), "missing-favicon": ("slopgate", "hygiene"),
    "missing-lang": ("web-design-guidelines", "hygiene"), "missing-viewport": ("slopgate", "hygiene"),
    "console-errors": ("slopgate", "integrity"), "failed-requests": ("slopgate", "integrity"),
    "asset-mime-mismatch": ("slopgate", "integrity"),
    "missing-alt": ("web-design-guidelines", "a11y"), "unlabeled-input": ("web-design-guidelines", "a11y"),
    "empty-button": ("web-design-guidelines", "a11y"), "low-contrast": ("impeccable", "a11y"),
    "tiny-text": ("impeccable", "a11y"), "skipped-heading": ("impeccable", "a11y"),
    "line-length": ("impeccable", "quality"), "flat-type-hierarchy": ("impeccable", "slop"),
    "overused-font": ("impeccable", "slop"), "default-font-stack": ("slopgate", "slop"),
    "ai-color-palette": ("impeccable", "slop"), "gradient-text": ("impeccable", "slop"),
    "dark-glow": ("impeccable", "slop"), "radial-halo": ("impeccable", "slop"), "side-tab": ("impeccable", "slop"),
    "pulsing-dot": ("impeccable", "slop"), "marquee": ("impeccable", "slop"), "nested-cards": ("impeccable", "slop"),
    "icon-tile-stack": ("impeccable", "slop"), "hero-eyebrow-chip": ("impeccable", "slop"),
    "identical-card-grid": ("slopgate", "slop"), "centered-two-cta-hero": ("slopgate", "slop"),
    "no-product-visual": ("slopgate", "slop"), "layout-template-fingerprint": ("slopgate", "slop"),
    "marketing-buzzword": ("impeccable", "copy"), "em-dash-overuse": ("impeccable", "copy"),
    "aphoristic-cadence": ("impeccable", "copy"), "not-x-its-y": ("slopgate", "copy"),
    "no-loading-or-error-state": ("slopgate", "quality"), "banned-phrase": ("rule-modules", "copy"),
}


def _dials() -> dict:
    """design_dials from the combined rule modules (banned phrases, overused fonts). {} if absent."""
    global _DIALS
    if _DIALS is None:
        import json
        from pathlib import Path
        f = Path(__file__).resolve().parents[2] / "data" / "rule-modules.json"
        _DIALS = json.loads(f.read_text(encoding="utf8")).get("design_dials", {}) if f.is_file() else {}
        # monospace is a legitimate choice for developer tools: not a generation default
        OVERUSED_FONTS.update(x.lower() for x in _DIALS.get("fonts_overused", []) if "mono" not in x.lower())
    return _DIALS


_DIALS = None


def F(rule: str, severity: str, message: str, evidence=None) -> dict:
    src, cat = META[rule]
    return {"rule": rule, "source": src, "category": cat, "severity": severity, "message": message,
            "evidence": evidence if evidence is not None else []}


def _tells(f: dict) -> list[str]:
    t = []
    h = f.get("hero", {})
    if f.get("identicalCardGrids"): t.append("identical-card-grid")
    if f.get("iconTileStacks", 0) >= 2: t.append("icon-tile-stack")
    if h.get("eyebrow"): t.append("hero-eyebrow-chip")
    if h.get("centered") and h.get("twoCtas"): t.append("centered-two-cta-hero")
    if not f.get("hasProductVisual"): t.append("no-product-visual")
    if f.get("fontSizeSteps", 9) <= 3: t.append("flat-type-hierarchy")
    if f.get("violetGradientStops"): t.append("ai-color-palette")
    for k, r in (("gradientText", "gradient-text"), ("glowShadows", "dark-glow"), ("radialHalos", "radial-halo"),
                 ("sideTabs", "side-tab"), ("pulsingDots", "pulsing-dot"), ("marquees", "marquee"), ("nestedCards", "nested-cards")):
        if f.get(k): t.append(r)
    return t


def check_rendered(r: dict, strict_tells: int = 5, template_blocks: bool = False) -> list[dict]:
    f, rt, ov = r["facts"], r["runtime"], r["overflow"]
    out: list[dict] = []
    st = rt.get("main_status")
    if st in (401, 403, 429):
        return [F("site-blocked", "warn", f"The site answered HTTP {st} to an automated browser, so its real page was never rendered. "
                                          "No verdict is possible from this load.", [st])]
    if st and st >= 400: out.append(F("http-error", "error", f"Main document returned HTTP {st}.", [st]))
    if rt["page_errors"]: out.append(F("script-error", "error", "Uncaught script exception while loading.", rt["page_errors"][:3]))
    if rt.get("mime_mismatch"):
        # it breaks the page only if the page is empty; a stray tracker or beacon URL answering HTML on a rendered page is noise
        out.append(F("asset-mime-mismatch", "error" if f.get("textChars", 0) < 200 else "warn", "A script or stylesheet URL returned HTML. The server's catch-all route (SPA fallback or a wrong static root) is swallowing real files, so the app ships blank.", rt["mime_mismatch"][:4]))
    if rt["console_errors"]: out.append(F("console-errors", "warn", f"{len(rt['console_errors'])} console error(s).", rt["console_errors"][:3]))
    if rt["failed_requests"]: out.append(F("failed-requests", "warn", f"{len(rt['failed_requests'])} request(s) failed (4xx/5xx).", rt["failed_requests"][:4]))
    if f.get("textChars", 0) < 40: out.append(F("page-crash", "error", "Page shows fewer than 40 characters of visible text (blank, crashed, login-walled, or nearly empty).", [f.get("textChars", 0)]))
    if f.get("brokenImgs"): out.append(F("broken-image", "error", f"{f['brokenImgs']} image(s) failed to load.", [f["brokenImgs"]]))
    if f.get("stubLinks"):
        n_stub = len(f["stubLinks"])
        out.append(F("stub-link", "error" if n_stub >= STUB_LINK_ERROR_AT else "warn",
                     f"{n_stub} visible link(s) go nowhere (href=\"#\" / empty)."
                     + ("" if n_stub >= STUB_LINK_ERROR_AT else " One or two are often script-driven controls, so this does not block."), f["stubLinks"][:6]))
    m = PLACEHOLDER.search(f.get("text", ""))
    soft = None if m else PLACEHOLDER_SOFT.search(f.get("text", ""))
    if m: out.append(F("placeholder-text", "error", "Placeholder or unfinished copy on the page.", [m.group(0)]))
    elif soft: out.append(F("placeholder-text", "warn", "Sample-looking text (demo email, 'coming soon', 'placeholder'); deliberate on many real pages, so it does not block.", [soft.group(0)]))
    if ov.get(390) or ov.get(768): out.append(F("mobile-overflow", "error", "Page scrolls sideways at phone/tablet width.", [f"{w}px wide" for w, v in ov.items() if v] + [c for w in sorted(r.get("overflow_culprits", {})) for c in r["overflow_culprits"][w][:3]]))
    if not f.get("h1Count"): out.append(F("missing-h1", "warn", "No visible <h1>: first sentence of who-it-is-for has no anchor.", []))
    if not f.get("title"): out.append(F("missing-title", "warn", "Empty <title>.", []))
    if not f.get("metaDescription"): out.append(F("missing-meta-description", "warn", "No meta description.", []))
    if not f.get("ogImage"): out.append(F("missing-og-image", "warn", "No og:image: shared links show a blank card.", []))
    if not f.get("favicon"): out.append(F("missing-favicon", "warn", "No favicon link.", []))
    if not f.get("lang"): out.append(F("missing-lang", "advisory", "<html> has no lang attribute.", []))
    if not f.get("viewportMeta"): out.append(F("missing-viewport", "warn", "No viewport meta: mobile layout will be desktop-scaled.", []))
    if f.get("imgNoAlt"): out.append(F("missing-alt", "warn", f"{f['imgNoAlt']} image(s) with no alt attribute.", []))
    if f.get("unlabeledInputs"): out.append(F("unlabeled-input", "warn", f"{f['unlabeledInputs']} form control(s) without a label.", []))
    if f.get("emptyButtons"): out.append(F("empty-button", "warn", f"{f['emptyButtons']} button/link(s) with no accessible name.", []))
    if f.get("lowContrastShare", 0) > .12: out.append(F("low-contrast", "warn", f"{f['lowContrastShare']:.0%} of sampled text fails WCAG AA contrast.", []))
    if f.get("tinyTextShare", 0) > .08: out.append(F("tiny-text", "advisory", f"{f['tinyTextShare']:.0%} of text is under 12px.", []))
    hs = f.get("headings", [])
    if any(b - a > 1 for a, b in zip(hs, hs[1:])): out.append(F("skipped-heading", "advisory", "Heading levels skip (e.g. h1 → h3).", hs[:12]))
    if f.get("longLineShare", 0) > .4: out.append(F("line-length", "advisory", "Most paragraphs run past ~95 characters per line.", []))

    _dials()
    fonts = [n.lower() for n, _ in f.get("fonts", [])[:2]]
    over = [n for n in fonts if n in OVERUSED_FONTS]
    if over: out.append(F("overused-font", "warn", f"Top font(s) are the generation defaults: {', '.join(over)}.", over))
    if fonts and all(n in DEFAULT_STACKS for n in fonts): out.append(F("default-font-stack", "warn", "Only browser default fonts: no typographic decision was made.", fonts))

    tells = _tells(f)
    detail = {"identical-card-grid": f.get("gridSamples"), "hero-eyebrow-chip": [f.get("hero", {}).get("eyebrowText")],
              "centered-two-cta-hero": f.get("hero", {}).get("ctas")}
    msgs = {"identical-card-grid": "3+ same-shaped cards in a row (the three-feature-cards template).",
            "icon-tile-stack": "Rounded icon tile above a heading, repeated.", "hero-eyebrow-chip": "Tiny label/pill above the hero headline.",
            "centered-two-cta-hero": "Centered hero with exactly two CTA buttons.", "no-product-visual": "No product screenshot, demo or large visual above or below the fold.",
            "flat-type-hierarchy": "Three or fewer distinct text sizes: no real type scale.", "ai-color-palette": "Violet/purple gradient stops.",
            "gradient-text": "Gradient-filled text.", "dark-glow": "Coloured glow shadows.", "radial-halo": "Radial gradient halo behind content.",
            "side-tab": "Accent bar down one side of a rounded box.", "pulsing-dot": "Decorative pulsing dot.", "marquee": "Auto-scrolling marquee.",
            "nested-cards": "Cards inside cards."}
    for t in tells:
        out.append(F(t, "advisory", msgs[t], detail.get(t) or []))
    n = len(tells) + len(over)
    if n >= strict_tells:
        out.append(F("layout-template-fingerprint", "error" if template_blocks else "warn",
                     f"{n} template tells together ({', '.join(tells + over)}): reads as the default generated page."
                     + ("" if template_blocks else " Style advice only by default: 4 of 30 well-made real sites also reach this count (docs/CONTROL-RESULTS.json)."),
                     tells + over))
    elif n >= 3:
        out.append(F("layout-template-fingerprint", "warn", f"{n} template tells together.", tells + over))

    if f.get("interactive", {}).get("forms") and not (f.get("states", {}).get("loading") or f.get("states", {}).get("error")):
        out.append(F("no-loading-or-error-state", "advisory", "Form present but no loading/error state visible in the page.", []))
    out.extend(check_copy(f.get("text", "")))
    return out


def check_copy(text: str) -> list[dict]:
    out: list[dict] = []
    low = text.lower()
    hits = sorted({b for b in BUZZ if re.search(b, low)})
    if hits: out.append(F("marketing-buzzword", "warn" if len(hits) >= 3 else "advisory", f"Generic marketing phrases: {', '.join(hits[:6])}.", hits[:8]))
    phrases = sorted({p for p in _dials().get("copy_banned_phrases", []) if len(p) > 3 and p.lower() in low and p.lower() not in hits})
    if phrases: out.append(F("banned-phrase", "warn" if len(phrases) >= 3 else "advisory", f"{len(phrases)} phrase(s) from the combined ban list: {', '.join(phrases[:6])}.", phrases[:10]))
    words = max(1, len(re.findall(r"\w+", text)))
    dashes = text.count("—") + text.count(" – ")
    if words > 80 and dashes >= 3 and dashes / words * 100 > 0.9: out.append(F("em-dash-overuse", "advisory", f"{dashes} em-dashes in {words} words (AI cadence).", [dashes]))
    if len(CADENCE.findall(text)) >= 2: out.append(F("aphoristic-cadence", "warn", "Repeated 'X. No Y. Just Z.' punchline cadence.", CADENCE.findall(text)[:3]))
    if len(NOT_X_ITS_Y.findall(text)) >= 2: out.append(F("not-x-its-y", "warn", "Repeated \"it's not X, it's Y\" framing.", [m for m in NOT_X_ITS_Y.findall(text)][:3] or [""]))
    return out
