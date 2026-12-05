"""Run session_audit on a real Claude Code transcript and write a shareable JSON summary.

Usage: python scripts/session_audit_report.py <transcript.jsonl> <project folder> <out.json>
The output keeps the claim text and verdict evidence only (no transcript content beyond the quoted claim)."""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from slopgate.session_audit import audit_session  # noqa: E402

t, project, out = sys.argv[1:4]
rep = audit_session(t, project)
slim = {k: rep[k] for k in ("events", "tool_calls", "claims_found", "counts", "unparseable_lines", "not_checked")}
slim["claims"] = [{k: c[k] for k in ("kind", "subject", "verdict", "transcript_line", "said", "evidence")} for c in rep["claims"]]
slim["run_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
slim["transcript_size_mb"] = round(Path(t).stat().st_size / 1e6, 1)
Path(out).write_text(json.dumps(slim, indent=1), encoding="utf8")
print(json.dumps({k: slim[k] for k in ("claims_found", "counts", "events", "tool_calls")}))
