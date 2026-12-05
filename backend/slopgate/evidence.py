"""Evidence Agent — deterministic, no LLM.

Fresh code written during the 1-7 Dec 2026 Zyrelyx sprint.

Clones (or reuses a cached local copy of) a repo at a pinned commit and
checks every claim from a report against the real code:

* file existence  — direct path lookup in the checkout
* function / class / symbol existence — Python ``ast`` for .py files,
  regex scan for TypeScript/JavaScript (tree-sitter if installed, else regex)
* commit existence — ``git rev-parse --verify <commit>`` in the checkout

A hallucinated report (fake function name) must die here in under 5 seconds.
No network is used when the repo is a local path; remote URLs are cloned
with ``git clone`` (the only network step, and only for remote repos).
"""
from __future__ import annotations

import ast
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from .models import Claim, ClaimStatus, EvidenceItem, EvidenceReport

# ---------------------------------------------------------------------------
# Repo acquisition (clone once, cache by url+commit)
# ---------------------------------------------------------------------------

_CACHE_ROOT = Path(tempfile.gettempdir()) / "slopgate-repos"
_CACHE: dict[str, Path] = {}

# Files we never search (keeps ripgrep/AST scans fast and honest).
_SKIP_DIRS = {
    ".git", "__pycache__", "node_modules", ".venv", "venv", "dist",
    "build", ".next", "coverage", ".pytest_cache",
}
_SKIP_EXTS = {".min.js", ".map", ".lock"}

_TS_FUNC_RE = re.compile(
    r"(?:export\s+)?(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\("
    r"|(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?"
    r"(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*=>"
    r"|(?:export\s+)?(?:class|interface|enum|type)\s+([A-Za-z_$][\w$]*)"
)
_TS_METHOD_RE = re.compile(
    r"(?:^|\n)\s*(?:public|private|protected|static|async)?\s*"
    r"([A-Za-z_$][\w$]*)\s*\([^)]*\)\s*(?::[^{]+)?\{"
)

# C / C++ function definitions: `type name(args) {` at line start (after
# optional qualifiers). Regex-only, no parser — enough to confirm a symbol
# EXISTS at a pinned commit in a real C repo (e.g. curl); a miss falls back
# to the ripgrep mention scan, so a real function is never killed on a
# regex gap alone (UNKNOWN, not MISSING).
_C_FUNC_RE = re.compile(
    r"^(?:[A-Za-z_][\w\s\*]*?\s+)?([A-Za-z_]\w*)\s*\([^;{}]*\)\s*\{",
    re.MULTILINE,
)


def _cache_key(repo_url: str, commit: str | None) -> str:
    return hashlib.sha256(f"{repo_url}|{commit or ''}".encode()).hexdigest()[:16]


def _is_local_path(repo_url: str) -> Path | None:
    """Return a Path if repo_url is a local directory (plain or file://)."""
    candidate = repo_url
    if candidate.startswith("file://"):
        candidate = candidate[len("file://"):]
    p = Path(candidate).expanduser()
    if p.is_dir() and (p / ".git").exists():
        return p
    if p.is_dir():
        # A plain source tree without .git: usable for file/symbol checks;
        # commit checks run against the enclosing repo (see
        # repo_has_commit) and report UNKNOWN when there is none.
        return p
    return None


def _run(cmd: list[str], cwd: Path | None = None, timeout: int = 60) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd, cwd=str(cwd) if cwd else None, capture_output=True,
        text=True, timeout=timeout,
    )


_KEY_LOCKS: dict[str, threading.Lock] = {}
_KEY_LOCKS_GUARD = threading.Lock()


def _key_lock(key: str) -> threading.Lock:
    with _KEY_LOCKS_GUARD:
        return _KEY_LOCKS.setdefault(key, threading.Lock())


