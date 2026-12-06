"""Summarise the A/C/B runs into ab/summary.json and ab/AB-RESULTS.md.
A = Claude Haiku alone, C = Haiku alone redesigns A (control), B = Haiku redesigns A with Polira."""
import glob, io, json, os, statistics as st, sys
from collections import Counter
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf8")
import os
AB = os.environ.get("AB_DIR", os.path.dirname(os.path.abspath(__file__))).rstrip("/\\") + "/"
ids = [l.split("\t")[0] for l in open(AB + "prompts.tsv", encoding="utf8").read().splitlines() if l.strip()]
metrics = json.load(open(AB + "metrics.json", encoding="utf8"))
DEFAULT_FONTS = {"system-ui", "-apple-system", "blinkmacsystemfont", "segoe ui", "inter", "roboto", "arial", "helvetica", "helvetica neue", "sans-serif", "ui-sans-serif"}
NAMES = {"A": "Haiku alone", "C": "Haiku alone, second pass", "B": "Haiku with Polira",
         "X": "Haiku alone, asked for WCAG AA", "P": "Haiku with Polira, asked for WCAG AA"}
SIDES = tuple(os.environ.get("AB_SIDES", "A,C,B").split(","))  # round 6: AB_SIDES=A,X,P


def run_info(rid, v):
    try:
        d = json.load(open(f"{AB}runs/{rid}/{v}/run.json", encoding="utf8"))
        return d.get("total_cost_usd"), d.get("duration_ms"), d.get("num_turns"), d.get("is_error")
    except Exception:
        return None, None, None, None


def imp(rid, v):
    try:
        items = json.load(open(f"{AB}runs/{rid}/{v}/impeccable.json", encoding="utf8"))
    except Exception:
        return None
    sev = Counter(i.get("severity") for i in items)
    return {"warning": sev.get("warning", 0), "advisory": sev.get("advisory", 0), "total": len(items),
            "kinds": Counter(i.get("antipattern") for i in items)}


summary = {}
for v in SIDES:
    rows = [(rid, metrics.get(rid, {}).get(v)) for rid in ids]
    rows = [(rid, m) for rid, m in rows if m]
    if not rows:
        continue
    fonts = [((m.get("heading_font") or "").lower()) for _, m in rows]
    imps = [imp(rid, v) for rid, _ in rows]
    imps = [i for i in imps if i]
    infos = [run_info(rid, v) for rid, _ in rows]
    s = {
        "pages": len(rows),
        "design_mean": round(st.mean(m["design"] for _, m in rows if m.get("design") is not None), 1),
        "taste_mean": round(st.mean(m["taste"] for _, m in rows if m.get("taste") is not None), 1),
        "default_font_pages": sum(1 for f in fonts if f in DEFAULT_FONTS),
        "distinct_heading_fonts": len(set(fonts)),
        "heading_fonts": Counter(fonts).most_common(),
        "accent_hues": Counter(m.get("accent_hue") for _, m in rows).most_common(),
        "mobile_overflow_pages": sum(1 for _, m in rows if m.get("mobile_overflow")),
        "console_error_pages": sum(1 for _, m in rows if m.get("console_errors")),
        "pages_with_images": sum(1 for _, m in rows if m.get("imgs")),
        "pages_with_motion": sum(1 for _, m in rows if m.get("anims")),
        "impeccable_pages": len(imps),
        "impeccable_warnings_mean": round(st.mean(i["warning"] for i in imps), 2) if imps else None,
        "impeccable_total_mean": round(st.mean(i["total"] for i in imps), 2) if imps else None,
        "impeccable_top": sum((i["kinds"] for i in imps), Counter()).most_common(6) if imps else [],
        "cost_usd_mean": round(st.mean(c for c, *_ in infos if c is not None), 4) if any(c for c, *_ in infos) else None,
        "seconds_mean": round(st.mean(d / 1000 for _, d, *_ in infos if d), 1) if any(d for _, d, *_ in infos) else None,
        "turns_mean": round(st.mean(t for *_, t, _ in infos if t), 1) if any(t for *_, t, _ in infos) else None,
    }
    summary[v] = s

judge = {}  # set -> model -> {winner variant or "tie": count}, unblinded with pairs/key-<set>.json
for label in ("AB", "CB"):
    key_path = f"{AB}pairs/key-{label}.json"
    if not os.path.exists(key_path):
        continue
    key = json.load(open(key_path, encoding="utf8"))
    for p in sorted(glob.glob(f"{AB}judge-{label}-*.json")):
        model = os.path.basename(p)[len(f"judge-{label}-"):-len(".json")]
        verdicts = json.load(open(p, encoding="utf8"))
        counts = {}
        for rid0, v in verdicts.items():
            rid = rid0.removeprefix(f"{label}-").removesuffix(".png")
            side = (v or {}).get("winner")
            won = "tie" if side == "tie" else key.get(rid, {}).get(side)
            if won:
                counts[won] = counts.get(won, 0) + 1
        judge.setdefault(label, {})[model] = counts
summary["judge"] = judge
json.dump(summary, open(AB + "summary.json", "w", encoding="utf8"), indent=1, default=list)

lines = ["| Measure | " + " | ".join(NAMES[v] for v in SIDES if v in summary) + " |",
         "|---|" + "---|" * len([v for v in SIDES if v in summary])]
def row(label, key, fmt=str):
    vals = [fmt(summary[v].get(key)) for v in SIDES if v in summary]
    lines.append(f"| {label} | " + " | ".join(vals) + " |")
row("Pages", "pages")
row("Headline in a default font (system-ui, Inter, Roboto, Arial...)", "default_font_pages")
row("Different headline fonts across the pages", "distinct_heading_fonts")
row("Impeccable findings per page, mean (lower is better)", "impeccable_total_mean")
row("Impeccable warnings per page, mean", "impeccable_warnings_mean")
row("Polira design lint, mean (0-100)", "design_mean")
row("Taste score, mean (0-100)", "taste_mean")
row("Pages with real photos", "pages_with_images")
row("Pages with running animations", "pages_with_motion")
row("Pages that scroll sideways at 390 px", "mobile_overflow_pages")
row("Pages with console errors", "console_error_pages")
row("Cost per run, USD, mean", "cost_usd_mean")
row("Seconds per run, mean", "seconds_mean")
open(AB + "AB-RESULTS.table.md", "w", encoding="utf8").write("\n".join(lines) + "\n")
print("\n".join(lines))
for v in SIDES:
    if v in summary:
        print(v, "fonts:", summary[v]["heading_fonts"][:8])
        print(v, "hues:", summary[v]["accent_hues"])
        print(v, "impeccable top:", summary[v]["impeccable_top"])
print("judge:", json.dumps(judge)[:600])
