#!/usr/bin/env python3
"""SlopGate MCP server — thin transport layer over the SlopGate core.

SlopGate verifies AI-generated vulnerability / bug reports against the actual
code before a human wastes time on them. This server exposes the core
pipeline (backend/slopgate/) as MCP tools so Vaibhav can connect it to his
Claude subscription (Claude Desktop / Claude Code) and audit a report
whenever he ships.

Transport: stdio (default, for Claude Desktop / Claude Code) or HTTP/SSE
(--transport sse, for Docker/Kubernetes where stdio is not available).
Server name: slopgate.

This file NEVER re-implements the pipeline. It imports the core package and
delegates. Every tool that needs the core checks that the core has actually
landed first; if it has not, the tool says so plainly instead of inventing
a verdict. See CORE ADAPTER notes below — the exact core method names are
taken from docs/API.md and the adapter tries the documented name first,
then close variants, so a small rename in the core does not break the
server silently.

Run:
    .venv/bin/python server.py            # stdio (what Claude launches)
    .venv/bin/python server.py --transport sse --port 8001   # HTTP/SSE
    .venv/bin/python server.py --core-status   # print core availability, exit

All SlopGate code was written fresh during the 1-7 Dec 2026 Zyrelyx sprint.
No Yuzu/Koda code was copied.
"""

from __future__ import annotations

import base64
import dataclasses
import hashlib
import json
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

# ---------------------------------------------------------------------------
# Path setup: the core package lives at <repo>/backend/slopgate/.
# Add <repo>/backend to sys.path so `import slopgate...` resolves.
# ---------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Verdict store: local JSONL log of verdicts this server has produced.
# The core owns the verdict; this file is only the server's receipt ledger
# so list_verdicts and the slopgate://verdicts resource work even when the
# FastAPI broker / Postgres store is not running.
DATA_DIR = Path(__file__).resolve().parent / "data"
VERDICTS_FILE = DATA_DIR / "verdicts.jsonl"

logging.basicConfig(stream=sys.stderr, level=logging.INFO)
log = logging.getLogger("slopgate-mcp")

# The core FixerAgent shells out to `pytest` (shutil.which) to run the
# regression test. When Claude launches this server via .venv/bin/python,
# the venv's bin dir is not on PATH, so make the venv's own pytest
# findable. sys.prefix is the venv dir itself (sys.executable may be a
# symlink to /usr/bin, so do not resolve it). This only prepends a PATH
# entry; it does not install or download anything.
_venv_bin = Path(sys.prefix) / ("Scripts" if os.name == "nt" else "bin")
if (_venv_bin / "pytest").exists() or (_venv_bin / "pytest.exe").exists():
    os.environ["PATH"] = str(_venv_bin) + os.pathsep + os.environ.get("PATH", "")

# ---------------------------------------------------------------------------
# CORE ADAPTER
# Documented interface (docs/API.md, Day 1, 2 Dec 2026):
#   slopgate.pipeline.run_pipeline(report_text, repo_url, commit) -> Verdict
#       LANDED 2 Dec (Day 1).
#   slopgate.evidence.EvidenceAgent.check(repo_url, commit, claims)
#       -> EvidenceReport (per-claim EXISTS / MISSING + paths + line numbers).
#       claims are slopgate.models.Claim(kind, value, path=None).
#       LANDED 2 Dec. slopgate.evidence.acquire_repo(repo_url, commit)
#       -> (checkout_path, error) is also used by reproduce_poc.
#   slopgate.reproducer.ReproducerAgent.run(poc_code, language=None,
#       repo_path=None, extra_files=None) -> ReproducerResult with
#       exit_code / stdout / stderr / crash / reproduced / timed_out.
#       LANDED 2 Dec. Sandbox: 20s timeout, no network.
#   slopgate.fixer.FixerAgent — minimal patch + regression test.
#       LANDED 2 Dec (Day 1).
#   slopgate.judge — verdict + Ed25519-signed receipt, hash-chained log.
#       LANDED 2 Dec (Day 1).
#   slopgate.models — dataclasses: Claim, EvidenceItem, EvidenceReport,
#       ParsedReport, ReproducerResult, DuplicateMatch, FixResult, Receipt,
#       Verdict, VerdictLabel, ClaimStatus. LANDED 2 Dec; every dataclass
#       has a to_dict() used for JSON output.
#   slopgate.slop — Slop Diagnosis engine (added 2 Dec ~14:40 GMT).
#       LANDED 2 Dec ~14:48 GMT. Real interface:
#         diagnose_html(html: str, url: str | None = None,
#                       patterns: dict | None = None) -> dict
#         detect_markers(html) -> {marker_id: [evidence, ...]}
#         distill_signatures(per_example_hits, example_urls) -> [signatures]
#         load_patterns(path=None) -> {"metadata": {...}, "signatures": [...]}
#         MARKERS: list of 15 seed markers (id, name, category, what,
#           why_slop, human_alternative, weight).
#       diagnose_html returns a dict:
#         {url, slop_score (0-100), band, findings: [{marker_id, name,
#          category, evidence: [fragments], why_slop, fix,
#          recurrence: {examples_seen_in, examples_analysed, share,
#          statement: "seen in K of N analysed examples"}}],
#          markers_found, markers_checked,
#          corpus: {examples_analysed (N), signatures_distilled (M),
#          summary}}
#       Scoring is against DISTILLED signatures (distill_signatures keeps
#       a marker only if seen in >= max(3, 2%) of examples), not raw
#       examples. Quality summary: "N examples analysed, M recurring
#       patterns distilled, each pattern verified across at least K
#       independent examples", where K = max(3, ceil(2% of N)), the
#       engine's own distill threshold.
#       KNOWN CORE BUG (flagged to the backend agent, worked around in
#       _run_slop_engine): load_patterns()' seed fallback builds
#       signatures with key "id" instead of "marker_id", so
#       diagnose_html raises KeyError 'marker_id' when
#       backend/data/slop-patterns.json does not exist yet. The adapter
#       retries with patterns built from the engine's own MARKERS, and
#       the output then honestly says the corpus is not built yet.
#       Corpus numbers come only from the engine; never a billion, never
#       invented. The mined corpus doc is docs/slop-markers-mined.md
#       (N=95, M=20, K>=2) — the engine's seed list is the separate
#       15-marker set above; merging the two is a backend follow-up.
#
# The core is being built in parallel by another agent and may not have
# landed yet. Every import below is defensive and every tool checks
# CORE_STATUS before delegating. Nothing here fabricates a verdict.
# ---------------------------------------------------------------------------

CORE_STATUS: dict[str, Any] = {
    "core_available": False,
    "backend_dir": str(BACKEND_DIR),
    "backend_dir_exists": BACKEND_DIR.is_dir(),
    "missing": [],
    "notes": [],
}


def _try_import(module: str, names: list[str]) -> dict[str, Any]:
    """Import `names` from `module`; return what resolved, record the rest."""
    found: dict[str, Any] = {}
    try:
        mod = __import__(module, fromlist=names)
    except Exception as exc:  # core not landed yet, or mid-build import error
        CORE_STATUS["missing"].append(f"{module}: {type(exc).__name__}: {exc}")
        return found
    for name in names:
        obj = getattr(mod, name, None)
        if obj is None:
            CORE_STATUS["missing"].append(f"{module}.{name}: not defined yet")
        else:
            found[name] = obj
    return found


_pipeline = _try_import("slopgate.pipeline", ["run_pipeline", "_resolve_repo_path"])
_dedup_mod = _try_import("slopgate.dedup", ["DedupAgent", "seed_adversarial_reports"])
_evidence = _try_import(
    "slopgate.evidence", ["EvidenceAgent", "acquire_repo"]
)
_reproducer = _try_import("slopgate.reproducer", ["ReproducerAgent"])
_fixer = _try_import("slopgate.fixer", ["FixerAgent"])
_slop = _try_import(
    "slopgate.slop",
    ["diagnose_html", "detect_markers", "distill_signatures", "load_patterns",
     "remediate_html", "MARKERS"],
)
_models = _try_import(
    "slopgate.models",
    [
        "Claim",
        "EvidenceItem",
        "EvidenceReport",
        "ParsedReport",
        "ReproducerResult",
        "DuplicateMatch",
        "FixResult",
        "Receipt",
        "Verdict",
        "VerdictLabel",
        "ClaimStatus",
    ],
)