def acquire_repo(repo_url: str, commit: str | None) -> tuple[Path, str | None]:
    """Return (checkout_path, error). Local paths are used in place;
    remote URLs are cloned into a temp cache dir and checked out at commit.
    Results are cached per (url, commit) for the life of the process.
    Concurrent requests for the same (url, commit) share one clone: the
    second waits instead of deleting the first one's half-made checkout."""
    key = _cache_key(repo_url, commit)
    if key in _CACHE and _CACHE[key].exists():
        return _CACHE[key], None

    local = _is_local_path(repo_url)
    if local is not None:
        _CACHE[key] = local
        return local, None

    with _key_lock(key):
        if key in _CACHE and _CACHE[key].exists():
            return _CACHE[key], None
        dest, error = _fetch_remote(repo_url, commit)
        if error is None:
            _CACHE[key] = dest
        return dest, error


def _clone_config(public: bool | None = None) -> list[str]:
    """`git -c ...` hardening for `git clone` of a submitted URL.

    guard.check_repo_url resolves the host once; git resolves it again, and git follows HTTP
    redirects by default, so a public repo URL could bounce the clone to an internal address.
    Public mode therefore allows https only and never follows a redirect. The file protocol is
    always off: local checkouts never reach git clone (acquire_repo uses them in place)."""
    from .config import public_mode
    cfg = {"protocol.file.allow": "never", "protocol.ext.allow": "never"}
    if public_mode() if public is None else public:
        cfg.update({"http.followRedirects": "false", "protocol.allow": "never",
                    "protocol.https.allow": "always"})
    return [a for k, v in cfg.items() for a in ("-c", f"{k}={v}")]


def _fetch_remote(repo_url: str, commit: str | None) -> tuple[Path, str | None]:
    key = _cache_key(repo_url, commit)
    _CACHE_ROOT.mkdir(parents=True, exist_ok=True)
    dest = _CACHE_ROOT / key
    if dest.exists():
        shutil.rmtree(dest)
    if shutil.which("git") is None:
        # Serverless hosts (e.g. a Vercel Function) ship no git binary.
        return dest, _download_github_tarball(repo_url, commit, dest)
    try:
        proc = _run(["git", *_clone_config(), "clone", "--quiet", "--", repo_url, str(dest)], timeout=120)
    except (subprocess.SubprocessError, OSError) as exc:
        return dest, f"git clone failed: {exc}"
    if proc.returncode != 0 or not (dest / ".git").exists():
        return dest, f"git clone failed: {proc.stderr.strip()[:300]}"
    if commit:
        try:
            proc = _run(["git", "checkout", "--quiet", commit], cwd=dest, timeout=60)
        except (subprocess.SubprocessError, OSError) as exc:
            return dest, f"git checkout {commit} failed: {exc}"
        if proc.returncode != 0 and repo_has_commit(dest, commit) is not False:
            # The commit exists but could not be checked out: checking HEAD
            # instead would be silently wrong. (A commit that does not exist
            # at all is not an error: the commit claim is then MISSING.)
            return dest, f"git checkout {commit} failed: {proc.stderr.strip()[:300]}"
    return dest, None


# Snapshot checkouts have no .git: path -> (commit, exists on GitHub).
_SNAPSHOT_COMMITS: dict[str, tuple[str, bool]] = {}
_GITHUB_REPO = re.compile(r"^https://github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?/?$")
_TARBALL_MAX_BYTES = 200_000_000


