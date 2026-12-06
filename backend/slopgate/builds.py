"""Helpers for the hosted "fix my site" flow: ids, URLs, the response summary, and the plain text
an MCP agent reads. Pure functions, no I/O, so app.py stays about routes."""
from __future__ import annotations

import html as htmlmod
import re
import secrets
from datetime import datetime, timezone
from html.parser import HTMLParser

from .config import env, public_mode
from .taste import taste_score

DEFAULT_PUBLIC_URL = "https://slopgate-api.vercel.app"
BUILD_ID = re.compile(r"[0-9a-f]{12}")
STYLE_CODE = r"^[0-9a-f]{8}$"
TOP_FAILED = 5          # design failures in the REST summary
MAX_REMOVED_LINES = 8   # removed items in the agent text
MAX_ASK_LINES = 8
MAX_CHECK_SLOP = 15
MAX_CHECK_DESIGN = 20
MAX_WRITING_CHANGES = 20

LEARNING_STATEMENT = (
    "Each rating (1 to 5) is stored against the design direction of the build that was rated. "
    "Per direction we keep the count n and the sum of ratings; mean = sum / n. Before each rebuild "
    "those {n, sum} pairs are passed to the design engine as weights, which it uses to rank "
    "directions when it chooses one. It is a weighting from counted ratings, not a retrained model, "
    "and a direction with no ratings is neither favoured nor penalised. variation=N asks for the "
    "N-th alternative instead of the top pick."
)

FIX_NEXT = ("Give the user preview_url; ask them the needs_human questions; "
            "re-run with variation=N to get a different direction.")
CHECK_NEXT = ("Apply each fix to your own code, then call check_site again until no findings "
              "or failed checks are listed.")


def new_build_id() -> str:
    return secrets.token_hex(6)  # 12 hex chars, unguessable


def new_style_code() -> str:
    return secrets.token_hex(4)  # 8 hex chars, unguessable


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def public_base(request_base: str) -> str:
    """Absolute base for preview links: SLOPGATE_PUBLIC_URL, else this server when it runs locally,
    else the public default (a proxied host header on the live deployment is not trusted)."""
    base = env("PUBLIC_URL") or (DEFAULT_PUBLIC_URL if public_mode() else request_base)
    return base.rstrip("/")


def _failed(items) -> list[dict]:
    return [{"id": str(f.get("id", "")), "message": str(f.get("message", "")), "fix": str(f.get("fix", ""))}
            for f in (items or []) if isinstance(f, dict)]


def taste_of(html: str) -> dict | None:
    """The trained taste model's read of a page: {score 0-100 (higher = closer to the crafted pages it
    learned from), in_domain, top_reasons}. None when the model file is missing or unreadable."""
    try:
        t = taste_score(html or "")
    except (OSError, ValueError):
        return None
    return {"score": t["score"], "in_domain": t["in_domain"], "top_reasons": t["top_reasons"][:3]}


def _taste_line(before: dict | None, after: dict | None) -> str | None:
    if not after:
        return None

    def show(t: dict | None) -> str:
        return str(t["score"]) if t and t["in_domain"] else "n/a (under 80 words, outside what it learned from)"
    return (f"Taste model: {show(before)} -> {show(after)} (0 to 100, higher means closer to the crafted "
            "product pages it learned from; a trained resemblance score, not a beauty verdict).")


def summarize(result: dict, build_id: str, preview_url: str, variation: int, *, style: str,
              before_url: str | None, source_url: str | None,
              taste: tuple[dict | None, dict | None] = (None, None), mode: str = "new") -> dict:
    """The JSON the API returns for a build (never the html)."""
    design = result.get("design") or {}
    d_before, d_after = design.get("before") or {}, design.get("after") or {}
    direction = result.get("direction") or {}
    return {
        "id": build_id,
        "preview_url": preview_url,
        "before_url": before_url,
        "source_url": source_url,
        "style": style,
        "name": result.get("name"),
        "direction": {k: direction.get(k) for k in ("key", "label", "mood")},
        "before": {"slop_score": (result.get("before") or {}).get("slop_score"),
                   "design_score": d_before.get("score"),
                   "failed": _failed(d_before.get("failed"))[:TOP_FAILED], "taste": taste[0]},
        "after": {"slop_score": (result.get("after") or {}).get("slop_score"),
                  "design_score": d_after.get("score"), "taste": taste[1]},
        "removed": result.get("removed") or [],
        "needs_human": result.get("needs_human") or [],
        "fixed": result.get("fixed") or [],
        "variation": int(result.get("variation", variation) or 0),
        "mode": mode,
    }


