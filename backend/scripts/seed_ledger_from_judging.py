"""Turn the blind A/B judging rounds into a taste-ledger prior (backend/data/taste-seed.json).

Evidence: for each round r (1-5) and request id, the Polira page is runs/<id>/B<r>/index.html. Its genome is the
"Genome: ..." line of the design_brief result in that run's Claude Code transcript (found by the session_id in
runs/<id>/B<r>/run.json). The brief text is used, not a decode of the genome id, so a genome recorded by older
code is read as it was issued. Pages whose transcript, brief or full 8-axis genome is missing are skipped and counted.

Each page has 4 verdicts per round: judge-AB-{opus,sonnet}.json (Polira vs Haiku alone) and judge-CB-{opus,sonnet}.json
(Polira vs Haiku's second pass); key-AB/key-CB.json say which side was B. A B win is a success (rating 5), a loss a
failure (rating 1), a tie half (rating 3). Each verdict goes through TasteLedger.record_judged at JUDGE_WEIGHT (1
observation; a human star rating is STAR_WEIGHT = 3). These are LLM-judge verdicts, not human ratings.

  AB_DIR=<scratchpad>/ab python scripts/seed_ledger_from_judging.py [--measure 200]
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import random
import re
import sys
from collections import Counter
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from slopgate.design import brief as B  # noqa: E402
from slopgate.design import genome as G  # noqa: E402
from slopgate.design import learn as L  # noqa: E402

ROUNDS = (1, 2, 3, 4, 5)
COMPARISONS = ("AB", "CB")
JUDGES = ("opus", "sonnet")
MIN_N = 8  # rank a value only with at least this many verdicts (two pages)
PART = re.compile(r"^(lineage|grid|type|colour|motion|motif|component|density) (.+)$")
TYPE = re.compile(r"^(.+?) \+ (.+?), (\S+) scale, (\S+) leading$")


def parse_genome(text: str) -> dict | None:
    """The 8-axis genome from a brief's 'Genome: lineage x | grid y | ...' line, or None if any axis is missing."""
    line = next((ln for ln in text.splitlines() if ln.startswith("Genome: ")), None)
    if not line:
        return None
    g = {}
    for part in line[len("Genome: "):].split(" | "):
        m = PART.match(part.strip())
        if m:
            g[m.group(1)] = m.group(2).strip()
    t = TYPE.match(g.get("type", ""))
    if not t or set(g) != set(G.AXES):
        return None
    g["type"] = G.type_key((t.group(1), t.group(2)), t.group(3), t.group(4))
    return {a: g[a] for a in G.AXES}


def _text(content) -> str:
    if isinstance(content, str):
        return content
    return "".join(c.get("text", "") for c in content or [] if isinstance(c, dict))


def genome_from_transcript(path: Path) -> tuple[dict | None, str, str]:
    """(genome, domain, reason). Uses the brief whose genome_id the last check_site call named, else the only brief."""
    uses: dict[str, dict] = {}
    order: list[tuple[str, dict | None, dict]] = []
    checked: list[str] = []
    for line in path.open(encoding="utf-8"):
        content = (json.loads(line).get("message") or {}).get("content")
        for c in content if isinstance(content, list) else []:
            if c.get("type") == "tool_use" and c.get("name", "").endswith("design_brief"):
                uses[c["id"]] = c.get("input") or {}
            elif c.get("type") == "tool_use" and c.get("name", "").endswith("check_site"):
                if (c.get("input") or {}).get("genome_id"):
                    checked.append(c["input"]["genome_id"])
            elif c.get("type") == "tool_result" and c.get("tool_use_id") in uses:
                text = _text(c.get("content"))
                m = re.search(r"genome_id (\S+)", text)
                if m:
                    order.append((m.group(1), parse_genome(text), uses[c["tool_use_id"]]))
    if not order:
        return None, "", "no design_brief result"
    pick = [o for o in order if checked and o[0] == checked[-1]] or (order if len({o[0] for o in order}) == 1 else [])
    if not pick:
        return None, "", "several briefs, none checked"
    gid, g, inp = pick[-1]
    if g is None:
        return None, "", "brief has no full genome line"
    return g, B.guess_category(f"{inp.get('product', '')} {inp.get('audience') or ''}"), "ok"


def find_transcript(transcripts: Path, session_id: str) -> Path | None:
    return next(iter(transcripts.glob(f"*/{session_id}.jsonl")), None)


def collect(ab: Path, transcripts: Path) -> tuple[dict, Counter]:
    """{(round, id): (genome, domain)} for recoverable pages, and a Counter of skip reasons."""
    pages, skips = {}, Counter()
    ids = [row[0] for row in csv.reader((ab / "prompts.tsv").open(encoding="utf-8"), delimiter="\t") if row]
    for pid in ids:
        for r in ROUNDS:
            run = ab / "runs" / pid / f"B{r}" / "run.json"
            try:
                sid = json.loads(run.read_text(encoding="utf-8"))["session_id"]
            except (OSError, ValueError, KeyError):
                skips["no run.json"] += 1
                continue
            tr = find_transcript(transcripts, sid)
            if tr is None:
                skips["no transcript"] += 1
                continue
            g, domain, reason = genome_from_transcript(tr)
            if g is None:
                skips[reason] += 1
                continue
            pages[(r, pid)] = (g, domain)
    return pages, skips