def _download_github_tarball(repo_url: str, commit: str | None,
                             dest: Path) -> str | None:
    """Fetch a GitHub repo snapshot (at commit, else default branch) without
    git. Returns an error string, or None on success. The snapshot has no
    .git, so commit checks report UNKNOWN rather than pass."""
    import tarfile

    import httpx

    m = _GITHUB_REPO.match(repo_url)
    if not m:
        return "git is not installed on this host and only github.com repos can be fetched without it"
    base = f"https://codeload.github.com/{m.group(1)}/{m.group(2)}/tar.gz/"
    archive = dest.with_suffix(".tgz")
    try:
        with httpx.Client(timeout=120, follow_redirects=True) as client:
            resp = client.send(client.build_request("GET", base + (commit or "HEAD")), stream=True)
            if resp.status_code == 404 and commit:
                # The cited commit does not exist: check the default branch
                # so file/symbol claims still get checked, and record the
                # commit as missing for repo_has_commit.
                resp.close()
                resp = client.send(client.build_request("GET", base + "HEAD"), stream=True)
                _SNAPSHOT_COMMITS[str(dest)] = (commit, False)
            elif commit:
                _SNAPSHOT_COMMITS[str(dest)] = (commit, True)
            try:
                if resp.status_code == 404:
                    return f"github has no repo {m.group(1)}/{m.group(2)}"
                resp.raise_for_status()
                size = 0
                with archive.open("wb") as fh:
                    for chunk in resp.iter_bytes():
                        size += len(chunk)
                        if size > _TARBALL_MAX_BYTES:
                            return f"repo snapshot larger than {_TARBALL_MAX_BYTES} bytes"
                        fh.write(chunk)
            finally:
                resp.close()
        with tarfile.open(archive) as tar:
            tar.extractall(dest.parent / (dest.name + ".x"), filter="data")
        top = next((dest.parent / (dest.name + ".x")).iterdir())
        top.rename(dest)
        return None
    except (httpx.HTTPError, tarfile.TarError, OSError, StopIteration) as exc:
        return f"github snapshot download failed: {type(exc).__name__}: {exc}"[:300]
    finally:
        archive.unlink(missing_ok=True)
        shutil.rmtree(dest.parent / (dest.name + ".x"), ignore_errors=True)


_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_HISTORY_FILE = Path(__file__).resolve().parents[1] / "data" / "repo_commits.txt"


def _shipped_history_has(checkout: Path, commit: str) -> bool | None:
    """No git on this host (e.g. a Vercel Function). Trees inside this
    project (the seeded demo repos) are checked against the commit list
    shipped with the deploy (``git rev-list HEAD > backend/data/repo_commits.txt``).
    Found -> True. Not found -> None (unknown, the list may predate the
    commit), never False: absence from a snapshot is not proof."""
    try:
        checkout.resolve().relative_to(_PROJECT_ROOT)
    except ValueError:
        return None
    sha = commit.strip().lower()
    if len(sha) < 7 or not re.fullmatch(r"[0-9a-f]+", sha) or not _HISTORY_FILE.is_file():
        return None
    return True if any(line.startswith(sha) for line in _HISTORY_FILE.read_text().split()) else None


def repo_has_commit(checkout: Path, commit: str) -> bool | None:
    """True/False if the checkout is a git repo; None if it is not a git
    repo (and is not inside one either).

    ``git -C`` walks up from ``checkout``, so a plain source tree that
    lives inside a larger repo (e.g. the seeded demo repos, which are
    plain directories tracked in this repo, not standalone repos) is
    checked against the enclosing repo. That is the honest behaviour
    for such trees: the pinned commit is a commit of the enclosing
    repo, and the file/symbol checks run against the tree itself
    (``acquire_repo`` uses local paths in place and never checks a
    commit out). Return codes: 0 = commit exists, 1 = revision
    unknown, 128 = not a git repository at all.
    """
    snap = _SNAPSHOT_COMMITS.get(str(checkout))
    if snap is not None and snap[0] == commit:
        return snap[1]
    if shutil.which("git") is None:
        return _shipped_history_has(checkout, commit)
    proc = _run(["git", "-C", str(checkout), "rev-parse", "--verify",
                 "--quiet", f"{commit}^{{commit}}"], timeout=30)
    if proc.returncode == 0:
        return True
    if proc.returncode == 128:
        return None
    return False


