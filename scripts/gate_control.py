"""CONTROL run: gate well-regarded real product sites with the same gate used on the slop set.

A detector that flags everything is useless, so this measures what SlopGate says about sites a
reasonable person would call real products. One page load per site, read-only, homepage only.
The list was chosen BEFORE running (no site was dropped after seeing its result) and is committed
here; docs/CONTROL-RESULTS.json holds every result, including the ones that look bad for us.

Usage: python scripts/gate_control.py [workers=3]
"""
import json
import statistics
import sys
import time
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

SITES = [
    ("Apple", "https://www.apple.com/"), ("Stripe", "https://stripe.com/"), ("Linear", "https://linear.app/"),
    ("Vercel", "https://vercel.com/"), ("Notion", "https://www.notion.com/"), ("Figma", "https://www.figma.com/"),
    ("Ramp", "https://ramp.com/"), ("Cloudflare", "https://www.cloudflare.com/"), ("GitHub", "https://github.com/"),
    ("Anthropic", "https://www.anthropic.com/"), ("Perplexity", "https://www.perplexity.ai/"),
    ("OpenAI", "https://openai.com/"), ("Supabase", "https://supabase.com/"), ("Shopify", "https://www.shopify.com/"),
    ("Slack", "https://slack.com/"), ("Datadog", "https://www.datadoghq.com/"), ("MongoDB", "https://www.mongodb.com/"),
    ("Twilio", "https://www.twilio.com/"), ("HashiCorp", "https://www.hashicorp.com/"), ("Tailscale", "https://tailscale.com/"),
    ("Raycast", "https://www.raycast.com/"), ("Resend", "https://resend.com/"), ("PostHog", "https://posthog.com/"),
    ("Clerk", "https://clerk.com/"), ("Airbnb", "https://www.airbnb.com/"), ("Spotify", "https://www.spotify.com/"),
    ("Mozilla", "https://www.mozilla.org/"), ("Wikipedia", "https://www.wikipedia.org/"), ("Hacker News", "https://news.ycombinator.com/"),
    ("Basecamp", "https://basecamp.com/"),
]


def run_one(item: tuple[str, str]) -> dict:
    from slopgate.gate import gate_page
    name, url = item
    t = time.time()
    try:
        rep = gate_page(url=url, with_legacy=False)
    except Exception as e:  # noqa: BLE001 - record the failure, keep going
        return {"name": name, "url": url, "error": f"{type(e).__name__}: {str(e)[:120]}"}
    fs = rep["findings"] + rep.get("blocking", [])
    seen, uniq = set(), []
    for f in fs:
        k = (f["severity"], f["rule"])
        if k not in seen:
            seen.add(k)
            uniq.append({"severity": f["severity"], "rule": f["rule"], "message": str(f.get("message", ""))[:140]})
    return {"name": name, "url": url, "verdict": rep["verdict"], "errors": sum(f["severity"] == "error" for f in uniq),
            "warns": sum(f["severity"] == "warn" for f in uniq), "advisories": sum(f["severity"] == "advisory" for f in uniq),
            "rules": uniq, "secs": round(time.time() - t, 1)}


if __name__ == "__main__":
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    res = []
    with Pool(workers) as p:
        for i, x in enumerate(p.imap_unordered(run_one, SITES), 1):
            res.append(x)
            print(i, len(SITES), x.get("verdict", "ERR"), x["name"], x.get("errors", ""), flush=True)
    res.sort(key=lambda r: r["name"])
    ok = [r for r in res if "verdict" in r]
    summary = {"sites": len(SITES), "gated": len(ok), "failed_to_load": len(res) - len(ok),
               "verdicts": {v: sum(r["verdict"] == v for r in ok) for v in sorted({r["verdict"] for r in ok})},
               "median_errors": statistics.median([r["errors"] for r in ok]) if ok else None,
               "median_warns": statistics.median([r["warns"] for r in ok]) if ok else None,
               "run_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    (ROOT / "docs" / "CONTROL-RESULTS.json").write_text(json.dumps({"summary": summary, "results": res}, indent=1), encoding="utf8")
    print(json.dumps(summary))
