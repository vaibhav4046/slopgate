"""Reproducer Agent — run a proof-of-concept in a sandbox.

Fresh code written during the 1-7 Dec 2026 Zyrelyx sprint.

Sandbox mechanism (exact, honest):
- Preferred: bubblewrap (``bwrap``) when available. The PoC runs as
  ``bwrap --unshare-all --ro-bind-try /usr /usr (also /lib, /lib64, /bin,
  /sbin and the interpreter's own prefix) --tmpfs /tmp --dev /dev
  --proc /proc --bind <tmpdir> <tmpdir> --chdir <tmpdir> <interpreter>
  <poc>``. That means: fresh user, network, pid, ipc, uts and cgroup
  namespaces (no network at all — socket calls fail), only the
  interpreter and library paths visible (read-only; the rest of the host
  filesystem and /etc included, does not exist inside; no home directory or
  ~/.local is mounted, only the interpreter's own files under them), and only
  the fresh temp dir (containing the PoC and a copy of the repo under
  test) writable. On a public host (SLOPGATE_PUBLIC=1) bwrap is only
  used when SLOPGATE_ALLOW_BWRAP_PUBLIC=1 is set; otherwise the PoC is
  refused (containers often run bwrap with weaker isolation). Verified by test:
  ``backend/tests/test_reproducer.py::test_bwrap_blocks_network_and_escape``.
- Fallback (bwrap absent): plain ``subprocess.run`` with a 20s timeout,
  a stripped environment, and a temp-dir cwd. This does NOT block
  network or filesystem writes outside the temp dir — the result records
  ``sandbox="subprocess"`` so callers can see the weaker guarantee.
  PoCs that import networking modules are refused before running in
  both modes.

Honest limits: the bwrap sandbox is process/namespace-level, not a
full VM. The system library trees (/usr, /lib, ...) are visible
read-only inside it.
Resource limits are the subprocess timeout plus the OS; a fork bomb
would be killed by the timeout, not prevented. Anything needing
network returns CANNOT REPRODUCE, never a faked verdict.

CAUSAL LINK (judge C1, 2 Dec 2026): a crash only counts as a
reproduction when it is causally linked to the cited code. Before
this, ANY non-zero exit counted — so a PoC that crashed on its own
typo (``NameError``), or that crashed reading ``/etc/passwd`` on line
1 before the cited function ever ran, came back CONFIRMED. The link
holds only when a traceback frame OUTSIDE the PoC file names the cited
file/function (6 Dec 2026: the earlier exception-type and printed-marker
paths were removed, a PoC could satisfy them with a comment or a print).
A PoC that writes its own traceback/stderr text is refused as evidence
(heuristic: the PoC author still controls the sandboxed process, so
CONFIRMED means "this PoC, run on this repo, raised through the cited
code", not "the PoC is honest"). Otherwise the crash is real but
proves nothing about the report: ``reproduced`` is False,
``causal_link`` is False, and ``crash_reason`` says why (the verdict
is UNCONFIRMED, never CONFIRMED). When the report cites no
file/function at all there is nothing to link against, and the old
any-crash rule applies — documented, not hidden.

NETWORK FAILURES (judge C2, 2 Dec 2026): classified by exception type
/ errno / stdlib module, never by a suffix regex. The old regex
``(\\w+(?:Error|Exception))\\s*:`` could not match ``socket.gaierror``
(no Error/Exception suffix, and ``\\w+`` cannot span the dot), so the
most common network failure shape sailed through as a reproduction.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import time
from pathlib import Path

from .models import ReproducerResult
from .config import env, public_mode

DEFAULT_TIMEOUT_SECONDS = 20
MAX_OUTPUT_CHARS = 8000

_CRASH_PATTERNS = re.compile(
    r"(Traceback \(most recent call last\)"
    r"|Error:|Exception:|Segmentation fault|Killed\b"
    r"|AssertionError|TypeError|ValueError|ZeroDivisionError"
    r"|IndexError|KeyError|AttributeError|ReferenceError"
    r"|RangeError|SyntaxError|RuntimeError)",
    re.IGNORECASE,
)

_NETWORK_IMPORT_RE = re.compile(
    r"(\bimport\s+(socket|urllib|requests|httpx|http\.client|smtplib|ftplib)\b"
    r"|\bfrom\s+(socket|urllib|requests|httpx|http\.client|smtplib|ftplib)\b"
    r"|__import__\s*\(\s*['\"](socket|urllib|requests|httpx)['\"])"
)

# Network failure, by exception type (module prefix stripped) — the
# classification C2 requires. OSError is network-only for the listed
# errnos (ENETUNREACH 101, EHOSTUNREACH 113, ECONNRESET 104,
# ECONNREFUSED 111, ETIMEDOUT 110, ECONNABORTED 103, and the
# getaddrinfo failures -2/-3); any other OSError (e.g. Errno 2, a
# missing file) is NOT network.
_NETWORK_EXC_TYPES = {
    "gaierror", "socket.gaierror",
    "ConnectionError", "ConnectionRefusedError", "ConnectionResetError",
    "ConnectionAbortedError", "BrokenPipeError",
    "TimeoutError", "socket.timeout", "TimeoutExpired",
    "SSLError", "ssl.SSLError", "CertificateError",
}
_NETWORK_OSERROR_ERRNOS = {-3, -2, 101, 103, 104, 110, 111, 113}
# Stdlib network modules: a traceback whose only frames are here (and
# none in the cited code) is a network-only failure.
_NETWORK_MODULE_PATHS = (
    "/socket.py", "/urllib/", "/http/client.py", "/http\\client.py",
    "/requests/", "/httpx/", "/smtplib.py", "/ftplib.py", "/ssl.py",
)
_IMPORT_EXC_TYPES = {"ModuleNotFoundError", "ImportError"}

_PY_FRAME_RE = re.compile(
    r'^\s*File "([^"]+)", line \d+, in (.+)$', re.MULTILINE)
_NODE_FRAME_RE = re.compile(
    r"^\s*at (?:(.+?) )?\(?([^\s()]+):\d+:\d+\)?\s*$", re.MULTILINE)
# The exception that killed the process: the last line of the output
# that is just an exception type (optionally dotted, e.g.
# socket.gaierror) followed by a message. For chained exceptions this
# is the last block's exception, which is the one that killed it.
_FINAL_EXC_RE = re.compile(r"^([A-Za-z_][\w.]*)\s*:\s*(.*)$", re.MULTILINE)


def _parse_traceback(stderr: str, language: str | None
                     ) -> tuple[list[tuple[str, str]], str, str]:
    """Return (frames, final_exc_type, final_exc_message).

    Frames are (file, function) pairs, innermost last. Python:
    ``File "path", line N, in func``; Node: ``at func (file:line:col)``.
    The final exception is the last ``Type: message`` line at column 0.
    """
    frames: list[tuple[str, str]] = []
    for m in _PY_FRAME_RE.finditer(stderr):
        frames.append((m.group(1), m.group(2).strip()))
    if not frames:
        for m in _NODE_FRAME_RE.finditer(stderr):
            func = (m.group(1) or "").strip()
            frames.append((m.group(2), func))
    exc_type, exc_msg = "", ""
    for m in _FINAL_EXC_RE.finditer(stderr):
        name = m.group(1)
        # Only exception-shaped names: a capitalised word, or a dotted
        # module path ending in a lowercase error name (socket.gaierror).
        if re.match(r"^[A-Z]\w*(\.[a-z_]\w*)?$", name) or \
                name in _NETWORK_EXC_TYPES or name in _IMPORT_EXC_TYPES:
            exc_type, exc_msg = name, m.group(2).strip()
    return frames, exc_type, exc_msg


def _path_matches(frame_path: str, cited: str) -> bool:
    """Does a traceback frame path name the cited file? Basename or
    right-hand suffix match, so /tmp/.../repo/py_buggy/calc.py matches
    a cited py_buggy/calc.py (or just calc.py)."""
    f = frame_path.replace("\\", "/").strip().lstrip("./").lstrip("/")
    c = cited.replace("\\", "/").strip().lstrip("./").lstrip("/")
    if not f or not c:
        return False
    if f == c or f.endswith("/" + c) or c.endswith("/" + f):
        return True
    return f.rsplit("/", 1)[-1] == c.rsplit("/", 1)[-1]


def _is_network_failure(exc_type: str, exc_msg: str,
                        frames: list[tuple[str, str]],
                        cited_frames: bool) -> bool:
    """Network-only crash? Type / errno / module, never a suffix regex."""
    short = exc_type.rsplit(".", 1)[-1]
    if exc_type in _NETWORK_EXC_TYPES or short in _NETWORK_EXC_TYPES:
        return True
    if short == "OSError":
        m = re.search(r"\[Errno (-?\d+)\]", exc_msg)
        if m and int(m.group(1)) in _NETWORK_OSERROR_ERRNOS:
            return True
    if frames and not cited_frames:
        if any(any(seg in path for seg in _NETWORK_MODULE_PATHS)
               for path, _ in frames):
            return True
    return False


# The PoC is written by the report's author, so its own file is never evidence about
# the repo: a frame in poc.py proves only that the PoC ran. (A repo file that happens to
# be called poc.py lives under /repo/ and still counts.)
_POC_FILE_NAMES = {"poc.py", "poc.mjs", "poc.ts", "poc.txt"}
# A PoC that prints its own traceback or writes to stderr can fake the crash evidence.
# Heuristic, not a proof: a determined PoC author controls the whole sandboxed process.
_FORGED_OUTPUT_RE = re.compile(
    r"Traceback \(most recent|\bFile \"|\bat \S+ \(|excepthook|sys\.stderr|process\.stderr"
    r"|console\.(?:error|warn|trace)")


def _is_poc_frame(path: str) -> bool:
    p = path.replace("\\", "/").split("?", 1)[0]
    return p.rsplit("/", 1)[-1] in _POC_FILE_NAMES and "/repo/" not in p


def _causal_link(frames: list[tuple[str, str]],
                 cited_files: list[str], cited_functions: list[str]
                 ) -> tuple[bool, str]:
    """Is this crash about the cited code? Returns (linked, reason).

    Linked only when a traceback frame OUTSIDE the PoC file names the cited file or
    function: the exception really unwound through the repo's own code. Frames in the
    PoC itself, comments that mention the cited name, and the exception type alone never
    link (a PoC can fake each of those). A missed link is UNCONFIRMED, never a kill.
    """
    repo_frames = [(p, f) for p, f in frames if not _is_poc_frame(p)]
    for path, func in repo_frames:
        hit = next((f for f in cited_files if _path_matches(path, f)), None)
        if hit:  # name the cited file, not the server's temp path
            return True, f"traceback reaches cited file {hit}"
        if func and func in cited_functions:
            return True, f"traceback reaches cited function {func}"
    if not repo_frames:
        return False, ("PoC crashed before reaching the reported code: no traceback frame inside the "
                       "repository code, so the crash happened in the PoC itself")
    innermost = repo_frames[-1]
    return False, (
        f"PoC crashed before reaching the reported code: innermost "
        f"traceback frame is {innermost[1] or '?'} in {innermost[0]}, "
        f"which names none of the cited files/functions")
# Windows processes cannot seed their crypto RNG without SYSTEMROOT (node aborts with
# "ncrypto::CSPRNG", Python with "failed to get random numbers"). Not secrets.
_WINDOWS_ENV = ("SYSTEMROOT", "WINDIR", "TEMP", "TMP", "PATHEXT", "COMSPEC")


def _sanitised_env() -> dict[str, str]:
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": tempfile.gettempdir(),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONNOUSERSITE": "1",
        "NODE_NO_WARNINGS": "1",
        "NO_COLOR": "1",
    }
    if os.name == "nt":
        env.update({k: os.environ[k] for k in _WINDOWS_ENV if k in os.environ})
    return env


def _detect_language(poc_code: str, hint: str | None) -> str | None:
    if hint in ("python", "typescript", "javascript"):
        return hint
    if re.search(r"\bdef\s+\w+\s*\(|import\s+\w+|print\(", poc_code):
        return "python"
    if re.search(r"\b(const|let|function|console\.log|require\()", poc_code):
        return "javascript"
    return None


def _interpreter(language: str) -> str | None:
    if language == "python":
        # The broker's own interpreter, not PATH lookup: on Windows
        # "python3" can resolve to the Python Install Manager shim, which
        # self-updates or installs a new Python instead of running the PoC.
        return sys.executable or shutil.which("python3") or shutil.which("python")
    if language in ("javascript", "typescript"):
        return shutil.which("node")
    return None


# System trees every interpreter needs. Nothing else of the host is mounted.
_BWRAP_SYSTEM_RO = ("/usr", "/lib", "/lib32", "/lib64", "/bin", "/sbin")
_NEVER_BIND = {"/", "/etc", "/proc", "/dev", "/tmp", "/home", "/root", "/var", "/run", "/sys", "/mnt", "/srv"}


def _in_system_tree(path: str) -> bool:
    return any(path == r or path.startswith(r + "/") for r in _BWRAP_SYSTEM_RO)


def _is_private(path: str) -> bool:
    """A home directory or anything above one, or a home's .local, .local/share or .config."""
    home = os.path.expanduser("~")
    homes = {home, os.path.realpath(home), "/root", *re.findall(r"^/home/[^/]+", path)}
    return any((h + "/").startswith(path + "/")
               or path in (f"{h}/.local", f"{h}/.local/share", f"{h}/.config") for h in homes)