# ---------------------------------------------------------------------------
# Symbol indexing
# ---------------------------------------------------------------------------

def _iter_source_files(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIRS)
        for name in sorted(filenames):
            p = Path(dirpath) / name
            if p.suffix in {".py", ".ts", ".tsx", ".js", ".jsx", ".mts", ".cts",
                            ".c", ".h", ".cpp", ".cc", ".hpp"}:
                yield p


def _python_symbols(path: Path) -> dict[str, int]:
    """name -> first definition line, for functions/classes/assignments."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8", errors="ignore"))
    except (SyntaxError, ValueError, OSError):
        return {}
    out: dict[str, int] = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            out.setdefault(node.name, node.lineno)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    out.setdefault(target.id, node.lineno)
    return out


def _ts_symbols(path: Path) -> dict[str, int]:
    """Regex-based symbol scan for TS/JS (tree-sitter fallback if installed)."""
    try:
        from tree_sitter import Language, Parser  # type: ignore
        import tree_sitter_typescript as tst  # type: ignore
        found = _ts_symbols_treesitter(path, Parser, Language, tst)
        if found is not None:
            return found
    except Exception:
        pass  # tree-sitter is an optional accelerator; the regex scan below is the supported path
    text = path.read_text(encoding="utf-8", errors="ignore")
    out: dict[str, int] = {}
    for m in _TS_FUNC_RE.finditer(text):
        name = next((g for g in m.groups() if g), None)
        if name:
            out.setdefault(name, text.count("\n", 0, m.start()) + 1)
    for m in _TS_METHOD_RE.finditer(text):
        name = m.group(1)
        if name and name not in {"if", "for", "while", "switch", "catch", "return"}:
            out.setdefault(name, text.count("\n", 0, m.start()) + 1)
    return out


def _ts_symbols_treesitter(path, Parser, Language, tst) -> dict[str, int] | None:
    try:
        lang = Language(tst.language_typescript())
        parser = Parser(lang)
        tree = parser.parse(path.read_bytes())
    except Exception:
        return None  # caller falls back to the regex scan
    out: dict[str, int] = {}

    def visit(node):
        if node.type in ("function_declaration", "class_declaration",
                         "interface_declaration", "enum_declaration",
                         "lexical_declaration", "variable_declarator"):
            for child in node.children:
                if child.type in ("identifier", "type_identifier"):  # class/interface names are type_identifier
                    out.setdefault(child.text.decode(), node.start_point[0] + 1)
        for child in node.children:
            visit(child)

    visit(tree.root_node)
    return out


def _c_symbols(path: Path) -> dict[str, int]:
    """Regex-based symbol scan for C/C++ source and headers."""
    text = path.read_text(encoding="utf-8", errors="ignore")
    out: dict[str, int] = {}
    for m in _C_FUNC_RE.finditer(text):
        name = m.group(1)
        if name in {"if", "for", "while", "switch", "return", "sizeof"}:
            continue
        out.setdefault(name, text.count("\n", 0, m.start()) + 1)
    return out


def build_symbol_locations(root: Path) -> dict[str, list[tuple[Path, int]]]:
    """symbol name -> EVERY definition site [(file, line), ...], in walk
    order. The parser's repo-aware pass needs all sites: a name defined
    in two files is ambiguous and must never become a claim (it degrades
    to UNCONFIRMED, never a guess at one file)."""
    locations: dict[str, list[tuple[Path, int]]] = {}
    for path in _iter_source_files(root):
        if path.suffix == ".py":
            syms = _python_symbols(path)
        elif path.suffix in {".c", ".h", ".cpp", ".cc", ".hpp"}:
            syms = _c_symbols(path)
        else:
            syms = _ts_symbols(path)
        for name, line in syms.items():
            locations.setdefault(name, []).append((path, line))
    return locations


def build_symbol_index(root: Path) -> dict[str, tuple[Path, int]]:
    """symbol name -> (file, line) for the whole checkout (first
    definition wins, as before)."""
    return {name: sites[0]
            for name, sites in build_symbol_locations(root).items()}


def list_repo_files(root: Path) -> list[str]:
    """Every file in the checkout as a repo-relative POSIX path, in
    sorted order. Used by the parser's repo-aware pass to resolve bare
    path mentions (``py_buggy/calc.py``) against the real tree. Skips
    the same junk dirs as the symbol scan, plus hidden dirs."""
    out: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames
                             if d not in _SKIP_DIRS and not d.startswith("."))
        for name in sorted(filenames):
            if name.startswith("."):
                continue
            p = Path(dirpath) / name
            if any(str(p).endswith(ext) for ext in _SKIP_EXTS):
                continue
            out.append(str(p.relative_to(root).as_posix()))
    return out


def _same_tail_file(root: Path, cited: str) -> str | None:
    """A repo file whose path ends with the cited path's file name (shortest tail first), else None.

    Reports often cite `src/pkg/mod.py` where the pinned commit has `pkg/mod.py`. That is a path mismatch,
    not an invented file, so it must not be a kill."""
    parts = [p for p in cited.replace("\\", "/").split("/") if p and p != "."]
    if not parts:
        return None
    skip = {".git", "node_modules"}
    best = None
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in skip]
        if parts[-1] in filenames:
            rel = (Path(dirpath) / parts[-1]).relative_to(root).as_posix()
            if best is None or len(rel) < len(best):
                best = rel
    return best


def _stays_inside(root: Path, cited: str) -> bool:
    """False for a cited path that is absolute, has a drive/UNC prefix, a '..' segment, a NUL,
    or resolves (symlinks included) outside the checkout."""
    norm = cited.replace("\\", "/")
    if (not norm or "\0" in norm or norm.startswith("/") or re.match(r"^[A-Za-z]:", norm)
            or ".." in norm.split("/")):
        return False
    try:
        return (root / norm).resolve().is_relative_to(root.resolve())
    except (OSError, ValueError):
        return False


def _rg_search(root: Path, pattern: str) -> list[tuple[Path, int]]:
    """ripgrep literal search; falls back to a pure-Python scan."""
    if shutil.which("rg"):
        proc = _run(
            # --null ends the path with NUL: a ':' split breaks on Windows drive letters (C:\...)
            ["rg", "--no-heading", "--line-number", "--fixed-strings", "--null",
             "--glob", "!node_modules", "--glob", "!.git", "--", pattern, str(root)],
            timeout=30,
        )
        hits: list[tuple[Path, int]] = []
        for line in proc.stdout.splitlines():
            path, _, rest = line.partition("\0")
            try:
                hits.append((Path(path), int(rest.split(":", 1)[0])))
            except ValueError:
                continue
        return hits
    hits = []
    for path in _iter_source_files(root):
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for i, ln in enumerate(text.splitlines(), 1):
            if pattern in ln:
                hits.append((path, i))
    return hits


# ---------------------------------------------------------------------------
# Evidence Agent
# ---------------------------------------------------------------------------

class EvidenceAgent:
    """Deterministic checker. No LLM, no network for local repos."""

    def __init__(self, cache_root: Path | None = None):
        if cache_root is not None:
            global _CACHE_ROOT
            _CACHE_ROOT = cache_root

    def check(self, repo_url: str, commit: str | None,
              claims: list[Claim]) -> EvidenceReport:
        started = time.monotonic()
        report = EvidenceReport(repo_url=repo_url, commit=commit)
        checkout, error = acquire_repo(repo_url, commit)
        if error:
            report.error = error
            report.elapsed_seconds = time.monotonic() - started
            return report
        if not checkout.exists():
            report.error = f"repo not available: {repo_url}"
            report.elapsed_seconds = time.monotonic() - started
            return report

        # Commit existence (only meaningful for git checkouts).
        if commit:
            exists = repo_has_commit(checkout, commit)
            report.commit_exists = exists
            report.items.append(EvidenceItem(
                claim_kind="commit", claim_value=commit,
                status=(ClaimStatus.EXISTS if exists else
                        ClaimStatus.MISSING if exists is False else
                        ClaimStatus.UNKNOWN),
                detail=("commit found in repo" if exists else
                        "commit not found in repo" if exists is False else
                        "not a git checkout; commit cannot be verified"),
            ))

        # Build the symbol index lazily — only if a function/symbol claim exists.
        need_index = any(c.kind in ("function", "symbol") for c in claims)
        index: dict[str, tuple[Path, int]] = {}
        if need_index:
            index = build_symbol_index(checkout)

        for claim in claims:
            if claim.kind == "commit":
                continue  # already handled above
            report.items.append(self._check_one(checkout, index, claim))

        report.elapsed_seconds = time.monotonic() - started
        return report

    def _check_one(self, checkout: Path, index: dict, claim: Claim) -> EvidenceItem:
        if claim.kind == "file":
            if not _stays_inside(checkout, claim.value):
                # The public reports endpoint would otherwise say whether any server file exists.
                return EvidenceItem("file", claim.value, ClaimStatus.UNKNOWN,
                                    "path outside the repo is not checked", claim.value)
            target = checkout / claim.value
            if target.is_file():
                return EvidenceItem("file", claim.value, ClaimStatus.EXISTS,
                                    "file exists in checkout", claim.value)
            # Maybe the path was given without a leading dir, or a basename.
            hits = _rg_search(checkout, claim.value) if "/" not in claim.value else []
            if hits:
                return EvidenceItem("file", claim.value, ClaimStatus.EXISTS,
                                    f"path fragment found in {hits[0][0].relative_to(checkout).as_posix()}",
                                    claim.value, hits[0][1])
            near = _same_tail_file(checkout, claim.value)
            if near and "/" not in claim.value:
                return EvidenceItem("file", claim.value, ClaimStatus.EXISTS,
                                    f"file name found at {near}", claim.value)
            if near:
                return EvidenceItem("file", claim.value, ClaimStatus.UNKNOWN,
                                    f"cited path not found, but {near} has the same file name "
                                    "(layout or version differs): not treated as invented", claim.value)
            return EvidenceItem("file", claim.value, ClaimStatus.MISSING,
                                "file not found in checkout", claim.value)

        if claim.kind in ("function", "symbol"):
            hit = index.get(claim.value)
            if hit:
                path, line = hit
                return EvidenceItem(claim.kind, claim.value, ClaimStatus.EXISTS,
                                    f"defined in {path.relative_to(checkout).as_posix()}",
                                    str(path.relative_to(checkout).as_posix()), line)
            # Fallback: literal mention anywhere (a call site, not a definition).
            hits = _rg_search(checkout, claim.value)
            if hits:
                path, line = hits[0]
                return EvidenceItem(claim.kind, claim.value, ClaimStatus.UNKNOWN,
                                    f"mentioned but not defined (first hit {path.relative_to(checkout).as_posix()}:{line})",
                                    str(path.relative_to(checkout).as_posix()), line)
            return EvidenceItem(claim.kind, claim.value, ClaimStatus.MISSING,
                                "no definition or mention found in repo")

        if claim.kind == "version":
            hits = _rg_search(checkout, claim.value)
            if hits:
                path, line = hits[0]
                return EvidenceItem("version", claim.value, ClaimStatus.EXISTS,
                                    f"version string found in {path.relative_to(checkout).as_posix()}",
                                    str(path.relative_to(checkout).as_posix()), line)
            return EvidenceItem("version", claim.value, ClaimStatus.MISSING,
                                "version string not found in repo")

        return EvidenceItem(claim.kind, claim.value, ClaimStatus.UNKNOWN,
                            "unsupported claim kind")