def _clip(text: object, n: int = 140) -> str:
    s = " ".join(str(text).split())
    return s if len(s) <= n else s[: n - 1] + "…"


def _removed_line(item) -> str:
    if isinstance(item, dict):
        return f'- "{_clip(item.get("text", ""), 90)}" ({_clip(item.get("reason", "removed"), 60)})'
    return f"- {_clip(item)}"


def fix_text(s: dict) -> str:
    """Compact text for an agent after fix_site."""
    d, b, a = s["direction"], s["before"], s["after"]
    how = "Kept the layout of" if s.get("mode") == "keep" else "Rebuilt"
    lines = [f'{how} "{s["name"]}" in the "{d.get("label")}" direction ({d.get("mood")}).',
             f'Design score: {b["design_score"]} -> {a["design_score"]} (out of 100, higher is better).',
             f'Slop score: {b["slop_score"]} -> {a["slop_score"]} (lower is better).',
             f'preview_url: {s["preview_url"]}']
    taste = _taste_line(b.get("taste"), a.get("taste"))
    if taste:
        lines.insert(3, taste)
    if s.get("before_url"):
        lines.append(f'before_url: {s["before_url"]} (the original page, for comparison)')
    removed = s["removed"]
    if removed:
        lines.append(f"Removed {len(removed)} item(s) it could not stand behind:")
        lines += [_removed_line(r) for r in removed[:MAX_REMOVED_LINES]]
        if len(removed) > MAX_REMOVED_LINES:
            lines.append(f"- ...and {len(removed) - MAX_REMOVED_LINES} more")
    ask = s["needs_human"]
    if ask:
        lines.append("Ask the user these (only they can supply real answers; do not invent them):")
        lines += [f"- {_clip(q, 220)}" for q in ask[:MAX_ASK_LINES]]
        if len(ask) > MAX_ASK_LINES:
            lines.append(f"- ...and {len(ask) - MAX_ASK_LINES} more")
    lines.append(f'Reuse style={s["style"]} on your next site to keep this look.')
    lines.append(FIX_NEXT)
    return "\n".join(lines)


def check_text(slop: dict, design: dict, taste: dict | None = None, tells: list[dict] | None = None) -> str:
    """Compact text for an agent after check_site: findings, failed design checks and AI house-style tells
    (design/house.py), each with its fix."""
    findings = slop.get("findings") or []
    failed = _failed(design.get("failed"))
    tells = tells or []
    lines = [f'Slop score: {slop.get("slop_score")} ({slop.get("band")}), lower is better. Older content metric, not accessibility.',
             f'Design score: {design.get("score")} out of 100, higher is better.']
    if taste and taste["in_domain"]:
        lines.append(f'Taste model: {taste["score"]} out of 100, higher means closer to the crafted '
                     "product pages it learned from.")
    if findings:
        lines.append(f"Content problems ({len(findings)}):")
        for f in findings[:MAX_CHECK_SLOP]:
            ev = (f.get("evidence") or [""])[0]
            lines.append(f'- {f.get("name")}: "{_clip(ev, 100)}" -> fix: {_clip(f.get("fix", ""), 200)}')
        if len(findings) > MAX_CHECK_SLOP:
            lines.append(f"- ...and {len(findings) - MAX_CHECK_SLOP} more")
    if failed:
        lines.append(f"Design checks failed ({len(failed)}):")
        lines += [f'- {_clip(f["message"], 160)} -> fix: {_clip(f["fix"], 200)}' for f in failed[:MAX_CHECK_DESIGN]]
        if len(failed) > MAX_CHECK_DESIGN:
            lines.append(f"- ...and {len(failed) - MAX_CHECK_DESIGN} more")
    lines.append(f"AI house style: house-style tells: {len(tells)} (the look most model-built pages share).")
    lines += [f'- {t["message"]} ({_clip("; ".join(t["evidence"]), 80)}) -> fix: {_clip(t["fix"], 200)}' for t in tells]
    if not findings and not failed and not tells:
        lines.append("Nothing to fix.")
    else:
        lines.append(CHECK_NEXT)
    return "\n".join(lines)


