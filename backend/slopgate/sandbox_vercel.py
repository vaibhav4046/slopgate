"""Run a PoC inside a Vercel Sandbox microVM (Firecracker), network denied.

Used when the broker runs on a host without bubblewrap (e.g. a Vercel
Function). The PoC directory (PoC file + copy of the repo under test) is
packed into one tarball, uploaded, unpacked and run under coreutils
`timeout`. The VM is destroyed when the call returns. Nothing from the
broker's environment is passed in: only the env dict given here.

Auth: inside a Vercel Function the SDK uses the request's OIDC token;
locally, VERCEL_OIDC_TOKEN (from `vercel env pull`).
"""
from __future__ import annotations

import io
import tarfile
from dataclasses import dataclass
from pathlib import Path

REMOTE_DIR = "/tmp/slopgate-poc"
MAX_UPLOAD_BYTES = 25_000_000  # packed size cap; a demo repo is a few KB
TIMEOUT_EXIT = 124  # coreutils `timeout` exit status


@dataclass(frozen=True)
class SandboxRun:
    exit_code: int | None
    stdout: str
    stderr: str
    timed_out: bool


def _pack(local_dir: Path) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        tar.add(local_dir, arcname=".")
    data = buf.getvalue()
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError(f"PoC bundle is {len(data)} bytes packed; "
                         f"limit is {MAX_UPLOAD_BYTES}")
    return data


def run_in_vercel_sandbox(local_dir: Path, argv: list[str],
                          env: dict[str, str],
                          timeout_seconds: int) -> SandboxRun:
    """Run argv (relative to the unpacked local_dir) in a fresh microVM."""
    from vercel.sandbox import NetworkPolicy
    from vercel.sandbox import sync as sandbox

    bundle = _pack(local_dir)
    with sandbox.create_sandbox(
            network_policy=NetworkPolicy.deny_all(),
            execution_time_limit=timeout_seconds + 60) as box:
        box.fs.mkdir(REMOTE_DIR)
        box.fs.write_bytes(f"{REMOTE_DIR}/bundle.tgz", bundle)
        unpack = box.run_command("tar", ["xzf", "bundle.tgz"],
                                 cwd=REMOTE_DIR, capture_output=True)
        if unpack.returncode != 0:
            raise RuntimeError("could not unpack PoC bundle in sandbox: "
                               + unpack.stderr.decode("utf-8", "replace"))
        done = box.run_command(
            "timeout", [str(timeout_seconds), *argv], cwd=REMOTE_DIR,
            env=env, capture_output=True)
    timed_out = done.returncode == TIMEOUT_EXIT
    return SandboxRun(
        exit_code=None if timed_out else done.returncode,
        stdout=done.stdout.decode("utf-8", "replace"),
        stderr=done.stderr.decode("utf-8", "replace"),
        timed_out=timed_out)