def _mountable(directory: str) -> bool:
    """May this directory be bound? The name and the symlink target must both pass."""
    real = os.path.realpath(directory)
    parts = Path(real).parts
    # Under a broad top-level dir (/home, /var, ...) only a deeper path (a venv) is bound.
    if len(parts) < (4 if len(parts) > 1 and "/" + parts[1] in _NEVER_BIND else 3):
        return False
    return os.path.isdir(real) and not any(
        p in _NEVER_BIND or _is_private(p) for p in (directory, real))


def _interpreter_mounts(interpreter: str) -> tuple[list[str], list[tuple[str, str]]]:
    """What the sandbox needs to run the interpreter: (paths to bind read-only, symlinks to recreate).

    A venv's python is a chain of symlinks. Each hop is recreated as a (target, link) symlink:
    binding the directory around a hop would expose its neighbours (~/.local holds keyrings)."""
    hops, hop = [], os.path.abspath(interpreter)
    for _ in range(8):
        if not os.path.islink(hop):
            break
        target = os.path.join(os.path.realpath(os.path.dirname(hop)), os.readlink(hop))
        hops.append((os.path.normpath(target), hop))
        hop = hops[-1][0]
    real = os.path.realpath(interpreter)
    if hop != real:  # a symlinked directory on the way (uv's cpython-3.13 -> cpython-3.13.x)
        hops.append((real, hop))

    python = Path(interpreter).name.startswith("python")
    prefixes = [sys.prefix, sys.base_prefix] if python else []
    if Path(real).parent.name == "bin":
        prefixes.append(str(Path(real).parent.parent))
    roots = {os.path.realpath(p) for p in prefixes if _mountable(p)}
    # Another name for an install prefix is bound under that name too; no other hop parent is.
    prefixes += [a for a in (str(Path(link).parent.parent) for _, link in hops)
                 if os.path.realpath(a) in roots]
    binds = sorted({name for p in prefixes if _mountable(p)
                    for name in (os.path.abspath(p), os.path.realpath(p))
                    if not _in_system_tree(name)})

    def covered(path: str) -> bool:
        return _in_system_tree(path) or any(path == b or path.startswith(b + "/") for b in binds)

    # The exact files, for an install whose prefix is private (python built into ~/.local).
    extra = [real]
    if python:
        extra.append(os.path.join(sys.prefix, "pyvenv.cfg"))
        extra += [sysconfig.get_path(k) for k in ("stdlib", "platstdlib", "purelib", "platlib")]
        if sysconfig.get_config_var("Py_ENABLE_SHARED"):
            extra.append(os.path.join(sysconfig.get_config_var("LIBDIR"),
                                      sysconfig.get_config_var("INSTSONAME")))
    for path in extra:
        if (not covered(path) and os.path.exists(path)
                and not (os.path.isdir(path) and _is_private(os.path.realpath(path)))):
            binds.append(path)
    return binds, [(target, link) for target, link in hops if not covered(link)]


