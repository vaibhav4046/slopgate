"""SlopGate core data model.

Fresh code written during the 1-7 Dec 2026 Zyrelyx sprint.
Dataclasses shared by every agent and by the FastAPI broker.
"""
from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum


class VerdictLabel(str, Enum):
    CONFIRMED = "CONFIRMED"
    UNCONFIRMED = "UNCONFIRMED"
    HALLUCINATED = "HALLUCINATED"
    DUPLICATE = "DUPLICATE"


class ClaimStatus(str, Enum):
    EXISTS = "EXISTS"
    MISSING = "MISSING"
    UNKNOWN = "UNKNOWN"


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id() -> str:
    return uuid.uuid4().hex[:12]


@dataclass
class Claim:
    """One checkable assertion extracted from a report."""

    kind: str  # "file" | "function" | "commit" | "version" | "symbol"
    value: str
    path: str | None = None  # file the claim is about, if any
    status: ClaimStatus = ClaimStatus.UNKNOWN
    detail: str = ""
    line: int | None = None


@dataclass
class EvidenceItem:
    claim_kind: str
    claim_value: str
    status: ClaimStatus
    detail: str = ""
    path: str | None = None
    line: int | None = None

    def to_dict(self) -> dict:
        return {
            "claim_kind": self.claim_kind,
            "claim_value": self.claim_value,
            "status": self.status.value,
            "detail": self.detail,
            "path": self.path,
            "line": self.line,
        }


@dataclass
class EvidenceReport:
    repo_url: str
    commit: str | None
    commit_exists: bool | None = None  # None = not checked / no commit given
    items: list[EvidenceItem] = field(default_factory=list)
    elapsed_seconds: float = 0.0
    error: str | None = None

    @property
    def missing(self) -> list[EvidenceItem]:
        return [i for i in self.items if i.status == ClaimStatus.MISSING]

    @property
    def existing(self) -> list[EvidenceItem]:
        return [i for i in self.items if i.status == ClaimStatus.EXISTS]

    def to_dict(self) -> dict:
        return {
            "repo_url": self.repo_url,
            "commit": self.commit,
            "commit_exists": self.commit_exists,
            "elapsed_seconds": round(self.elapsed_seconds, 3),
            "error": self.error,
            "items": [i.to_dict() for i in self.items],
            "missing_count": len(self.missing),
            "existing_count": len(self.existing),
        }


@dataclass
class ParsedReport:
    title: str = ""
    files: list[str] = field(default_factory=list)
    # Asserted function names (see parser._extract_functions): these and
    # only these become kill-signal claims via claims().
    functions: list[str] = field(default_factory=list)
    # Bare `name(` mentions in the prose: recorded for transparency, never
    # turned into claims — a mention is not an assertion of existence.
    mentioned_functions: list[str] = field(default_factory=list)
    # Names the repo-aware parser pass found in a claim-shaped position
    # (e.g. "the helper function") but that resolve to MORE THAN ONE
    # definition in the repo. Recorded for transparency only — never
    # turned into claims, so an ambiguous report degrades to
    # UNCONFIRMED instead of guessing one file (see parser.py).
    ambiguous_symbols: list[str] = field(default_factory=list)
    symbols: list[str] = field(default_factory=list)
    commit: str | None = None
    version: str | None = None
    # Exception type the report claims (e.g. "ZeroDivisionError"), from
    # the prose only. Used by the reproducer as a secondary causal link:
    # a crash of exactly this type counts only when the PoC also invokes
    # the cited code (see reproducer._causal_link).
    claimed_exception: str | None = None
    severity: str | None = None
    steps: list[str] = field(default_factory=list)
    poc_code: str | None = None
    poc_language: str | None = None
    raw_text: str = ""

    def claims(self) -> list[Claim]:
        out: list[Claim] = []
        for f in self.files:
            out.append(Claim(kind="file", value=f, path=f))
        for fn in self.functions:
            out.append(Claim(kind="function", value=fn))
        for s in self.symbols:
            out.append(Claim(kind="symbol", value=s))
        if self.commit:
            out.append(Claim(kind="commit", value=self.commit))
        if self.version:
            out.append(Claim(kind="version", value=self.version))
        return out


