#!/usr/bin/env python3
"""Build the SlopGate slop corpus — fetch/analyse -> extract markers ->
cluster -> merge with the mined corpus.

Fresh code written during the 1-7 Dec 2026 Zyrelyx sprint.

Pipeline:
1. FETCH real pages: homepages of domains from the Tranco top list
   (downloaded live), falling back to a small built-in seed list.
   Fetching uses the `curl` CLI (subprocess) because the Python HTTP
   clients proved unreliable through this VM's egress proxy (httpx
   choked on the bracketed IPv6 NO_PROXY entries; direct connections
   hit TLS errors). curl honours the environment proxy + CA bundle.
   Each fetch is a real GET with a timeout and one retry; failures are
   skipped and counted, never invented.
2. EXTRACT markers per example with slopgate.slop.detect_markers.
3. WRITE data/slop-corpus.json (per-example marker lists + metadata).
4. MERGE via scripts/merge-mined-corpus.py, which combines these live
   counts with the mined corpus (docs/slop-markers-mined.md, N=95) into
   data/slop-patterns.json. This script never writes the patterns file
   directly — the merge is the single source of truth.

Honesty rule: the reported N is the number of pages actually fetched
and analysed in this run, plus the 95 mined examples. It is whatever it
honestly reaches — never inflated, never a round target. If the crawl
fetches 0 pages, the merged patterns still stand on the mined 95, and
the metadata says so plainly.

Usage:
  python scripts/build-corpus.py [--limit N] [--concurrency C]
                                 [--out-dir backend/data]
  Defaults: --limit 1500, --concurrency 15.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from slopgate.slop import detect_markers  # noqa: E402

TRANCO_URL = "https://tranco-list.eu/top-1m.csv.zip"
USER_AGENT = "SlopGate-corpus-builder/0.1 (research)"
ROOT = Path(__file__).resolve().parent.parent

SEED_DOMAINS = [
    "example.com", "vercel.com", "linear.app", "notion.so", "stripe.com",
    "figma.com", "github.com", "gitlab.com", "supabase.com", "railway.app",
    "render.com", "fly.io", "neon.tech", "planetscale.com", "turso.tech",
    "clerk.com", "auth0.com", "resend.com", "loops.so", "cal.com",
    "dub.co", "posthog.com", "sentry.io", "datadoghq.com", "hashicorp.com",
    "digitalocean.com", "heroku.com", "netlify.com", "cloudflare.com",
    "openai.com", "anthropic.com", "cohere.com", "huggingface.co",
    "replicate.com", "modal.com", "together.ai", "fireworks.ai",
]


def _curl(args: list[str], timeout: int) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(
            ["curl", "-sS", *args], capture_output=True, text=True,
            timeout=timeout)
    except (subprocess.SubprocessError, OSError):
        return None


def load_domains(limit: int) -> list[str]:
    """Tranco top list via curl; seed list on any failure."""
    proc = _curl(["-L", "--max-time", "60", "--retry", "1",
                  "-o", "/tmp/tranco-top-1m.csv.zip", TRANCO_URL], timeout=90)
    if proc is not None and proc.returncode == 0:
        try:
            with zipfile.ZipFile("/tmp/tranco-top-1m.csv.zip") as zf:
                name = zf.namelist()[0]
                domains = []
                for line in zf.read(name).decode().splitlines():
                    parts = line.split(",")
                    if len(parts) == 2:
                        domains.append(parts[1].strip())
                    if len(domains) >= limit:
                        break
                if domains:
                    print(f"Tranco list: {len(domains)} domains")
                    return domains
        except Exception as exc:
            print(f"Tranco zip unreadable ({exc}); using seed list")
    else:
        print("Tranco download failed; using seed list")
    return SEED_DOMAINS[:limit]


def fetch_one(url: str) -> tuple[str, str | None]:
    proc = _curl(["-L", "--max-time", "8", "--retry", "1",
                  "-A", USER_AGENT, "-w", "\n%{http_code}|%{content_type}",
                  url], timeout=20)
    if proc is None or proc.returncode != 0:
        return url, None
    out = proc.stdout
    if "\n" not in out:
        return url, None
    body, meta = out.rsplit("\n", 1)
    try:
        code, ctype = meta.split("|", 1)
    except ValueError:
        return url, None
    if code.strip() != "200" or "text/html" not in ctype:
        return url, None
    if len(body.encode("utf-8", "ignore")) > 2_000_000:
        return url, None
    return url, body


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=1500)
    ap.add_argument("--concurrency", type=int, default=15)
    ap.add_argument("--out-dir", default="backend/data")
    args = ap.parse_args()

    started = time.monotonic()
    domains = load_domains(args.limit)
    urls = [f"https://{d}" for d in domains]
    print(f"fetching {len(urls)} homepages with curl "
          f"(concurrency {args.concurrency}) ...")
    fetched: list[tuple[str, str]] = []
    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        futures = {pool.submit(fetch_one, u): u for u in urls}
        done = 0
        for fut in as_completed(futures):
            done += 1
            url, html = fut.result()
            if html:
                fetched.append((url, html))
            if done % 250 == 0:
                print(f"  ... {done}/{len(urls)} attempted, "
                      f"{len(fetched)} analysed "
                      f"({time.monotonic() - started:.0f}s)")
    print(f"fetched+analysed: {len(fetched)} of {len(urls)} attempted "
          f"({time.monotonic() - started:.0f}s)")

    per_example: list[dict[str, list[str]]] = []
    marker_totals: dict[str, int] = {}
    for url, html in fetched:
        hits = detect_markers(html)
        per_example.append(hits)
        for marker_id in hits:
            marker_totals[marker_id] = marker_totals.get(marker_id, 0) + 1

    n = len(fetched)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    corpus = {
        "metadata": {
            "examples_analysed": n,
            "method": ("curl fetch of Tranco top-list homepages -> "
                       "slopgate.slop.detect_markers per example"),
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "source": "Tranco top list homepages (live curl fetch)",
            "attempted": len(urls),
        },
        "marker_totals": marker_totals,
        "examples": [
            {"url": url, "markers": sorted(hits)}
            for (url, _html), hits in zip(fetched, per_example)
        ],
    }
    (out_dir / "slop-corpus.json").write_text(json.dumps(corpus, indent=2))

    # Merge with the mined corpus — the merge script owns patterns.
    merge = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "merge-mined-corpus.py"),
         "--corpus", str(out_dir / "slop-corpus.json"),
         "--out", str(out_dir / "slop-patterns.json")],
        capture_output=True, text=True)
    print(merge.stdout)
    if merge.returncode != 0:
        print(f"WARNING: merge step failed:\n{merge.stderr}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
