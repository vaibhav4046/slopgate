"""Run a PoC inside a Vercel Sandbox microVM (Firecracker), network denied.

Used when the broker runs on a host without bubblewrap (e.g. a Vercel
Function). The PoC directory (PoC file + copy of the repo under test) is
packed into one tarball, uploaded, unpacked and run under coreutils
`timeout`. The VM is destroyed when the call returns. Nothing from the
broker's environment is passed in: only the env dict given here.

Dependencies (real repos import third-party packages): the PoC always runs with the network
denied. If it dies on `ModuleNotFoundError` for a module that is NOT part of the repo itself,
the sandbox is switched to a PyPI-only policy (pypi.org + files.pythonhosted.org, nothing else),
that one package is installed as a wheel (`--only-binary=:all:`, so no build code runs), the
policy is switched back to deny-all, and the PoC re-runs. Bounded by a package count, a
per-install timeout and a wall-clock deadline. Every installed name is returned to the caller.

Auth: inside a Vercel Function the SDK uses the request's OIDC token;
locally, VERCEL_OIDC_TOKEN (from `vercel env pull`).
"""
from __future__ import annotations

import io
import re
import tarfile
import time
from dataclasses import dataclass
from pathlib import Path

REMOTE_DIR = "/tmp/slopgate-poc"
MAX_UPLOAD_BYTES = 25_000_000  # packed size cap; a demo repo is a few KB
TIMEOUT_EXIT = 124  # coreutils `timeout` exit status
DEPS_DIR = "/tmp/slopgate-deps"
MAX_INSTALLS = 5
INSTALL_TIMEOUT_SECONDS = 40
INSTALL_DEADLINE_SECONDS = 75  # the broker function itself is capped at 120 s
PYPI_HOSTS = ("pypi.org", "files.pythonhosted.org")
_MISSING_MODULE_RE = re.compile(r"No module named '([A-Za-z0-9_.]+)'")
_DIST_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
# import name -> PyPI distribution name, for the common mismatches
_DIST_FOR_MODULE = {
    "yaml": "PyYAML", "PIL": "Pillow", "bs4": "beautifulsoup4", "dateutil": "python-dateutil",
    "attr": "attrs", "jwt": "PyJWT", "dotenv": "python-dotenv", "OpenSSL": "pyOpenSSL",
    "Crypto": "pycryptodome", "sklearn": "scikit-learn", "cv2": "opencv-python-headless",
    "serial": "pyserial", "markdown": "Markdown",
}


@dataclass(frozen=True)
class SandboxRun:
    exit_code: int | None
    stdout: str
    stderr: str
    timed_out: bool
    installed: tuple[str, ...] = ()
    install_error: str | None = None


def _pack(local_dir: Path) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        tar.add(local_dir, arcname=".")
    data = buf.getvalue()
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError(f"PoC bundle is {len(data)} bytes packed; "
                         f"limit is {MAX_UPLOAD_BYTES}")
    return data


def _own_names(local_dir: Path) -> frozenset[str]:
    """Top-level import names the repo under test provides itself. A missing module with one
    of these names is a path problem, never something to fetch from PyPI (that would test a
    different version of the code than the pinned commit)."""
    names: set[str] = set()
    for root in (local_dir / "repo", local_dir / "repo" / "src"):
        if root.is_dir():
            for child in root.iterdir():
                names.add(child.stem if child.is_file() else child.name)
    return frozenset(names)


def _missing_top_level(stderr: str) -> str | None:
    found = _MISSING_MODULE_RE.findall(stderr)
    return found[-1].split(".", 1)[0] if found else None


def _pip_install(box, dist: str) -> str | None:
    """Install one wheel under a PyPI-only policy; always re-lock to deny-all. None = ok."""
    from vercel.sandbox import NetworkPolicy
    box.update(network_policy=NetworkPolicy.custom(allow={h: [] for h in PYPI_HOSTS}))
    try:
        done = box.run_command(
            "timeout", [str(INSTALL_TIMEOUT_SECONDS), "python3", "-m", "pip", "install",
                        "--no-input", "--disable-pip-version-check", "--only-binary=:all:",
                        "--target", DEPS_DIR, dist],
            cwd=REMOTE_DIR, capture_output=True)
    finally:
        # Fail closed: if the lock cannot be applied this raises, and the PoC never re-runs.
        box.update(network_policy=NetworkPolicy.deny_all())
    if done.returncode == 0:
        return None
    tail = done.stderr.decode("utf-8", "replace").strip().splitlines()[-1:] or ["pip failed"]
    return f"could not install {dist} from PyPI as a wheel: {tail[0][:160]}"


def run_in_vercel_sandbox(local_dir: Path, argv: list[str],
                          env: dict[str, str],
                          timeout_seconds: int) -> SandboxRun:
    """Run argv (relative to the unpacked local_dir) in a fresh microVM."""
    from vercel.sandbox import NetworkPolicy
    from vercel.sandbox import sync as sandbox

    bundle = _pack(local_dir)
    own = _own_names(local_dir)
    can_install = bool(argv) and argv[0].startswith("python")
    installed: list[str] = []
    install_error: str | None = None
    deadline = time.monotonic() + INSTALL_DEADLINE_SECONDS
    limit = timeout_seconds * (MAX_INSTALLS + 1) + INSTALL_TIMEOUT_SECONDS * MAX_INSTALLS + 60
    with sandbox.create_sandbox(
            network_policy=NetworkPolicy.deny_all(),
            execution_time_limit=limit) as box:
        box.fs.mkdir(REMOTE_DIR)
        box.fs.write_bytes(f"{REMOTE_DIR}/bundle.tgz", bundle)
        unpack = box.run_command("tar", ["xzf", "bundle.tgz"],
                                 cwd=REMOTE_DIR, capture_output=True)
        if unpack.returncode != 0:
            raise RuntimeError("could not unpack PoC bundle in sandbox: "
                               + unpack.stderr.decode("utf-8", "replace"))

        def run_poc():
            run_env = dict(env)
            if installed:  # the repo's own code stays first on the path
                run_env["PYTHONPATH"] = ":".join(
                    p for p in (env.get("PYTHONPATH"), DEPS_DIR) if p)
            return box.run_command("timeout", [str(timeout_seconds), *argv],
                                   cwd=REMOTE_DIR, env=run_env, capture_output=True)

        done = run_poc()
        tried: set[str] = set()
        while (can_install and done.returncode not in (0, TIMEOUT_EXIT)
               and len(installed) < MAX_INSTALLS and time.monotonic() < deadline):
            mod = _missing_top_level(done.stderr.decode("utf-8", "replace"))
            if not mod or mod in own or mod in tried:
                break
            tried.add(mod)
            dist = _DIST_FOR_MODULE.get(mod, mod)
            if not _DIST_NAME.match(dist):
                break
            install_error = _pip_install(box, dist)
            if install_error:
                break
            installed.append(dist)
            done = run_poc()
    timed_out = done.returncode == TIMEOUT_EXIT
    return SandboxRun(
        exit_code=None if timed_out else done.returncode,
        stdout=done.stdout.decode("utf-8", "replace"),
        stderr=done.stderr.decode("utf-8", "replace"),
        timed_out=timed_out,
        installed=tuple(installed),
        install_error=install_error)
