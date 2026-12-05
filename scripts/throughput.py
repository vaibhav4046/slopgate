"""Measured throughput of the deterministic parts, on this machine, on real inputs.

Reports exactly what was timed: static diagnose on saved HTML (single core), code_scan on real folders, and
session_audit on a real transcript. It does NOT time page rendering (network-bound) and does NOT claim the
size of the web. Extrapolations are labelled as arithmetic, not as something that was run.

Usage: python scripts/throughput.py   (writes docs/THROUGHPUT.json)
"""
import glob
import json
import os
import platform
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))


def timed(fn, reps: int):
    t = time.perf_counter()
    for _ in range(reps):
        fn()
    return (time.perf_counter() - t) / reps


def main() -> dict:
    from slopgate.codescan import scan_code
    from slopgate.session_audit import audit_session
    from slopgate.slop import diagnose_html

    pages = [Path(p).read_text(encoding="utf8", errors="ignore") for p in sorted(glob.glob(str(ROOT / "examples/slop-to-premium/before/*.html")))]
    diagnose_html(pages[0])  # warm the pattern cache: first call loads the rule files
    per_page = [timed(lambda h=h: diagnose_html(h), 5) for h in pages]
    avg = sum(per_page) / len(per_page)
    out = {"machine": f"{platform.system()} {platform.machine()}, {os.cpu_count()} logical cores (one used)",
           "python": platform.python_version(),
           "diagnose_html": {"pages": len(pages), "html_kb_median": sorted(len(h) // 1000 for h in pages)[len(pages) // 2],
                             "seconds_per_page": round(avg, 4), "pages_per_second": round(1 / avg, 1),
                             "note": "static HTML only; JS-rendered pages need a browser render first, which is network-bound and not timed here"}}
    # realistic sizes: the saved fixtures are tiny, real home pages are 100-1000 KB
    import httpx
    from gate_control import SITES
    real = []
    for _, url in SITES[:12]:
        try:
            real.append(httpx.get(url, timeout=20, follow_redirects=True, headers={"user-agent": "Mozilla/5.0 (throughput-test)"}).text)
        except Exception:  # noqa: BLE001 - a site that does not answer is simply not in the sample
            pass
    real = [h for h in real if len(h) > 20_000]
    if real:
        per = [timed(lambda h=h: diagnose_html(h), 3) for h in real]
        out["diagnose_html_real_pages"] = {"pages": len(real), "html_kb_median": sorted(len(h) // 1000 for h in real)[len(real) // 2],
                                           "html_kb_max": max(len(h) // 1000 for h in real), "seconds_per_page": round(sum(per) / len(per), 3),
                                           "pages_per_second": round(len(per) / sum(per), 1), "note": "static HTML of live home pages fetched just now"}
    folders = []
    for f in (ROOT / "backend" / "slopgate", ROOT / "web" / "src", ROOT / "mcp-server"):
        if f.is_dir():
            t = time.perf_counter()
            r = scan_code(f)
            dt = time.perf_counter() - t
            folders.append({"folder": f.relative_to(ROOT).as_posix(), "files": r["files_scanned"], "seconds": round(dt, 2),
                            "files_per_second": round(r["files_scanned"] / dt, 1) if dt else None})
    out["code_scan"] = folders
    transcripts = sorted(glob.glob(str(Path.home() / ".claude/projects/*/*.jsonl")), key=os.path.getsize, reverse=True)
    if transcripts:
        t = time.perf_counter()
        a = audit_session(transcripts[0])
        dt = time.perf_counter() - t
        out["session_audit"] = {"transcript_mb": round(os.path.getsize(transcripts[0]) / 1e6, 1), "events": a["events"], "tool_calls": a["tool_calls"],
                                "claims": a["claims_found"], "seconds": round(dt, 1)}
    rate = (out.get("diagnose_html_real_pages") or out["diagnose_html"])["pages_per_second"]
    out["arithmetic_only"] = {"statement": f"at {rate} pages/s on one core (real-size pages), 1,000,000 saved pages would take about "
                                           f"{round(1_000_000 / rate / 3600, 1)} core-hours of static analysis. "
                                           "This is arithmetic from the measured rate, not a run: nothing near a million pages has been processed, "
                                           "and fetching/rendering them would dominate the time."}
    (ROOT / "docs" / "THROUGHPUT.json").write_text(json.dumps(out, indent=1), encoding="utf8")
    return out


if __name__ == "__main__":
    print(json.dumps(main(), indent=1))