def verdicts(ab: Path, r: int):
    """Yield (id, won) for every verdict in round r; won is None for a tie."""
    for cmp in COMPARISONS:
        key = json.loads((ab / f"round{r}" / f"key-{cmp}.json").read_text(encoding="utf-8"))
        for judge in JUDGES:
            data = json.loads((ab / f"round{r}" / f"judge-{cmp}-{judge}.json").read_text(encoding="utf-8"))
            for raw, v in data.items():
                pid = raw.removeprefix(f"{cmp}-")  # one round-2 judge file prefixes ids with the comparison
                side = v.get("winner")
                yield pid, (key[pid][side] == "B") if side in ("left", "right") else None


def build(ab: Path, transcripts: Path, tie: str) -> tuple[L.TasteLedger, dict]:
    pages, skips = collect(ab, transcripts)
    ledger = L.TasteLedger()
    used = Counter()
    for r in ROUNDS:
        for pid, won in verdicts(ab, r):
            if (r, pid) not in pages:
                used["verdicts on skipped pages"] += 1
                continue
            if won is None and tie == "skip":
                used["ties skipped"] += 1
                continue
            g, domain = pages[(r, pid)]
            ledger.record_judged(g, domain, won)
            used["win" if won else "tie" if won is None else "loss"] += 1
    meta = {"pages_used": len(pages), "pages_skipped": sum(skips.values()), "skip_reasons": dict(skips),
            "verdicts": used["win"] + used["loss"] + used["tie"], "wins": used["win"], "losses": used["loss"],
            "ties": used["tie"], "verdicts_not_used": {k: used[k] for k in ("verdicts on skipped pages", "ties skipped")}}
    return ledger, meta


def posterior_mean(n: float, total: float) -> float:
    a, b = L._posterior({"n": n, "sum": total})
    return a / (a + b)


def ranking(ledger: L.TasteLedger) -> list[tuple[str, int, float, bool]]:
    """(axis=value, n, posterior mean, still in today's space) for g: keys with n >= MIN_N, best first."""
    rows = []
    for key, (n, total) in ledger.agg.items():
        if key.startswith("g:") and n >= MIN_N:
            axis, _, value = key[2:].partition("=")
            rows.append((key[2:], int(n), round(posterior_mean(n, total), 3), value in G.VALUES[axis]))
    return sorted(rows, key=lambda x: (-x[2], -x[1], x[0]))


def write_seed(ledger: L.TasteLedger, meta: dict, out: Path, tie: str) -> None:
    stats = {k: [int(v[0]), v[1]] for k, v in sorted(ledger.agg.items())}
    stats |= {f"gjudge:{s}": [n, 0.0] for s, n in ledger.judged.items()}
    doc = {"source": L.JUDGE_SOURCE, "kind": "blind LLM-judge verdicts, not human ratings",
           "weight_per_verdict": L.JUDGE_WEIGHT, "star_weight": L.STAR_WEIGHT,
           "mapping": {"win": 5, "loss": 1, "tie": 3 if tie == "half" else "skipped"},
           "rounds": len(ROUNDS), "judges": [f"{c}-{j}" for c in COMPARISONS for j in JUDGES],
           **meta, "stats": stats}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=1, sort_keys=False) + "\n", encoding="utf-8")


MEASURE_PRODUCTS = (("Build a landing page for a small sourdough bakery", None),
                    ("Build a landing page for a budgeting app", None),
                    ("Make a website for a weekend music festival", "neon y2k"),
                    ("Build a landing page for a coffee roaster", None))


def measure(seed: Path, ranked: list, n: int) -> list[dict]:
    """Sample n briefs per product with an empty ledger and with the seed; share of draws on winning/losing values."""
    winners = {k for k, _, m, cur in ranked if m > 0.5 and cur}
    losers = {k for k, _, m, cur in ranked if m < 0.5 and cur}
    out = []
    for product, style in MEASURE_PRODUCTS:
        row = {"product": product, "style": style}
        for label, ledger in (("before", L.TasteLedger()), ("after", L.TasteLedger(seed=seed))):
            keys = [k for i in range(n)
                    for k in G.value_keys(B.design_brief(product, style, ledger=ledger, salt=i)["genome"])]
            row[label] = {"win_share": round(sum(k in winners for k in keys) / len(keys), 3),
                          "lose_share": round(sum(k in losers for k in keys) / len(keys), 3)}
        out.append(row)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ab-dir", default=os.environ.get("AB_DIR"), help="judging folder (default: $AB_DIR)")
    ap.add_argument("--transcripts", default=str(Path.home() / ".claude" / "projects"),
                    help="Claude Code transcript root holding <project>/<session_id>.jsonl")
    ap.add_argument("--out", default=str(L.SEED_PATH))
    ap.add_argument("--tie", choices=("half", "skip"), default="half")
    ap.add_argument("--measure", type=int, default=0, help="also sample N briefs per product before/after")
    ap.add_argument("--min-pages", type=int, default=40, help="refuse to write a seed from fewer judged pages")
    a = ap.parse_args()
    if not a.ab_dir:
        ap.error("--ab-dir or AB_DIR is required")
    ledger, meta = build(Path(a.ab_dir), Path(a.transcripts), a.tie)
    ranked = ranking(ledger)
    report = {**meta, "top": ranked[:10], "bottom": ranked[-10:][::-1]}
    if meta["pages_used"] < a.min_pages:
        print(json.dumps(report, indent=1))
        print(f"only {meta['pages_used']} judged pages recovered (< {a.min_pages}); no seed written", file=sys.stderr)
        return 1
    write_seed(ledger, meta, Path(a.out), a.tie)
    if a.measure:
        report["sampling_shift"] = measure(Path(a.out), ranked, a.measure)
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