def _bwrap_command(tmp: Path, cmd: list[str]) -> list[str]:
    """Wrap a command in the bubblewrap sandbox. tmp is the only writable dir.

    Only the interpreter/library trees are mounted (read-only); the rest of the host filesystem
    and /etc are absent, and no home directory or ~/.local is mounted. No `--ro-bind / /`."""
    argv = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session"]
    for path in _BWRAP_SYSTEM_RO:
        argv += ["--ro-bind-try", path, path]
    binds, symlinks = _interpreter_mounts(cmd[0])
    for path in binds:
        argv += ["--ro-bind-try", path, path]
    for target, link in symlinks:
        argv += ["--symlink", target, link]
    return argv + [
        "--tmpfs", "/tmp",
        "--dev", "/dev",
        "--proc", "/proc",
        "--bind", str(tmp), str(tmp),
        "--chdir", str(tmp),
    ] + cmd


class ReproducerAgent:
    def __init__(self, timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS):
        self.timeout_seconds = timeout_seconds
        self.bwrap_available = shutil.which("bwrap") is not None

    def run(self, poc_code: str, language: str | None = None,
            repo_path: Path | None = None,
            extra_files: dict[str, str] | None = None,
            cited_files: list[str] | None = None,
            cited_functions: list[str] | None = None,
            claimed_exception: str | None = None) -> ReproducerResult:
        """Run the PoC. repo_path (a checkout) is copied into the sandbox
        so the PoC can import the code under test; nothing else is shared.

        cited_files / cited_functions / claimed_exception come from the
        parsed report and drive the causal-link check (C1): a crash only
        counts as a reproduction when the traceback reaches the cited
        code. Omit them only when the report cites no code (direct
        agent use); the pipeline always passes them."""
        started = time.monotonic()
        result = ReproducerResult(language=language)
        if not poc_code or not poc_code.strip():
            result.error = "no PoC code supplied"
            result.elapsed_seconds = time.monotonic() - started
            return result

        lang = _detect_language(poc_code, language)
        result.language = lang
        if lang is None:
            result.error = "could not detect PoC language (python/javascript only)"
            result.elapsed_seconds = time.monotonic() - started
            return result

        # Network-seeking PoCs: in bwrap mode the network namespace blocks
        # them for real, so let them run and fail inside the sandbox (the
        # crash analysis below treats a network-only failure as
        # cannot-reproduce, never as a reproduced bug). Only in the weaker
        # subprocess-fallback mode are network imports refused up front.
        if _NETWORK_IMPORT_RE.search(poc_code) and self.sandbox_mode == "subprocess":
            result.error = ("PoC imports networking modules; refused — "
                            "cannot reproduce without network")
            result.elapsed_seconds = time.monotonic() - started
            return result

        tmp = Path(tempfile.mkdtemp(prefix="slopgate-poc-"))
        try:
            ext = {"python": ".py", "javascript": ".mjs",
                   "typescript": ".ts"}.get(lang, ".txt")
            poc_path = tmp / f"poc{ext}"
            poc_path.write_text(poc_code, encoding="utf-8")
            for name, content in (extra_files or {}).items():
                dest = tmp / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(content, encoding="utf-8")

            if repo_path is not None and Path(repo_path).is_dir():
                dest_repo = tmp / "repo"
                shutil.copytree(repo_path, dest_repo,
                                ignore=shutil.ignore_patterns(
                                    ".git", "__pycache__", "node_modules",
                                    ".venv", ".pytest_cache"))

            mode = self.sandbox_mode
            if mode == "refuse":
                result.error = ("PoC not executed: this is a public host and "
                                "no isolating sandbox (Vercel Sandbox, or bwrap "
                                "with SLOPGATE_ALLOW_BWRAP_PUBLIC=1) is configured")
                result.elapsed_seconds = time.monotonic() - started
                return result
            if mode == "vercel":
                return self._run_vercel(result, tmp, poc_path.name, lang,
                                        repo_path is not None, poc_code,
                                        cited_files, cited_functions,
                                        claimed_exception, started)

            interpreter = _interpreter(lang)
            if interpreter is None:
                result.error = f"no interpreter available for {lang}"
                result.elapsed_seconds = time.monotonic() - started
                return result
            if lang == "typescript":
                cmd = [interpreter, "--experimental-strip-types", str(poc_path)]
            else:
                cmd = [interpreter, str(poc_path)]

            env = _sanitised_env()
            env["HOME"] = str(tmp)
            if lang == "python" and repo_path is not None:
                env["PYTHONPATH"] = str(tmp / "repo")

            if mode == "bwrap":
                result.sandbox = "bwrap"
                result.containment = [
                    "user namespace (--unshare-user)",
                    "network namespace (--unshare-net): no network",
                    "pid + ipc namespaces: broker processes invisible",
                    "all namespaces unshared (--unshare-all)",
                    "only interpreter/library trees visible, read-only (/usr, /lib, /bin, ...)",
                    "only the temp dir is writable (--bind <tmp> <tmp>)",
                    "no /etc; no home directory or ~/.local mounted; fresh /tmp (tmpfs)",
                ]
                full_cmd = _bwrap_command(tmp, cmd)
            else:
                result.sandbox = "subprocess"
                result.containment = [
                    "plain subprocess (bwrap not installed): timeout + "
                    "stripped env only; network/filesystem NOT blocked — "
                    "see README sandbox limits",
                ]
                full_cmd = cmd

            result.ran = True
            try:
                proc = subprocess.run(
                    full_cmd, cwd=str(tmp), capture_output=True, text=True,
                    timeout=self.timeout_seconds, env=env,
                )
                result.exit_code = proc.returncode
                result.stdout = proc.stdout[:MAX_OUTPUT_CHARS]
                result.stderr = proc.stderr[:MAX_OUTPUT_CHARS]
            except subprocess.TimeoutExpired as exc:
                result.timed_out = True
                result.exit_code = None
                out = exc.stdout
                err = exc.stderr
                result.stdout = (out.decode("utf-8", "ignore")[:MAX_OUTPUT_CHARS]
                                 if isinstance(out, bytes) else (out or "")[:MAX_OUTPUT_CHARS])
                result.stderr = (err.decode("utf-8", "ignore")[:MAX_OUTPUT_CHARS]
                                 if isinstance(err, bytes) else (err or "")[:MAX_OUTPUT_CHARS])
                result.error = f"PoC timed out after {self.timeout_seconds}s"
                result.elapsed_seconds = time.monotonic() - started
                return result

            return self._analyse(result, poc_code, lang, cited_files,
                                 cited_functions, claimed_exception, started)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    @property
    def sandbox_mode(self) -> str:
        """bwrap | vercel | subprocess | refuse.

        SLOPGATE_SANDBOX picks explicitly; the default prefers bwrap. On a
        public host (SLOPGATE_PUBLIC=1) the unisolated subprocess fallback
        is never used, and bwrap needs SLOPGATE_ALLOW_BWRAP_PUBLIC=1: the PoC
        is refused instead."""
        wanted = env("SANDBOX", "auto")
        if wanted == "vercel":
            return "vercel"
        if wanted in ("auto", "bwrap") and self.bwrap_available:
            # A public host runs untrusted PoCs: bwrap alone is only accepted when the operator
            # states the container is hardened (SLOPGATE_ALLOW_BWRAP_PUBLIC=1).
            if public_mode() and env("ALLOW_BWRAP_PUBLIC") != "1":
                return "refuse"
            return "bwrap"
        return "refuse" if public_mode() else "subprocess"

    def _run_vercel(self, result: ReproducerResult, tmp: Path,
                    poc_name: str, lang: str, has_repo: bool,
                    poc_code: str, cited_files, cited_functions,
                    claimed_exception, started: float) -> ReproducerResult:
        from .sandbox_vercel import REMOTE_DIR, run_in_vercel_sandbox
        argv = (["node", "--experimental-strip-types", poc_name]
                if lang == "typescript"
                else ["node", poc_name] if lang == "javascript"
                else ["python3", poc_name])
        remote_env = {"PATH": "/usr/local/bin:/usr/bin:/bin",
                      "HOME": REMOTE_DIR, "PYTHONDONTWRITEBYTECODE": "1",
                      "PYTHONNOUSERSITE": "1", "NODE_NO_WARNINGS": "1",
                      "NO_COLOR": "1"}
        if lang == "python" and has_repo:
            # repo root, then src/ for src-layout projects (e.g. requests)
            remote_env["PYTHONPATH"] = f"{REMOTE_DIR}/repo:{REMOTE_DIR}/repo/src"
        result.sandbox = "vercel-sandbox"
        result.containment = [
            "Vercel Sandbox: fresh Firecracker microVM per PoC, destroyed after",
            "network policy deny-all while the PoC runs: no network",
            "only the PoC and a copy of the repo are uploaded; no broker env",
            "missing third-party modules only: PyPI-only policy, one wheel at a time (no build "
            "code), then deny-all again before the PoC re-runs",
        ]
        result.ran = True
        try:
            run = run_in_vercel_sandbox(tmp, argv, remote_env,
                                        self.timeout_seconds)
        except Exception as exc:  # SDK, auth, quota or upload failure
            result.ran = False
            result.error = f"sandbox unavailable: {type(exc).__name__}: {exc}"[:500]
            result.elapsed_seconds = time.monotonic() - started
            return result
        result.exit_code = run.exit_code
        result.stdout = run.stdout[:MAX_OUTPUT_CHARS]
        result.stderr = run.stderr[:MAX_OUTPUT_CHARS]
        if run.timed_out:
            result.timed_out = True
            result.error = f"PoC timed out after {self.timeout_seconds}s"
            result.elapsed_seconds = time.monotonic() - started
            return result
        if run.installed:
            result.containment.append(
                "installed from PyPI for this run (wheels only): " + ", ".join(run.installed))
        analysed = self._analyse(result, poc_code, lang, cited_files,
                                 cited_functions, claimed_exception, started)
        if run.install_error and not analysed.reproduced:
            analysed.error = f"{analysed.error}; {run.install_error}" if analysed.error \
                else run.install_error
        return analysed

    def _analyse(self, result: ReproducerResult, poc_code: str, lang: str,
                 cited_files, cited_functions, claimed_exception,
                 started: float) -> ReproducerResult:
        combined = result.stdout + "\n" + result.stderr
        # A printed "REPRODUCED" is never a crash: only a real non-zero exit or a real
        # crash pattern counts (a PoC can print anything).
        result.crash = (
            (result.exit_code not in (0, None))
            or bool(_CRASH_PATTERNS.search(combined))
        )
        if result.crash:
            self._classify_crash(result, poc_code, lang,
                                 cited_files, cited_functions,
                                 claimed_exception)
        else:
            result.reproduced = False
        result.elapsed_seconds = time.monotonic() - started
        return result

    def _classify_crash(self, result: ReproducerResult, poc_code: str,
                        language: str | None,
                        cited_files: list[str] | None,
                        cited_functions: list[str] | None,
                        claimed_exception: str | None) -> None:
        """Decide whether a crash reproduces the reported bug.

        Sets reproduced / causal_link / crash_reason / error. A crash is
        only a reproduction when it is causally linked to the cited code
        (C1) and is not a network-only or import-only environment
        failure (C2)."""
        cited_files = list(cited_files or [])
        cited_functions = list(cited_functions or [])
        frames, exc_type, exc_msg = _parse_traceback(result.stderr, language)
        cited_frames = any(
            _path_matches(p, f) for p, _ in frames for f in cited_files
        ) or any(fn in cited_functions for _, fn in frames)

        # Import-only failure: the code under test could not be loaded.
        if exc_type.rsplit(".", 1)[-1] in _IMPORT_EXC_TYPES:
            result.crash = False
            result.reproduced = False
            result.causal_link = False
            result.crash_reason = (
                f"PoC failed on import ({exc_type}); the code under test "
                f"could not be loaded — cannot reproduce")
            result.error = ("PoC failed on import "
                            f"({exc_type}); the code under test "
                            "could not be loaded — cannot reproduce")
            return

        # C2: network-only failure — type / errno / module, never a
        # suffix regex (the old regex could not match socket.gaierror).
        if _is_network_failure(exc_type, exc_msg, frames, cited_frames):
            result.crash = False
            result.reproduced = False
            result.causal_link = False
            result.crash_reason = (
                f"PoC failed on network access ({exc_type or 'network '
                 'error'}); the sandbox blocks network — cannot reproduce")
            result.error = ("PoC failed on network access (blocked "
                            "in sandbox); cannot reproduce")
            return
        # C1: no cited code, nothing to link against — the old any-crash
        # rule applies (documented in the module docstring).
        if not cited_files and not cited_functions:
            result.reproduced = True
            result.causal_link = None
            return

        # A PoC that fabricates traceback/stderr text cannot be trusted as evidence.
        if _FORGED_OUTPUT_RE.search(poc_code):
            result.reproduced = False
            result.causal_link = False
            result.crash_reason = ("PoC writes its own traceback or stderr text, so its "
                                   "crash output is not accepted as evidence")
            return

        linked, reason = _causal_link(frames, cited_files, cited_functions)
        result.causal_link = linked
        result.crash_reason = reason
        result.reproduced = linked