run_pipeline = _pipeline.get("run_pipeline")
EvidenceAgent = _evidence.get("EvidenceAgent")
acquire_repo = _evidence.get("acquire_repo")
ReproducerAgent = _reproducer.get("ReproducerAgent")
FixerAgent = _fixer.get("FixerAgent")
CoreClaim = _models.get("Claim")
slop_diagnose_html = _slop.get("diagnose_html")
slop_load_patterns = _slop.get("load_patterns")
slop_remediate_html = _slop.get("remediate_html")
slop_markers = _slop.get("MARKERS")

CORE_STATUS["core_available"] = run_pipeline is not None
CORE_STATUS["evidence_available"] = EvidenceAgent is not None
CORE_STATUS["reproducer_available"] = ReproducerAgent is not None
CORE_STATUS["fixer_available"] = FixerAgent is not None
CORE_STATUS["slop_available"] = slop_diagnose_html is not None
if not CORE_STATUS["slop_available"]:
    CORE_STATUS["notes"].append(
        "Slop Diagnosis engine (backend/slopgate/slop.py) has not landed "
        "yet. diagnose_slop returns core_unavailable until it does; the "
        "expected interface is documented in the CORE ADAPTER section of "
        "server.py."
    )
if not CORE_STATUS["core_available"]:
    CORE_STATUS["notes"].append(
        "Core package backend/slopgate/ has not landed yet (built in parallel). "
        "Tools that need the core return core_unavailable instead of a verdict. "
        "list_verdicts and the slopgate://verdicts resource still work from the "
        "local verdict ledger."
    )

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _json_default(obj: Any) -> Any:
    """JSON fallback: dataclasses, bytes (base64), datetimes, sets, objects."""
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return dataclasses.asdict(obj)
    if isinstance(obj, (bytes, bytearray)):
        return {"__bytes_b64__": base64.b64encode(bytes(obj)).decode("ascii")}
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, (set, frozenset)):
        return sorted(obj, key=repr)
    if hasattr(obj, "to_dict"):
        return obj.to_dict()
    if hasattr(obj, "__dict__"):
        return vars(obj)
    return repr(obj)


def _to_jsonable(obj: Any) -> Any:
    """Round-trip through JSON so dataclasses/bytes become plain JSON."""
    return json.loads(json.dumps(obj, default=_json_default))


def _ok(tool: str, **fields: Any) -> str:
    payload = {"status": "ok", "tool": tool, **fields}
    return json.dumps(_to_jsonable(payload), indent=2)


def _core_unavailable(tool: str, need: str) -> str:
    """Honest failure: the core has not landed, so no verdict is invented."""
    return json.dumps(
        {
            "status": "core_unavailable",
            "tool": tool,
            "needs": need,
            "detail": (
                "The SlopGate core package (backend/slopgate/) is not available "
                "in this checkout yet, so this tool cannot run the real "
                "pipeline. No verdict has been produced and none was faked. "
                "Once the core lands, restart this server and retry."
            ),
            "core_status": CORE_STATUS,
        },
        indent=2,
    )


def _call_first(obj: Any, method_names: list[str], *args: Any, **kwargs: Any) -> Any:
    """Call the first existing method on an agent object.

    The core's exact method names are documented in docs/API.md but may
    shift while it is being built; try the documented name first, then
    close variants. Raises AttributeError if none exists.
    """
    for name in method_names:
        method = getattr(obj, name, None)
        if callable(method):
            return method(*args, **kwargs)
    raise AttributeError(
        f"{type(obj).__name__} has none of these methods: {method_names}. "
        "The core API changed — update the CORE ADAPTER section of server.py."
    )


def _verdict_id(record: dict[str, Any]) -> str:
    blob = json.dumps(record, sort_keys=True, default=str).encode()
    return "sg-" + hashlib.sha256(blob).hexdigest()[:12]


def _read_verdicts() -> list[dict[str, Any]]:
    if not VERDICTS_FILE.exists():
        return []
    out: list[dict[str, Any]] = []
    for line in VERDICTS_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return out