def download_name(name: str | None) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")[:40]
    return (slug or "page") + ".html"


def _plain(value) -> str:
    """A readability figure may be a number, a string or a small dict; show it compactly."""
    if isinstance(value, dict):
        return ", ".join(f"{k} {v}" for k, v in value.items())
    return str(value)


def _change_line(change) -> str:
    if isinstance(change, dict):
        before, after = change.get("before"), change.get("after")
        why = change.get("reason") or change.get("description") or change.get("message") or change.get("change")
        if before is not None and after is not None:
            return f'"{_clip(before, 80)}" -> "{_clip(after, 80)}"' + (f" ({_clip(why, 60)})" if why else "")
        return _clip(why or change)
    return _clip(change, 200)


def writing_text(result: dict) -> str:
    """Plain text for an agent after fix_writing: readability first, then the text, then the changes
    (so a length cut can only ever hit the tail of the change list)."""
    lines = []
    read = result.get("readability")
    if isinstance(read, dict) and ("before" in read or "after" in read):
        b, a = read.get("before"), read.get("after")
        if isinstance(b, dict) and isinstance(a, dict) and "flesch" in b and "flesch" in a:
            lines.append(f'Reading ease (Flesch, higher is easier): {b["flesch"]} -> {a["flesch"]}.')
        else:
            lines.append(f'Readability: before {_plain(b)} -> after {_plain(a)}.')
    lines += ["Rewritten text:", str(result.get("text") if result.get("text") is not None else "")]
    changes = result.get("changes") or []
    lines.append(f"Changes ({len(changes)}):" if changes else "No changes were needed.")
    lines += [f"{i}. {_change_line(c)}" for i, c in enumerate(changes[:MAX_WRITING_CHANGES], 1)]
    if len(changes) > MAX_WRITING_CHANGES:
        lines.append(f"...and {len(changes) - MAX_WRITING_CHANGES} more")
    flags = [f for f in (result.get("flags") or []) if isinstance(f, dict) and f.get("text")]
    if flags:
        lines.append(f"Left as is, for the user to rewrite ({len(flags)}):")
        lines += [f'- "{_clip(f["text"], 80)}": {_clip(f.get("note", ""), 160)}' for f in flags[:MAX_WRITING_CHANGES]]
    return "\n".join(lines)


# ---------------------------------------------------------------- the "before" page

_LINK_ATTRS = {"href", "src", "action", "formaction", "data", "xlink:href", "srcset"}


class _Defang(HTMLParser):
    """Re-serialises pasted HTML without anything that runs or navigates: <script>, <base>,
    <meta http-equiv=refresh>, on* handlers, javascript: links, srcdoc, comments. The page is also
    served with CSP script-src 'none'; this is the second layer."""

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.out: list[str] = []
        self._in_script = False

    def _open(self, tag, attrs, closed):
        if tag == "script":
            self._in_script = not closed
            return
        if tag == "base":
            return
        kept = []
        for name, value in attrs:
            v = "" if value is None else value
            squashed = re.sub(r"[\x00-\x20]", "", v).lower()
            if name.startswith("on") or name == "srcdoc":
                continue
            if name in _LINK_ATTRS and squashed.startswith(("javascript:", "data:text/html", "vbscript:")):
                continue
            if tag == "meta" and name == "http-equiv" and squashed == "refresh":
                return  # drops the whole <meta>
            kept.append(name if value is None else f'{name}="{htmlmod.escape(v, quote=True)}"')
        self.out.append("<" + tag + "".join(" " + k for k in kept) + (" /" if closed else "") + ">")

    def handle_starttag(self, tag, attrs):
        self._open(tag, attrs, False)

    def handle_startendtag(self, tag, attrs):
        self._open(tag, attrs, True)

    def handle_endtag(self, tag):
        if tag == "script":
            self._in_script = False
        elif tag != "base":
            self.out.append(f"</{tag}>")

    def handle_data(self, data):
        if not self._in_script:
            self.out.append(data)

    def handle_entityref(self, name):
        if not self._in_script:
            self.out.append(f"&{name};")

    def handle_charref(self, name):
        if not self._in_script:
            self.out.append(f"&#{name};")

    def handle_decl(self, decl):
        self.out.append(f"<!{decl}>")


def defang_html(html: str) -> str:
    parser = _Defang()
    parser.feed(html)
    parser.close()
    return "".join(parser.out)