@dataclass
class ReproducerResult:
    ran: bool = False
    reproduced: bool = False
    crash: bool = False
    exit_code: int | None = None
    stdout: str = ""
    stderr: str = ""
    timed_out: bool = False
    language: str | None = None
    error: str | None = None
    elapsed_seconds: float = 0.0
    # Causal link (judge C1, 2 Dec 2026): True when the crash is linked
    # to the cited code — a traceback frame names the cited file/function,
    # or the claimed exception type matches and the PoC invokes the cited
    # code. False when the PoC crashed somewhere else (its own typo, a
    # read before the cited code ran). None when no link was checked
    # (no crash, or the report cites no file/function to link against —
    # the old any-crash rule applies then).
    causal_link: bool | None = None
    # Why a crash did NOT count as a reproduction, e.g. "PoC crashed
    # before reaching the reported code". Empty when reproduced.
    crash_reason: str = ""
    # Exact sandbox mechanism used: "bwrap" (bubblewrap user+net namespace,
    # read-only root, only the temp dir writable) or "subprocess" (fallback:
    # plain subprocess, timeout + stripped env only — weaker, see README).
    sandbox: str = "subprocess"
    containment: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "ran": self.ran,
            "reproduced": self.reproduced,
            "crash": self.crash,
            "exit_code": self.exit_code,
            "stdout": self.stdout[:4000],
            "stderr": self.stderr[:4000],
            "timed_out": self.timed_out,
            "language": self.language,
            "error": self.error,
            "elapsed_seconds": round(self.elapsed_seconds, 3),
            "sandbox": self.sandbox,
            "containment": self.containment,
            "causal_link": self.causal_link,
            "crash_reason": self.crash_reason,
        }


@dataclass
class DuplicateMatch:
    report_id: str
    title: str
    similarity: float
    verdict: str | None = None
    # The proof-of-concept code is identical to a confirmed report's: the
    # same proof is the same bug however the prose is worded.
    same_poc: bool = False
    # True when the matched original is a seeded adversarial fixture
    # (broker-startup pre-seed), not a real earlier submission. Shown
    # in the verdict so a maintainer — and a judge — can tell a
    # "matches a seeded demo report" from a "matches a real earlier
    # report" (judge C11).
    seeded: bool = False

    def to_dict(self) -> dict:
        return {
            "report_id": self.report_id,
            "title": self.title,
            "similarity": round(self.similarity, 4),
            "verdict": self.verdict,
            "seeded": self.seeded,
        }


@dataclass
class FixResult:
    attempted: bool = False
    patch: str | None = None
    patch_applied: bool = False
    regression_test: str | None = None
    regression_test_path: str | None = None
    tests_passed: bool | None = None
    test_output: str = ""
    note: str = ""

    def to_dict(self) -> dict:
        return {
            "attempted": self.attempted,
            "patch": self.patch,
            "patch_applied": self.patch_applied,
            "regression_test": self.regression_test,
            "regression_test_path": self.regression_test_path,
            "tests_passed": self.tests_passed,
            "test_output": self.test_output[:4000],
            "note": self.note,
        }


@dataclass
class Receipt:
    report_id: str
    report_hash: str
    repo_url: str
    commit: str | None
    verdict: str
    evidence_hash: str
    prev_receipt_hash: str
    receipt_hash: str
    signature_hex: str
    public_key_hex: str
    created_at: str = field(default_factory=utcnow_iso)

    def to_dict(self) -> dict:
        return {
            "report_id": self.report_id,
            "report_hash": self.report_hash,
            "repo_url": self.repo_url,
            "commit": self.commit,
            "verdict": self.verdict,
            "evidence_hash": self.evidence_hash,
            "prev_receipt_hash": self.prev_receipt_hash,
            "receipt_hash": self.receipt_hash,
            "signature_hex": self.signature_hex,
            "public_key_hex": self.public_key_hex,
            "created_at": self.created_at,
        }

    def canonical(self) -> str:
        """Canonical string that was signed (everything except the signature)."""
        parts = [
            self.report_id,
            self.report_hash,
            self.repo_url,
            self.commit or "",
            self.verdict,
            self.evidence_hash,
            self.prev_receipt_hash,
            self.created_at,
        ]
        return "|".join(parts)


@dataclass
class Verdict:
    id: str
    title: str
    label: VerdictLabel
    confidence: float
    confidence_breakdown: dict
    report_text: str
    repo_url: str
    commit: str | None
    # Severity as extracted by the parser ("critical" | "high" | "medium"
    # | "low" | "info" | None). Carried so the dashboard can show it
    # without re-parsing; the frontend normalises it to a display label.
    severity: str | None = None
    evidence: EvidenceReport | None = None
    reproducer: ReproducerResult | None = None
    duplicates: list[DuplicateMatch] = field(default_factory=list)
    fix: FixResult | None = None
    receipt: Receipt | None = None
    created_at: str = field(default_factory=utcnow_iso)
    elapsed_seconds: float = 0.0

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "verdict": self.label.value,
            "confidence": round(self.confidence, 4),
            "confidence_breakdown": self.confidence_breakdown,
            "report_text": self.report_text,
            "repo_url": self.repo_url,
            "commit": self.commit,
            "severity": self.severity,
            "created_at": self.created_at,
            "elapsed_seconds": round(self.elapsed_seconds, 3),
            "evidence": self.evidence.to_dict() if self.evidence else None,
            "reproducer": self.reproducer.to_dict() if self.reproducer else None,
            "duplicates": [d.to_dict() for d in self.duplicates],
            "fix": self.fix.to_dict() if self.fix else None,
            "receipt": self.receipt.to_dict() if self.receipt else None,
        }

    @staticmethod
    def content_hash(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()