def _store_verdict(record: dict[str, Any]) -> dict[str, Any]:
    """Append a verdict to the local hash-chained ledger and return it."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    previous = _read_verdicts()
    prev_hash = previous[-1]["record_hash"] if previous else "genesis"
    stored = {
        "id": _verdict_id(record),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "prev_hash": prev_hash,
        **_to_jsonable(record),
    }
    blob = json.dumps(stored, sort_keys=True, default=str).encode()
    stored["record_hash"] = hashlib.sha256(prev_hash.encode() + blob).hexdigest()
    with VERDICTS_FILE.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(stored, default=str) + "\n")
    return stored


# ---------------------------------------------------------------------------
# MCP server (official Python SDK, mcp 2.x — MCPServer is the v2 name for
# what v1 called FastMCP).
# ---------------------------------------------------------------------------

from mcp.server.mcpserver import MCPServer  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

server = MCPServer(
    name="slopgate",
    title="SlopGate",
    description=(
        "Verifies AI-generated vulnerability/bug reports against the actual "
        "code: deterministic evidence checks, sandboxed PoC reproduction, "
        "deduplication and a signed verdict (CONFIRMED / UNCONFIRMED / "
        "HALLUCINATED / DUPLICATE), plus a minimal fix for reproduced bugs."
    ),
    instructions=(
        "Use audit_report when the user pastes a vulnerability or bug report "
        "and wants to know whether it is real. The verdict rests on "
        "deterministic evidence (does the file/function/commit exist at the "
        "pinned commit?) and a sandboxed reproduction, not on the report's "
        "wording. Never present a verdict the pipeline did not produce. "
        "If a tool returns status core_unavailable, say so plainly and do "
        "not guess a verdict."
    ),
)


class ClaimInput(BaseModel):
    """One checkable claim from a report, for verify_claims.

    kind=file: does this path exist at the pinned commit?
    kind=function/symbol: is this symbol defined in the given file (or anywhere)?
    kind=commit: does this commit hash exist in the repo?
    kind=version: is this version/tag in scope?
    """

    kind: Literal["file", "function", "symbol", "commit", "version"] = Field(
        description="What kind of claim this is."
    )
    path: str | None = Field(
        default=None,
        description="Repo-relative file path (for file/function claims).",
    )
    name: str | None = Field(
        default=None,
        description="Function/symbol name (for function claims).",
    )
    value: str | None = Field(
        default=None,
        description="Commit hash or version string (for commit/version claims).",
    )


# One dedup store for the life of the server (seeded like the broker), so a
# reworded resubmission in the same session comes back DUPLICATE.
_DEDUP = None
if _dedup_mod.get("DedupAgent"):
    _DEDUP = _dedup_mod["DedupAgent"]()
    try:
        _dedup_mod["seed_adversarial_reports"](_DEDUP)
    except Exception:  # seeding is a convenience, never a startup failure
        log.exception("dedup seeding failed")


_JUDGE = None


def _judge():
    """One signer for this install: the key is created once and kept in data/,
    so every receipt verifies against the same public key."""
    global _JUDGE
    if _JUDGE is None:
        import base64
        import os as _os

        from slopgate.judge import JudgeAgent
        key_file = DATA_DIR / "signing_key.b64"
        try:
            if not key_file.exists():
                DATA_DIR.mkdir(parents=True, exist_ok=True)
                key_file.write_text(base64.b64encode(_os.urandom(32)).decode(), encoding="utf-8")
            _JUDGE = JudgeAgent(signing_key_seed=base64.b64decode(key_file.read_text(encoding="utf-8")))
        except Exception:  # an unreadable key file must not stop audits
            log.exception("signing key file unusable; using a key for this session only")
            _JUDGE = JudgeAgent()
    return _JUDGE


def _local_repo(ref: str) -> str:
    """'demo-repos/py-buggy' -> absolute path under the project root; URLs and
    absolute paths pass through."""
    if "://" in ref or ref.startswith("git@") or Path(ref).is_absolute():
        return ref
    resolve = _pipeline.get("_resolve_repo_path")
    cand = resolve(ref) if resolve else None
    return cand if cand and Path(cand).exists() else ref


@server.tool()
def audit_report(
    report_text: str,
    repo_url: str = "",
    commit: str = "HEAD",
    repo_path: str = "",
) -> str:
    """Audit a vulnerability/bug report end to end and return a verdict.

    Runs the full SlopGate pipeline (parse -> deterministic evidence ->
    reproduction -> dedup -> fixer -> judge) against the repo at the pinned
    commit. The report's PoC code is EXECUTED on this machine: sandboxed
    (no network, no writes outside a temp dir) only on Linux with
    bubblewrap; on Windows and macOS it runs as a plain subprocess, so audit
    only reports whose PoC you would run by hand. Returns CONFIRMED, UNCONFIRMED, HALLUCINATED or
    DUPLICATE, with an evidence summary, reproduction result and the
    Ed25519-signed receipt. This is the main tool: paste a report, get a
    verdict a maintainer can act on without reading the report first.

    Give ``repo_url`` (a git URL), ``repo_path`` (a local folder), or either
    one alone: a local folder passed as ``repo_url`` is treated as ``repo_path``.

    ``repo_path`` is an optional local checkout to check against instead
    of cloning ``repo_url`` — e.g. ``demo-repos/py-buggy`` for the seeded
    demo repos, which have no public remote to clone. Relative paths are
    relative to the SlopGate project root.
    """
    if run_pipeline is None:
        return _core_unavailable("audit_report", "slopgate.pipeline.run_pipeline")
    repo_url, repo_path = repo_url.strip(), repo_path.strip()
    if not repo_url and not repo_path:
        return json.dumps({"status": "error", "tool": "audit_report",
                           "detail": "pass repo_url (a git URL) or repo_path (a local folder such as demo-repos/py-buggy)"}, indent=2)
    if repo_url and not repo_path and "://" not in repo_url and not repo_url.startswith("git@")             and _local_repo(repo_url) != repo_url:
        repo_path = repo_url  # a local folder given as repo_url
    repo_url = repo_url or repo_path  # the receipt records this label
    try:
        verdict = run_pipeline(report_text, repo_url, commit,
                               dedup_agent=_DEDUP, judge=_judge(), repo_path=repo_path or None)
    except Exception as exc:  # pipeline failure is a failure, not a verdict
        log.exception("audit_report pipeline failed")
        return json.dumps(
            {
                "status": "error",
                "tool": "audit_report",
                "detail": f"Pipeline raised {type(exc).__name__}: {exc}",
            },
            indent=2,
        )
    # Prefer the core's own to_dict(): it names the label "verdict" and
    # serialises nested dataclasses (evidence, reproducer, fix, receipt).
    # (dataclasses.asdict would name it "label" and leak enum objects.)
    if hasattr(verdict, "to_dict"):
        record = verdict.to_dict()
    else:
        record = _to_jsonable(verdict)
    stored = _store_verdict(
        {
            "tool": "audit_report",
            "repo_url": repo_url,
            "commit": commit,
            "repo_path": repo_path or None,
            "report_text": report_text,
            "verdict": record,
        }
    )
    return _ok(
        "audit_report",
        verdict=record,
        verdict_id=stored["id"],
        receipt=record.get("receipt") if isinstance(record, dict) else None,
        note=(
            "Verdict stored in the local ledger; see list_verdicts or the "
            "slopgate://verdicts resource."
        ),
    )


@server.tool()
def verify_claims(
    repo_url: str,
    claims: list[ClaimInput],
    commit: str = "HEAD",
) -> str:
    """Deterministic evidence check only — no LLM.

    Checks each claim against the repo at the pinned commit: does the file
    exist, is the function/symbol defined there, does the commit hash exist,
    is the version in scope? Each claim comes back EXISTS or MISSING with
    file paths and line numbers. This is the anti-hallucination gate: a
    report citing a function that does not exist dies here in seconds.
    """
    if EvidenceAgent is None or CoreClaim is None:
        return _core_unavailable("verify_claims", "slopgate.evidence.EvidenceAgent")
    if not repo_url.strip():
        return json.dumps({"status": "error", "tool": "verify_claims",
                           "detail": "repo_url is empty: pass a git URL or a local path such as demo-repos/py-buggy"}, indent=2)
    repo_url = _local_repo(repo_url.strip())
    # Map the MCP claim shape onto the core's Claim(kind, value, path):
    # file -> value is the repo-relative path; function/symbol -> value is
    # the name; commit/version -> value is the hash or version string.
    core_claims = []
    for c in claims:
        if c.kind == "file":
            core_claims.append(CoreClaim(kind="file", value=c.path or c.value or "", path=c.path))
        elif c.kind in ("function", "symbol"):
            core_claims.append(CoreClaim(kind=c.kind, value=c.name or c.value or "", path=c.path))
        else:  # commit, version
            core_claims.append(CoreClaim(kind=c.kind, value=c.value or "", path=c.path))
    try:
        agent = EvidenceAgent()
        report = _call_first(agent, ["check"], repo_url, commit, core_claims)
    except Exception as exc:
        log.exception("verify_claims failed")
        return json.dumps(
            {
                "status": "error",
                "tool": "verify_claims",
                "detail": f"EvidenceAgent raised {type(exc).__name__}: {exc}",
            },
            indent=2,
        )
    return _ok(
        "verify_claims",
        repo_url=repo_url,
        commit=commit,
        evidence=_to_jsonable(report),
    )


@server.tool()
def reproduce_poc(
    repo_url: str,
    poc_code: str,
    commit: str = "HEAD",
    language: str = "python",
) -> str:
    """Run a proof-of-concept in the sandbox and report what happened.

    The PoC runs in a subprocess with a 20 second timeout, in a temp copy of
    the repo. With bubblewrap (Linux) it also has no network and cannot write
    outside the temp dir. Without bubblewrap (Windows, macOS) the network and
    filesystem are NOT blocked: the result says so in `containment`, so only
    run PoCs you would run by hand. Returns the exit code,
    stdout (truncated) and whether it crashed. A crash / non-zero exit
    matching the report's claim is a reproduction; anything needing network
    comes back as cannot-reproduce, never as a faked success.
    Supported languages in the demo: python, typescript.
    """
    if ReproducerAgent is None:
        return _core_unavailable(
            "reproduce_poc", "slopgate.reproducer.ReproducerAgent"
        )
    # The core reproducer takes (poc_code, language, repo_path): acquire the
    # checkout with the core's own acquire_repo (local paths used in place,
    # remote URLs cloned) and hand the checkout to the sandbox, which copies
    # it into the temp dir — the original repo is never written to.
    repo_url = _local_repo(repo_url.strip())
    repo_path = None
    if acquire_repo is not None:
        try:
            checkout, repo_error = acquire_repo(repo_url, commit)
        except Exception as exc:
            return json.dumps(
                {
                    "status": "error",
                    "tool": "reproduce_poc",
                    "detail": f"acquire_repo raised {type(exc).__name__}: {exc}",
                },
                indent=2,
            )
        if repo_error:
            return json.dumps(
                {
                    "status": "error",
                    "tool": "reproduce_poc",
                    "detail": f"could not acquire repo {repo_url}@{commit}: {repo_error}",
                },
                indent=2,
            )
        repo_path = checkout
    try:
        agent = ReproducerAgent()
        result = _call_first(
            agent,
            ["run", "reproduce", "run_poc"],
            poc_code,
            language,
            repo_path,
        )
    except TypeError:
        # Core method may take kwargs instead of positionals; retry.
        try:
            result = _call_first(
                agent,
                ["run", "reproduce", "run_poc"],
                poc_code=poc_code,
                language=language,
                repo_path=repo_path,
            )
        except Exception as exc:
            log.exception("reproduce_poc failed")
            return json.dumps(
                {
                    "status": "error",
                    "tool": "reproduce_poc",
                    "detail": f"ReproducerAgent raised {type(exc).__name__}: {exc}",
                },
                indent=2,
            )
    except Exception as exc:
        log.exception("reproduce_poc failed")
        return json.dumps(
            {
                "status": "error",
                "tool": "reproduce_poc",
                "detail": f"ReproducerAgent raised {type(exc).__name__}: {exc}",
            },
            indent=2,
        )
    return _ok(
        "reproduce_poc",
        repo_url=repo_url,
        commit=commit,
        language=language,
        result=_to_jsonable(result),
    )


@server.tool()
def propose_fix(
    repo_url: str,
    bug_summary: str,
    commit: str = "HEAD",
    poc_code: str = "",
    language: str = "python",
    reproducer_stdout: str = "",
    reproducer_stderr: str = "",
    function_name: str = "",
    file_hint: str = "",
) -> str:
    """Draft a minimal patch + regression test for a reproduced bug.

    Only meaningful after a bug has been reproduced (see reproduce_poc or
    an audit_report verdict of CONFIRMED). Give the PoC code and this tool
    runs it in the sandbox first to capture the crash output, unless you
    pass reproducer_stdout / reproducer_stderr directly. Returns the patch
    diff and a regression test; the core runs the test suite on the changed
    files and reports whether it passes. The patch is a draft for a human
    to review — it is never applied to the repo by this tool.
    """
    if FixerAgent is None:
        return _core_unavailable("propose_fix", "slopgate.fixer.FixerAgent")
    if not poc_code.strip() and not (reproducer_stdout or reproducer_stderr):
        return json.dumps(
            {
                "status": "error",
                "tool": "propose_fix",
                "detail": (
                    "Nothing to fix from: pass poc_code (the tool reproduces "
                    "it first) or reproducer_stdout/reproducer_stderr from "
                    "an earlier reproduce_poc call."
                ),
            },
            indent=2,
        )
    repo_url = _local_repo(repo_url.strip())
    repo_path = None
    if acquire_repo is not None:
        try:
            checkout, repo_error = acquire_repo(repo_url, commit)
        except Exception as exc:
            return json.dumps(
                {
                    "status": "error",
                    "tool": "propose_fix",
                    "detail": f"acquire_repo raised {type(exc).__name__}: {exc}",
                },
                indent=2,
            )
        if repo_error:
            return json.dumps(
                {
                    "status": "error",
                    "tool": "propose_fix",
                    "detail": f"could not acquire repo {repo_url}@{commit}: {repo_error}",
                },
                indent=2,
            )
        repo_path = checkout
    # No crash output supplied: reproduce the PoC first so the fixer knows
    # the exception and the crashing file/line.
    stdout, stderr = reproducer_stdout, reproducer_stderr
    if poc_code.strip() and not (stdout or stderr):
        if ReproducerAgent is None:
            return _core_unavailable(
                "propose_fix", "slopgate.reproducer.ReproducerAgent"
            )
        try:
            repro = ReproducerAgent().run(
                poc_code, language, repo_path
            )
            repro_d = _to_jsonable(repro)
            stdout = repro_d.get("stdout", "")
            stderr = repro_d.get("stderr", "")
            if not repro_d.get("crash"):
                return json.dumps(
                    {
                        "status": "ok",
                        "tool": "propose_fix",
                        "fix": {"attempted": False},
                        "note": (
                            "The PoC did not crash against this checkout, so "
                            "there is nothing to fix. Reproducer result: "
                            f"{json.dumps(repro_d)}"
                        ),
                    },
                    indent=2,
                )
        except Exception as exc:
            log.exception("propose_fix reproducer step failed")
            return json.dumps(
                {
                    "status": "error",
                    "tool": "propose_fix",
                    "detail": f"ReproducerAgent raised {type(exc).__name__}: {exc}",
                },
                indent=2,
            )
    try:
        agent = FixerAgent()
        result = _call_first(
            agent,
            ["propose_fix", "fix", "draft_fix"],
            repo_path,
            poc_code,
            stdout,
            stderr,
            function_name or None,
            file_hint or None,
        )
    except TypeError:
        try:
            result = _call_first(
                agent,
                ["propose_fix", "fix", "draft_fix"],
                repo_path=repo_path,
                poc_code=poc_code,
                reproducer_stdout=stdout,
                reproducer_stderr=stderr,
                function_name=function_name or None,
                file_hint=file_hint or None,
            )
        except Exception as exc:
            log.exception("propose_fix failed")
            return json.dumps(
                {
                    "status": "error",
                    "tool": "propose_fix",
                    "detail": f"FixerAgent raised {type(exc).__name__}: {exc}",
                },
                indent=2,
            )
    except Exception as exc:
        log.exception("propose_fix failed")
        return json.dumps(
            {
                "status": "error",
                "tool": "propose_fix",
                "detail": f"FixerAgent raised {type(exc).__name__}: {exc}",
            },
            indent=2,
        )
    return _ok(
        "propose_fix",
        repo_url=repo_url,
        commit=commit,
        bug_summary=bug_summary,
        fix=_to_jsonable(result),
        note="Draft only — review the patch before applying it; nothing was written to the repo.",
    )


# ---------------------------------------------------------------------------
# Slop Diagnosis helpers
# ---------------------------------------------------------------------------

SLOP_FETCH_TIMEOUT_SECONDS = 15
SLOP_FETCH_MAX_BYTES = 1_000_000


def _fetch_url_html(url: str) -> tuple[str | None, str | None]:
    """Fetch a page's raw HTML (static HTML only, no JS rendering).

    Returns (html, error). 15s timeout, 1MB cap, redirects followed.
    Only used when the caller gave a URL and the engine has no
    diagnose_url of its own.
    """
    import urllib.error
    import urllib.request

    from urllib.parse import urlparse

    parts = urlparse(url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return None, (f"url must start with http:// or https:// (got {url[:80]!r}); "
                      "for a local file pass its contents as html")
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": "SlopGate/0.1 (Slop Diagnosis)"}
        )
        with urllib.request.urlopen(req, timeout=SLOP_FETCH_TIMEOUT_SECONDS) as resp:
            if urlparse(resp.geturl()).scheme not in ("http", "https"):
                return None, f"{url} redirected to a non-http address; refused"
            raw = resp.read(SLOP_FETCH_MAX_BYTES + 1)
    except urllib.error.HTTPError as exc:
        return None, f"HTTP {exc.code} fetching {url}"
    except Exception as exc:
        return None, f"could not fetch {url}: {type(exc).__name__}: {exc}"
    if len(raw) > SLOP_FETCH_MAX_BYTES:
        return None, f"page at {url} is over the 1MB fetch cap"
    charset = "utf-8"
    try:
        content_type = resp.headers.get_content_charset()  # type: ignore[attr-defined]
        if content_type:
            charset = content_type
    except Exception:
        pass  # no usable charset header: keep the default and decode with errors="replace"
    return raw.decode(charset, errors="replace"), None


def _seed_patterns_from_markers() -> dict:
    """Build a patterns dict from the engine's own MARKERS seed list.

    Workaround for the core bug where load_patterns()' seed fallback
    uses key "id" instead of "marker_id" (see CORE ADAPTER notes): when
    backend/data/slop-patterns.json does not exist yet, diagnose_html
    raises KeyError 'marker_id'. These seed signatures are honest about
    it — examples_seen_in 0, method says the corpus is not built yet.
    """
    markers = slop_markers or []
    return {
        "metadata": {
            "examples_analysed": 0,
            "signatures_distilled": len(markers),
            "method": ("seed markers — corpus (data/slop-patterns.json) "
                       "not built yet; run scripts/build-corpus.py"),
            "generated_at": None,
        },
        "signatures": [
            {
                **{k: v for k, v in m.items() if k != "id"},
                "marker_id": m.get("id"),
                "examples_seen_in": 0,
                "share": 0.0,
                "example_urls": [],
            }
            for m in markers
        ],
    }


def _normalise_slop_diagnosis(raw: Any, url: str | None) -> dict[str, Any]:
    """Normalise the engine's diagnose_html dict into the tool's output.

    Real engine shape (slopgate.slop, landed 2 Dec): {url, slop_score,
    band, findings: [{marker_id, name, category, evidence: [fragments],
    why_slop, fix, recurrence: {examples_seen_in, examples_analysed,
    share, statement}}], markers_found, markers_checked,
    corpus: {examples_analysed (N), signatures_distilled (M), summary}}.

    Builds the quality summary: "N examples analysed, M recurring
    patterns distilled, each pattern verified across at least K
    independent examples", where K = max(3, ceil(2% of N)) — the
    engine's own distill threshold, i.e. the verification floor every
    distilled pattern met. When the corpus has not been built yet
    (N == 0, seed signatures), the summary says so plainly instead of
    claiming verified counts. Per-finding recurrence is the engine's own
    statement, e.g. "seen in 214 of 300 analysed examples".
    """
    import math

    d = _to_jsonable(raw)
    if not isinstance(d, dict):
        d = {"diagnosis": d}

    corpus = d.get("corpus") or {}
    if not isinstance(corpus, dict):
        corpus = {}
    n = corpus.get("examples_analysed", d.get("examples_analysed"))
    m = corpus.get("signatures_distilled", d.get("signatures_distilled"))
    if isinstance(n, int) and n > 0 and isinstance(m, int):
        # the floor the engine measured, not a recomputed one
        k_floor = corpus.get("k_floor") if isinstance(corpus.get("k_floor"), int) else max(3, math.ceil(0.02 * n))
        quality_text = (
            f"{n} examples analysed, {m} recurring patterns distilled, "
            f"each pattern verified across at least {k_floor} independent "
            "examples"
        )
        min_verify: int | None = k_floor
    elif isinstance(n, int) and n == 0 and isinstance(m, int) and m > 0:
        quality_text = (
            "Corpus empty — 0 examples analysed, so diagnosis used "
            f"{m} seed signatures only (the corpus build kept no "
            "distilled patterns). Seed markers are unverified: their "
            "recurrence counts are not real measurements. Build the real "
            "corpus (scripts/build-corpus.py with reachable examples) "
            "for verified counts."
        )
        min_verify = None
    elif isinstance(n, int) and n == 0:
        quality_text = (
            "Corpus empty — 0 examples analysed, 0 patterns distilled. "
            "No markers could match, so a clean result here means "
            "nothing was checked, not that the page is clean. Build the "
            "corpus (scripts/build-corpus.py) before trusting a result."
        )
        min_verify = None
    else:
        quality_text = (
            "Corpus stats not reported by the Slop Diagnosis engine — "
            "the number of examples analysed and patterns distilled is "
            "unknown; no corpus size is claimed here."
        )
        min_verify = None
    quality_summary = {
        "examples_analysed": n,
        "patterns_distilled": m,
        "min_verification_examples": min_verify,
        "text": quality_text,
    }

    findings = d.get("findings", d.get("markers", []))
    if isinstance(findings, dict):
        findings = [findings]
    markers: list[dict[str, Any]] = []
    for f in findings or []:
        if not isinstance(f, dict):
            f = {"evidence": str(f)}
        rec = f.get("recurrence") or {}
        if not isinstance(rec, dict):
            rec = {}
        count = rec.get("examples_seen_in", f.get("recurrence_count", f.get("seen_in")))
        total = rec.get("examples_analysed", f.get("recurrence_total", f.get("of_total", n)))
        statement = rec.get("statement")
        if not statement:
            if isinstance(count, int) and isinstance(total, int) and total > 0:
                statement = f"seen in {count} of {total} analysed examples"
            elif isinstance(count, int):
                statement = f"seen in {count} analysed examples (total not reported)"
            else:
                statement = "recurrence not reported by the engine"
        evidence = f.get("evidence", f.get("excerpt", f.get("match")))
        if isinstance(evidence, list):
            evidence = evidence  # keep the engine's evidence fragments as-is
        markers.append(
            {
                "pattern_id": f.get("marker_id", f.get("pattern_id", f.get("marker", f.get("id")))),
                "name": f.get("name"),
                "category": f.get("category"),
                "evidence": evidence,
                "why_slop": f.get("why_slop", f.get("why", f.get("reason"))),
                "fix": f.get("fix", f.get("fix_at_root", f.get("human_alternative", f.get("recommendation")))),
                "recurrence_count": count,
                "recurrence_total": total,
                "recurrence": statement,
            }
        )

    out: dict[str, Any] = {
        "url": url,
        "quality_summary": quality_summary,
        "markers": markers,
        "marker_count": len(markers),
        "slop_score": d.get("slop_score", d.get("overall_score", d.get("score"))),
        "band": d.get("band", d.get("verdict", d.get("overall_verdict"))),
        "markers_checked": d.get("markers_checked"),
    }
    for key, value in d.items():
        if key not in out and key not in ("findings", "markers", "corpus"):
            out[key] = value
    return out


def _run_slop_engine(url: str | None, html: str | None) -> Any:
    """Call slopgate.slop.diagnose_html(html, url).

    The engine has no diagnose_url; URL input is fetched to HTML by the
    tool first (see diagnose_slop). Two degraded-corpus behaviours, both
    honest about what they are:
      - If the loaded corpus has 0 signatures (the build ran and kept
        nothing, or the file is missing), diagnose against the engine's
        own 15 seed MARKERS instead of against nothing — a diagnosis
        that finds nothing because it checked nothing helps nobody.
        The output's quality summary says seed signatures were used.
      - If diagnose_html raises KeyError 'marker_id' (the known
        seed-fallback bug in load_patterns when the corpus file is
        absent), retry with the same seed patterns.
    """
    if slop_diagnose_html is None:
        raise RuntimeError("no Slop Diagnosis entry point found in slopgate.slop")
    patterns = None
    if slop_load_patterns is not None:
        try:
            loaded = slop_load_patterns()
            if not loaded.get("signatures"):
                patterns = _seed_patterns_from_markers()
                log.warning(
                    "Slop corpus has 0 signatures; diagnosing against "
                    "seed markers instead (quality summary will say so)."
                )
        except Exception:
            pass  # the corpus summary is optional context; diagnosis below still runs on the seed markers
    try:
        if patterns is not None:
            return slop_diagnose_html(html or "", url, patterns=patterns)
        return slop_diagnose_html(html or "", url)
    except TypeError:
        try:
            return slop_diagnose_html(html or "")
        except TypeError:
            return slop_diagnose_html(html or "", url=url)
    except KeyError as exc:
        if str(exc) != "'marker_id'":
            raise
        log.warning(
            "diagnose_html hit the seed-fallback KeyError 'marker_id' "
            "(corpus file absent); retrying with seed patterns from MARKERS."
        )
        return slop_diagnose_html(
            html or "", url, patterns=_seed_patterns_from_markers()
        )


@server.tool()
def diagnose_slop(url: str = "", html: str = "") -> str:
    """Diagnose why a page reads as AI slop, marker by marker.

    Give a URL or raw HTML (exactly one is required). The Slop Diagnosis
    engine scores the page against distilled recurring-pattern signatures
    — the shared patterns extracted across many slop examples, not raw
    examples — and returns each marker found, the exact evidence, why it
    reads as slop, and how to fix it at the root, plus the quality
    summary: how many examples were analysed, how many recurring patterns
    were distilled, and how many independent examples each pattern was
    verified across. Per-finding recurrence is reported as "seen in X of
    Y analysed examples". Corpus numbers come only from the engine and
    are never inflated; if the engine reports none, the tool says so.
    Honest limits: a URL is fetched as static HTML only (15s timeout,
    1MB cap, no JavaScript rendering), so JS-rendered pages may diagnose
    as empty — paste the rendered HTML instead in that case.
    """
    url = url.strip()
    html = html.strip()
    if bool(url) == bool(html):
        return json.dumps(
            {
                "status": "error",
                "tool": "diagnose_slop",
                "detail": "Pass exactly one of url or html.",
            },
            indent=2,
        )
    if not CORE_STATUS["slop_available"]:
        return _core_unavailable(
            "diagnose_slop",
            "slopgate.slop.diagnose_html",
        )
    # The engine has no diagnose_url: a URL is always fetched to static
    # HTML first (15s timeout, 1MB cap, no JS rendering).
    if url:
        fetched_html, fetch_error = _fetch_url_html(url)
        if fetch_error:
            return json.dumps(
                {"status": "error", "tool": "diagnose_slop", "detail": fetch_error},
                indent=2,
            )
        html = fetched_html or ""
    try:
        raw = _run_slop_engine(url or None, html or None)
    except Exception as exc:
        log.exception("diagnose_slop failed")
        return json.dumps(
            {
                "status": "error",
                "tool": "diagnose_slop",
                "detail": f"Slop Diagnosis engine raised {type(exc).__name__}: {exc}",
            },
            indent=2,
        )
    diagnosis = _normalise_slop_diagnosis(raw, url or None)
    return _ok("diagnose_slop", url=url or None, diagnosis=diagnosis)


@server.tool()
def remediate_slop(url: str = "", html: str = "") -> str:
    """Remediate a slop page: remove what can be removed safely, report
    what still needs a human.

    Give a URL or raw HTML (exactly one is required). The remediation
    engine removes only the markers that are safe to fix mechanically —
    chatbot leftovers, fake testimonials, comment/engagement bait lines
    (sentence-level removal, real content sharing a line is kept) and
    leading emojis — and re-scores the page. The other markers need a
    human decision (real numbers, real product imagery, a real palette,
    rewritten copy) and are returned as `still_needs_human` with the
    action each one needs, instead of being pretended fixed. Nothing is
    invented: no replacement copy, numbers or imagery are ever generated.
    Returns the remediated HTML, the before/after scores and bands, the
    change list, and what still needs a human. See docs/REMEDIATION.md.
    """
    url = url.strip()
    html = html.strip()
    if bool(url) == bool(html):
        return json.dumps(
            {
                "status": "error",
                "tool": "remediate_slop",
                "detail": "Pass exactly one of url or html.",
            },
            indent=2,
        )
    if slop_remediate_html is None:
        return _core_unavailable(
            "remediate_slop",
            "slopgate.slop.remediate_html",
        )
    if url:
        fetched_html, fetch_error = _fetch_url_html(url)
        if fetch_error:
            return json.dumps(
                {"status": "error", "tool": "remediate_slop", "detail": fetch_error},
                indent=2,
            )
        html = fetched_html or ""
    try:
        result = slop_remediate_html(html)
    except Exception as exc:
        log.exception("remediate_slop failed")
        return json.dumps(
            {
                "status": "error",
                "tool": "remediate_slop",
                "detail": f"Remediation engine raised {type(exc).__name__}: {exc}",
            },
            indent=2,
        )
    return _ok("remediate_slop", url=url or None,
               before=result["before"], after=result["after"],
               changes=result["changes"], skipped=result["skipped"],
               still_needs_human=result["still_needs_human"],
               remediated_html=result["html"])


@server.tool()
def list_verdicts(limit: int = 20, verdict: str = "", verdict_id: str = "") -> str:
    """List past verdicts (newest last) as short summaries.

    Each summary has id, time, verdict, title, confidence and record hash.
    Pass `verdict_id` (an id from the list) to get that one full record with
    its evidence and signed receipt.

    Reads the server's local verdict ledger (mcp-server/data/verdicts.jsonl).
    Optional `verdict` filters to one of CONFIRMED / UNCONFIRMED /
    HALLUCINATED / DUPLICATE. Works even when the core has not landed yet
    (returns an empty list until the first audit runs).
    """
    records = _read_verdicts()
    if verdict_id.strip():
        for rec in records:
            inner = rec.get("verdict") if isinstance(rec.get("verdict"), dict) else {}
            if verdict_id.strip() in (rec.get("id"), inner.get("id")):  # ledger id or the verdict's own id
                return _ok("list_verdicts", count=1, verdicts=[rec])
        return json.dumps({"status": "error", "tool": "list_verdicts",
                           "detail": f"no verdict with id {verdict_id.strip()!r}"}, indent=2)
    if verdict:
        wanted = verdict.strip().upper()

        def _label_of(rec: dict[str, Any]) -> str:
            # Current records store the label under verdict.verdict
            # (core to_dict shape); older test-run records stored it
            # under verdict.label (dataclasses.asdict shape).
            v = rec.get("verdict", {})
            if isinstance(v, dict):
                return str(v.get("verdict", v.get("label", ""))).upper()
            return str(v).upper()

        records = [r for r in records if _label_of(r) == wanted]
    total = len(records)
    records = records[-max(1, min(limit, 100)):]

    def _summary(rec: dict[str, Any]) -> dict[str, Any]:
        v = rec.get("verdict") if isinstance(rec.get("verdict"), dict) else {}
        return {"id": rec.get("id"), "created_at": rec.get("created_at"),
                "verdict": v.get("verdict", v.get("label")) if v else rec.get("verdict"),
                "title": (lambda t: t if len(t) <= 120 else t[:117] + "...")(str(v.get("title", ""))), "confidence": v.get("confidence"),
                "repo_url": v.get("repo_url"), "record_hash": rec.get("record_hash")}

    return _ok("list_verdicts", count=len(records), total=total,
               note="summaries only; pass verdict_id for one full record with its receipt",
               verdicts=[_summary(r) for r in records])


# ---------------------------------------------------------------------------
# GATE tools (v2): render-based page gate, repo claim-vs-code gate, divergent
# design brief, judge prep. Deterministic; no LLM sets a verdict. Code in
# backend/slopgate/gate/. Browser work runs in its own thread because the
# Playwright sync API refuses to start inside a running asyncio loop.
# ---------------------------------------------------------------------------
def _gate_thread(fn, *a, _timeout: int = 120, **kw):
    from concurrent.futures import ThreadPoolExecutor

    # Not a `with` block: its exit waits for the worker, which would make
    # the timeout a no-op. ponytail: a timed-out worker keeps running in the
    # background until it finishes; use a subprocess if it must be killed.
    ex = ThreadPoolExecutor(max_workers=1)
    try:
        return ex.submit(fn, *a, **kw).result(timeout=_timeout)
    finally:
        ex.shutdown(wait=False, cancel_futures=True)


def _gate_err(tool: str, exc: Exception) -> str:
    log.exception("%s failed", tool)
    detail = f"{type(exc).__name__}: {exc}"
    if "playwright" in detail.lower() or "Executable doesn't exist" in detail:
        detail = ("This tool drives a real browser, which is not installed yet. Run once: "
                  "`pip install playwright` then `playwright install chromium`. ("
                  + detail.splitlines()[0][:160] + ")")
    return json.dumps({"status": "error", "tool": tool, "detail": detail}, indent=2)


@server.tool()
def audit_site(urls: str, repo: str = "", read_only: bool = False, screenshots_dir: str = "") -> str:
    """Claim-vs-reality audit: does the product do what its own pages say?

    Reads every promise on the page, then tries it in a real browser: types a
    note and reloads (persistence), clicks buttons and watches the network
    (a "sent"/"saved" with no request), diffs log-like lines across loads and
    searches the shipped JS (hard-coded "live" evidence), scrolls sideways at
    375/768/1440 px, counts duplicate requests, and checks numbers in the copy
    against the repo. urls: one or more http(s) URLs, comma or newline
    separated. repo: optional local folder for the numbers and bundle checks.
    read_only=True for sites you do not own: loads pages only, never types,
    clicks or submits. Returns verdict, findings with proof, and what was not
    checked.
    """
    targets = [u.strip() for u in urls.replace("\n", ",").split(",") if u.strip()]
    if not targets or any(not u.lower().startswith(("http://", "https://")) for u in targets):
        return json.dumps({"status": "error", "tool": "audit_site", "detail": "Pass one or more http(s) URLs."}, indent=2)
    if repo and not Path(repo).is_dir():
        return json.dumps({"status": "error", "tool": "audit_site", "detail": f"Not a folder: {repo}"}, indent=2)
    try:
        from slopgate.audit.run import audit_site as _audit

        rep = _gate_thread(_audit, targets, shots_dir=screenshots_dir or None, repo=repo or None,
                           read_only=read_only, _timeout=600)
    except Exception as exc:
        return _gate_err("audit_site", exc)
    return _ok("audit_site", report=rep)


@server.tool()
def gate_page(url: str = "", html: str = "", facts_path: str = "", screenshots_dir: str = "") -> str:
    """Pass/fail gate for a RUNNING page, measured in a real browser at 1440/768/390px.

    Checks properties, not taste: dead links, console/script errors, broken
    images, placeholder copy, sideways scroll on phones, missing title/meta/
    og:image/favicon/h1, accessibility basics, template fingerprints measured
    from computed styles (identical card grids, icon tiles, eyebrow chips,
    gradient text, glow, default fonts), generic marketing copy, and a facts
    ledger (every number/quote/logo needs a source in facts.json). Returns
    verdict PASS/FAIL, blocking findings, everything else, and what was NOT
    checked. Pass exactly one of url (http/https) or html. Fix every blocking
    finding at the root, then call again until PASS.
    """
    url, html = url.strip(), html.strip()
    if bool(url) == bool(html):
        return json.dumps({"status": "error", "tool": "gate_page", "detail": "Pass exactly one of url or html."}, indent=2)
    if url and not url.lower().startswith(("http://", "https://")):
        return json.dumps({"status": "error", "tool": "gate_page", "detail": "Only http(s) URLs."}, indent=2)
    try:
        from slopgate.gate import gate_page as _gp

        rep = _gate_thread(_gp, url or None, html or None, facts_path or None, screenshots_dir or None)
    except Exception as exc:
        return _gate_err("gate_page", exc)
    return _ok("gate_page", report=rep)


@server.tool()
def gate_repo(path: str, facts_path: str = "") -> str:
    """Claim-versus-reality gate for a project folder, plus judge prep.

    README says 'AI-powered' -> a model call must exist. README says N tests
    -> N must exist. Flags stub links/handlers, fake async, random numbers
    shown as metrics, mocked UI data, committed AI-assistant config files,
    single giant commit, committed .env, missing run steps. Also returns the
    10 questions judges ask, each answered from evidence or marked UNBACKED,
    and a real-vs-mocked list. Local folder only; reads, never modifies.
    """
    try:
        from pathlib import Path as _P

        if not path.strip():
            return json.dumps({"status": "error", "tool": "gate_repo",
                               "detail": "path is empty: pass the project folder to check"}, indent=2)
        path = _local_repo(path.strip())
        if not _P(path).is_dir():
            return json.dumps({"status": "error", "tool": "gate_repo", "detail": f"Not a folder: {path}"}, indent=2)
        from slopgate.gate import gate_repo as _gr

        rep = _gr(path, facts_path or None)
    except Exception as exc:
        return _gate_err("gate_repo", exc)
    return _ok("gate_repo", report=rep)


def _err(tool: str, detail: str) -> str:
    return json.dumps({"status": "error", "tool": tool, "detail": detail}, indent=2)


@server.tool()
def session_audit(transcript_path: str = "", project_path: str = "", session_id: str = "") -> str:
    """Check what a Claude Code session SAID it did against what the transcript and folder SHOW.

    Reads the session transcript (.jsonl) and extracts claims like "all tests pass",
    "created `x.py`", "added `foo()`", "pushed", "deployed", "verified". Each claim gets a verdict
    with transcript line numbers as evidence: SUPPORTED, UNSUPPORTED (nothing in the transcript
    backs it), CONTRADICTED (the evidence says otherwise, e.g. the last test run printed failures,
    or the file does not exist), STALE (true once, files were edited afterwards), UNCHECKABLE.
    Pass transcript_path, or session_id (prefix) to find it under ~/.claude/projects, or neither
    for the newest transcript. Pass project_path to also check files and names on disk.
    Deterministic: no model is asked. Read-only.
    """
    try:
        from slopgate.session_audit import audit_session, find_transcript

        t = transcript_path.strip() or find_transcript(session_id.strip())
        if not t or not Path(t).is_file():
            return _err("session_audit", "no transcript found: pass transcript_path (a .jsonl under ~/.claude/projects/<project>/)")
        root = project_path.strip()
        if root and not Path(root).is_dir():
            return _err("session_audit", f"project_path is not a folder: {root}")
        return _ok("session_audit", report=audit_session(t, root or None))
    except Exception as exc:
        return _gate_err("session_audit", exc)


@server.tool()
def code_scan(path: str, max_findings: int = 100) -> str:
    """Find fake, placeholder and stub code in a project folder, with file:line for each.

    Empty or NotImplemented functions, functions that return a fixed literal instead of doing the
    work, swallowed exceptions, tests that assert nothing (they cannot fail), `assert True`, skipped
    tests, dead anchor links with an empty target, empty click handlers, fake setTimeout success, Math.random() shown
    as a metric, filler Latin copy, leftover to-do markers. Python is parsed (exact lines); JS/TS/Vue/Svelte/HTML use
    line patterns. Read-only; skips node_modules, .git, build output and files over 400 KB. Output
    lists what was NOT checked.
    """
    try:
        from slopgate.codescan import scan_code

        path = _local_repo(path.strip()) if path.strip() else ""
        if not path or not Path(path).is_dir():
            return _err("code_scan", f"not a folder: {path or '(empty)'}")
        rep = scan_code(path)
        cap = max(1, min(int(max_findings), 500))
        shown = rep["findings"][:cap]
        rep = {**rep, "findings": shown, "findings_total": len(rep["findings"]), "truncated": len(rep["findings"]) > cap}
        return _ok("code_scan", report=rep)
    except Exception as exc:
        return _gate_err("code_scan", exc)


@server.tool()
def backup_clone(path: str) -> str:
    """STEP 1 of fixing a real project safely: make a backup AND a working clone. Read-only on the original.

    Copies the project (without node_modules, .git, build output) twice into
    <parent>/.slopgate/<name>-<timestamp>/: `backup/` (never edited) and `work/` (the clone). Records a
    sha256 manifest. Make ALL fixes under `work/`; the original is untouched until apply_clone.
    Ask the user before calling this. Refuses drive roots and projects over 20,000 files / 500 MB.
    """
    try:
        from slopgate.workspace import WorkspaceError, backup_clone as _bc

        return _ok("backup_clone", **_bc(path.strip()))
    except WorkspaceError as exc:
        return _err("backup_clone", str(exc))
    except Exception as exc:
        return _gate_err("backup_clone", exc)


@server.tool()
def verify_changes(session_dir: str, test_command: str = "") -> str:
    """STEP 3: prove the clone is better, not just different.

    Compares work/ to backup/: files added/modified/deleted with line counts; code_scan findings
    fixed vs introduced vs remaining (matched by file, rule and source text, not line number); the
    list of changed files that had NO finding before (changes nobody asked for: review them); and, when
    test_command is given (e.g. "python -m pytest -q"), runs it on both backup and clone and compares.
    `gate.pass` is false if the clone introduces error-level findings or fails tests. NOTE: the test
    command is executed on this machine, inside the copies.
    """
    try:
        from slopgate.workspace import WorkspaceError, verify_changes as _vc

        return _ok("verify_changes", report=_vc(session_dir.strip(), test_command))
    except WorkspaceError as exc:
        return _err("verify_changes", str(exc))
    except Exception as exc:
        return _gate_err("verify_changes", exc)


@server.tool()
def apply_clone(session_dir: str, mode: str = "plan", force: bool = False, allow_delete: bool = False, test_command: str = "") -> str:
    """STEP 4: copy verified changes from the clone back to the original, or restore the original.

    mode "plan" (default) shows exactly what would be copied. mode "apply" copies added/modified files
    only after it re-checks: the backup still matches its manifest, the ORIGINAL has not changed since the
    backup, and the verify gate passes (force=true overrides only the gate). Deletions need
    allow_delete=true. mode "restore" puts every backed-up file back and removes files apply added.
    Never run apply without showing the user the plan and getting a yes.
    """
    try:
        from slopgate.workspace import WorkspaceError, apply_clone as _ac

        return _ok("apply_clone", report=_ac(session_dir.strip(), mode, force, allow_delete, test_command))
    except WorkspaceError as exc:
        return _err("apply_clone", str(exc))
    except Exception as exc:
        return _gate_err("apply_clone", exc)


@server.tool()
def gate_flow(url: str, steps_json: str, screenshots_dir: str = "", continue_on_fail: bool = False) -> str:
    """Run a scripted user flow (login, checkout, any path) in a real browser and report PASS/FAIL per step.

    steps_json is a JSON list. Each step: {"do": goto|click|fill|press|select|wait_for|
    expect_text|expect_not_text|expect_url|expect_visible|screenshot, "target": <css or
    playwright selector>, "value": <text/regex/key>, "url": <path for goto>}. Beyond
    pass/fail it catches dead clicks (no navigation, DOM change or request), script
    errors, 5xx responses and alert() used as the feature. Password/card-like fields
    are only filled on dev hosts (localhost, *.test, staging/dev/qa/sandbox/preview
    host labels); put secrets in the environment and use "$ENV:NAME" as the value,
    never in the step list. Use a payment provider's test mode only.
    """
    try:
        steps = json.loads(steps_json)
        if not isinstance(steps, list):
            raise ValueError("steps_json must be a JSON list")
        from slopgate.gate.flows import run_flow

        rep = _gate_thread(run_flow, url.strip(), steps, screenshots_dir or None, 1280, 8000, continue_on_fail)
    except Exception as exc:
        return _gate_err("gate_flow", exc)
    return _ok("gate_flow", report=rep)


@server.tool()
def design_brief(audience: str = "", job: str = "", one_number: str = "", number_source: str = "",
                 demo_path: str = "", real_customer: str = "", tone: str = "") -> str:
    """BEFORE writing any UI: turn real facts into three divergent design directions.

    Requires who it is for, the one job, one measured number with its source,
    and the 3-click demo path. If any is missing the tool returns the exact
    questions to ask the user (do not invent answers). With them it returns 3
    directions (layout archetype x font pair x contrast-checked palette,
    seeded from the facts so projects diverge), a tokens.css to build on, the
    default fingerprints that are rejected, and the rules gate_page will
    enforce. Pick one direction; build only on its tokens.
    """
    try:
        from slopgate.gate.brief import design_brief as _db

        res = _db({"audience": audience, "job": job, "one_number": one_number, "number_source": number_source,
                   "demo_path": demo_path, "real_customer": real_customer, "tone": tone})
    except Exception as exc:
        return _gate_err("design_brief", exc)
    return _ok("design_brief", brief=res)


@server.tool()
def list_rules(source: str = "", category: str = "", html: str = "", k: int = 0) -> str:
    """List the combined rule modules (distilled from open-source rule libraries, each credited with its licence in `sources`).

    Filter by source id (e.g. 'taste-skill') or category (layout/type/color/
    motion/copy/content/a11y/process/stack). Each rule says whether the gate
    can measure it (dom/copy) or it only guides generation (brief).
    Pass the page's html to get only the rules its signals trigger (no form ->
    no form rules, no animation -> no motion rules) plus the token saving.
    Returns at most k rules, errors first (default 40, max 120); `total` says
    how many matched, so narrow with source/category to see the rest.
    """
    try:
        from slopgate.gate.rules import load_all

        rules = load_all()
    except Exception as exc:
        return _gate_err("list_rules", exc)
    if source:
        rules["rules"] = [r for r in rules["rules"] if r["source"] == source]
    if category:
        rules["rules"] = [r for r in rules["rules"] if r["category"] == category]
    if html.strip():
        from slopgate.rules_select import select

        sel = select(html, min(k, 120) if k > 0 else 40, rules["rules"])
        log.info("list_rules selector: %s", json.dumps(sel["stats"]))
        return _ok("list_rules", count=len(sel["rules"]), sources=rules["sources"], rules=sel["rules"],
                   selection={"signals": sel["signals"], "topics_on": sel["topics_on"], **sel["stats"]})
    matched = sorted(rules["rules"], key=lambda x: {"error": 0, "warn": 1}.get(x.get("severity"), 2))
    shown = matched[:min(k, 120) if k > 0 else 40]
    return _ok("list_rules", count=len(shown), total=len(matched), sources=rules["sources"], rules=shown)


@server.resource(
    "slopgate://verdicts",
    description="All SlopGate verdicts produced through this server, newest last, as JSON lines with receipts.",
    mime_type="application/json",
)
def verdicts_resource() -> str:
    """Resource: the full local verdict ledger."""
    return json.dumps(_read_verdicts(), indent=2, default=str)


@server.prompt()
def audit_report_prompt(
    report_text: str,
    repo_url: str,
    commit: str = "HEAD",
) -> str:
    """Template prompt: audit a pasted vulnerability/bug report with SlopGate.

    Fill in the report text, repo URL and pinned commit, then run it — the
    assistant calls audit_report and reports the verdict, the evidence and
    the fix (if the bug reproduced).
    """
    return (
        "Audit this vulnerability/bug report with SlopGate. Use the "
        "audit_report tool with the report text, repo URL and pinned commit "
        "below, then tell me the verdict (CONFIRMED / UNCONFIRMED / "
        "HALLUCINATED / DUPLICATE), the evidence in plain language, and — "
        "if the bug reproduced — the proposed fix. If the tool says the core "
        "is unavailable, say so plainly instead of guessing a verdict.\n\n"
        f"Repo: {repo_url}\n"
        f"Commit: {commit}\n\n"
        "Report:\n"
        f"{report_text}"
    )


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(
        description="SlopGate MCP server (stdio by default; SSE for containers)."
    )
    parser.add_argument(
        "--transport",
        choices=["stdio", "sse", "streamable-http"],
        default="stdio",
        help="stdio for Claude Desktop/Code (default); sse for Docker/Kubernetes.",
    )
    parser.add_argument("--host", default="127.0.0.1", help="SSE/HTTP bind host.")
    parser.add_argument("--port", type=int, default=8001, help="SSE/HTTP port.")
    parser.add_argument(
        "--core-status", action="store_true", help="Print core availability and exit."
    )
    args = parser.parse_args()

    if args.core_status:
        print(json.dumps(CORE_STATUS, indent=2, default=str))
        return
    log.info(
        "SlopGate MCP server starting (transport=%s). core_available=%s slop_available=%s",
        args.transport,
        CORE_STATUS["core_available"],
        CORE_STATUS["slop_available"],
    )
    if not CORE_STATUS["core_available"]:
        log.warning(
            "Core package not fully available yet — audit/verify/reproduce/fix "
            "tools may return core_unavailable. list_verdicts still works."
        )
    if args.transport == "stdio":
        server.run(transport="stdio")
    elif args.transport == "sse":
        # SSE endpoints: GET /sse (event stream), POST /messages/ (client -> server).
        server.run(transport="sse", host=args.host, port=args.port)
    else:
        server.run(transport="streamable-http", host=args.host, port=args.port)


if __name__ == "__main__":
    main()
