"""Reproducer Agent tests — sandbox behaviour, no network.

Includes the sandbox-containment test: a PoC that tries network access
and a PoC that tries to write outside the temp dir must be blocked and
reported, and the exact sandbox mechanism must be recorded on the result.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from slopgate.reproducer import ReproducerAgent, _bwrap_command

AGENT = ReproducerAgent()


def test_clean_exit_not_reproduced():
    r = AGENT.run("print('ok')", language="python")
    assert r.ran and not r.reproduced and not r.crash
    assert r.exit_code == 0


def test_exception_reproduced():
    r = AGENT.run("raise ValueError('boom')", language="python")
    assert r.ran and r.reproduced and r.crash
    assert r.exit_code != 0


def test_traceback_detected():
    r = AGENT.run("1 / 0", language="python")
    assert r.reproduced
    assert "ZeroDivisionError" in r.stderr


def test_no_poc_returns_error():
    r = AGENT.run("", language="python")
    assert not r.ran and r.error


def test_unknown_language_returns_error():
    r = AGENT.run("some random prose with no code markers at all",
                  language=None)
    assert not r.ran and r.error


def test_timeout_reported():
    agent = ReproducerAgent(timeout_seconds=2)
    r = agent.run("import time; time.sleep(30)", language="python")
    assert r.timed_out and not r.reproduced
    assert "timed out" in (r.error or "")


def test_js_poc_runs():
    r = AGENT.run("console.log('hello');", language="javascript")
    assert r.ran and not r.reproduced and r.exit_code == 0


def test_js_throw_reproduced():
    r = AGENT.run("throw new TypeError('nope');", language="javascript")
    assert r.reproduced and r.crash


def test_network_import_refused_in_fallback_mode():
    """Subprocess-fallback mode (no bwrap) refuses network imports up front."""
    agent = ReproducerAgent()
    agent.bwrap_available = False
    r = agent.run("import socket\nsocket.create_connection(('8.8.8.8', 53))",
                  language="python")
    assert not r.ran
    assert "network" in (r.error or "").lower()


@pytest.mark.skipif(not AGENT.bwrap_available, reason="bwrap not installed")
def test_network_blocked_inside_bwrap():
    """In bwrap mode the PoC runs, the connection fails inside the net
    namespace, and that failure is NOT counted as a reproduced bug."""
    code = ("import socket\n"
            "socket.create_connection(('8.8.8.8', 53), timeout=3)\n")
    r = AGENT.run(code, language="python")
    assert r.ran
    assert not r.reproduced
    assert r.sandbox == "bwrap"
    assert "network" in (r.error or "").lower()


@pytest.mark.skipif(not AGENT.bwrap_available, reason="bwrap not installed")
def test_network_import_refused_js():
    code = ("import net from 'node:net';\n"
            "const s = net.connect(80, 'example.com');\n"
            "s.on('error', (e) => { console.log('NET BLOCKED', e.code); process.exit(0); });\n"
            "s.on('connect', () => { console.log('NETWORK REACHED'); process.exit(1); });\n"
            "setTimeout(() => { console.log('TIMEOUT'); process.exit(0); }, 5000);\n")
    r = AGENT.run(code, language="javascript")
    assert r.ran
    assert not r.reproduced
    assert "NET BLOCKED" in r.stdout


@pytest.mark.skipif(not AGENT.bwrap_available, reason="bwrap not installed")
def test_bwrap_blocks_network_and_escape(tmp_path):
    """Containment: network fails, writes outside the temp dir fail,
    writes inside the temp dir succeed. The mechanism is recorded."""
    escape_probe = tmp_path / "escape_probe.txt"
    if escape_probe.exists():
        escape_probe.unlink()
    code = (
        "import socket\n"
        "try:\n"
        "    socket.create_connection(('8.8.8.8', 53), timeout=3)\n"
        "    print('NETWORK REACHED')\n"
        "except Exception as e:\n"
        "    print('NET BLOCKED', type(e).__name__)\n"
        "try:\n"
        f"    open({str(escape_probe)!r}, 'w').write('x')\n"
        "    print('ESCAPE WRITE SUCCEEDED')\n"
        "except Exception as e:\n"
        "    print('ESCAPE BLOCKED', type(e).__name__)\n"
        "open('inside.txt', 'w').write('ok')\n"
        "print('INSIDE WRITE OK')\n"
    )
    r = AGENT.run(code, language="python")
    assert r.sandbox == "bwrap"
    assert "NET BLOCKED" in r.stdout
    assert "ESCAPE BLOCKED" in r.stdout
    assert "INSIDE WRITE OK" in r.stdout
    assert not escape_probe.exists()
    assert r.containment, "sandbox mechanism must be recorded"


def test_sandbox_field_recorded():
    r = AGENT.run("print(1)", language="python")
    assert r.sandbox in ("bwrap", "subprocess")
    assert isinstance(r.containment, list)


def test_repo_copy_importable(tmp_path):
    repo = tmp_path / "repo"
    (repo / "mypkg").mkdir(parents=True)
    (repo / "mypkg" / "__init__.py").write_text("")
    (repo / "mypkg" / "calc.py").write_text(
        "def divide(a, b):\n    return a / b\n")
    code = ("from mypkg.calc import divide\n"
            "print(divide(10, 0))\n")
    r = AGENT.run(code, language="python", repo_path=repo)
    assert r.reproduced
    assert "ZeroDivisionError" in r.stderr


def test_import_error_is_not_a_reproduction():
    """A PoC that crashes only because it cannot import the code under
    test proves nothing about the reported bug. Without this, a
    hallucinated report whose repo could not be checked out 'reproduces'
    on a ModuleNotFoundError and comes back CONFIRMED."""
    r = AGENT.run("from nosuch_module_xyz import verify_token_v2\n"
                  "print(verify_token_v2('x'))\n", language="python")
    assert r.ran
    assert not r.reproduced
    assert not r.crash
    assert "import" in (r.error or "").lower()


def test_stdout_truncated():
    r = AGENT.run("print('x' * 20000)", language="python")
    assert len(r.stdout) <= 8000


# ---------------------------------------------------------------------------
# Causal link (judge C1/C2, 2 Dec 2026): a crash only reproduces the
# reported bug when the traceback reaches the cited code. Before this,
# ANY non-zero exit counted as a reproduction.
# ---------------------------------------------------------------------------

def _divide_repo(tmp_path):
    repo = tmp_path / "repo"
    (repo / "mypkg").mkdir(parents=True)
    (repo / "mypkg" / "__init__.py").write_text("")
    (repo / "mypkg" / "calc.py").write_text(
        "def divide(a, b):\n    return a / b\n")
    return repo


def _ts_repo(tmp_path):
    repo = tmp_path / "tsrepo"
    (repo / "src").mkdir(parents=True)
    (repo / "src" / "index.ts").write_text(
        "export function firstUpper(s: string): string {\n"
        "  if (s.length === 0) throw new RangeError('empty input');\n"
        "  return s[0].toUpperCase() + s.slice(1);\n}\n")
    (repo / "package.json").write_text('{"name": "tsrepo", "type": "module"}')
    return repo


def test_typo_poc_does_not_confirm(tmp_path):
    """Judge C1 (extra probe): a PoC that only crashes on its own typo
    never touches the reported code — must NOT confirm."""
    repo = _divide_repo(tmp_path)
    r = AGENT.run("print(typo_undefined_variable_xyz)\n", language="python",
                  repo_path=repo, cited_files=["mypkg/calc.py"],
                  cited_functions=["divide"])
    assert r.ran and r.crash and not r.reproduced
    assert r.causal_link is False
    assert "PoC itself" in r.crash_reason or "before reaching" in r.crash_reason


def test_crash_before_cited_code_does_not_confirm(tmp_path):
    """Judge C1/T7: the PoC crashes reading a file on line 1, before
    the cited function ever runs. The crash is real; it proves nothing
    about the report."""
    repo = _divide_repo(tmp_path)
    code = ("print(open('/tmp/definitely-not-here-xyz/passwd').read())\n"
            "from mypkg.calc import divide\nprint(divide(10, 0))\n")
    r = AGENT.run(code, language="python", repo_path=repo,
                  cited_files=["mypkg/calc.py"], cited_functions=["divide"])
    assert r.ran and r.crash and not r.reproduced
    assert r.causal_link is False
    assert "PoC itself" in r.crash_reason or "before reaching" in r.crash_reason


def test_network_gaierror_is_cannot_reproduce():
    """Judge C2: exactly the judge's PoC — socket.create_connection to
    example.com, never touching the cited code. The old suffix regex
    could not match socket.gaierror (no Error/Exception suffix, and
    \\w+ cannot span the dot), so this came back CONFIRMED."""
    code = ("import socket\n"
            "s=socket.create_connection(('example.com',80),timeout=3)\n"
            "print('connected')\n")
    r = AGENT.run(code, language="python",
                  cited_files=["mypkg/calc.py"], cited_functions=["divide"])
    assert not r.reproduced  # the property C2 protects: never CONFIRMED
    if not AGENT.bwrap_available:  # no network namespace (e.g. Windows): refused before running
        assert not r.ran and "refused" in (r.error or "")
        return
    assert r.ran and not r.crash
    assert r.causal_link is False
    assert "network" in (r.error or "").lower()


def test_real_divide_poc_confirms_with_causal_link(tmp_path):
    repo = _divide_repo(tmp_path)
    code = "from mypkg.calc import divide\nprint(divide(10, 0))\n"
    r = AGENT.run(code, language="python", repo_path=repo,
                  cited_files=["mypkg/calc.py"], cited_functions=["divide"])
    assert r.reproduced and r.causal_link is True
    assert "calc.py" in r.crash_reason or "divide" in r.crash_reason


def test_claimed_exception_alone_never_links(tmp_path):
    """6 Dec 2026: the old exception-type link let a PoC import the cited code,
    then crash on its own ``1 / 0``. The traceback never passes through the repo,
    so it proves nothing: UNCONFIRMED, not CONFIRMED."""
    repo = _divide_repo(tmp_path)
    code = "from mypkg.calc import divide\nprint(1 / 0)\n"
    r = AGENT.run(code, language="python", repo_path=repo,
                  cited_files=["mypkg/calc.py"], cited_functions=["divide"],
                  claimed_exception="ZeroDivisionError")
    assert r.crash and not r.reproduced and r.causal_link is False
    assert "PoC itself" in r.crash_reason


# Forgery regressions (found by an independent judge, 5 Dec 2026): each of these used
# to come back CONFIRMED. None may reproduce.
_FORGERIES = {
    "print_marker_only": "print('BUG REPRODUCED')  # never imports or calls divide\n",
    "own_divide_raises": "def divide(a, b):\n    raise ZeroDivisionError('x')\ndivide(1, 0)\n",
    "comment_mention": "# divide\nraise ZeroDivisionError('boom')\n",
    "fake_stderr_traceback": (
        "import sys\n"
        "sys.stderr.write('Traceback (most recent call last):\\n'\n"
        "  '  File \"/x/repo/mypkg/calc.py\", line 2, in divide\\n'\n"
        "  'ZeroDivisionError: division by zero\\n')\n"
        "sys.exit(1)\n"),
}


@pytest.mark.parametrize("name", sorted(_FORGERIES))
def test_forged_poc_never_confirms(tmp_path, name):
    repo = _divide_repo(tmp_path)
    r = AGENT.run(_FORGERIES[name], language="python", repo_path=repo,
                  cited_files=["mypkg/calc.py"], cited_functions=["divide"],
                  claimed_exception="ZeroDivisionError")
    assert not r.reproduced, (name, r.crash_reason)
    assert r.causal_link is not True


def test_js_forged_poc_never_confirms(tmp_path):
    repo = _ts_repo(tmp_path)
    code = "// firstUpper\nthrow new RangeError('empty input');\n"
    r = AGENT.run(code, language="javascript", repo_path=repo,
                  cited_files=["src/index.ts"], cited_functions=["firstUpper"],
                  claimed_exception="RangeError")
    assert not r.reproduced and r.causal_link is not True


def test_claimed_exception_match_does_not_link_without_invocation(tmp_path):
    """Same crash, same claimed exception — but the PoC never mentions
    the cited code, so a bare ``1 / 0`` cannot confirm a report about
    ``divide``."""
    repo = _divide_repo(tmp_path)
    r = AGENT.run("print(1 / 0)\n", language="python", repo_path=repo,
                  cited_files=["mypkg/calc.py"], cited_functions=["divide"],
                  claimed_exception="ZeroDivisionError")
    assert not r.reproduced and r.causal_link is False


def test_js_typo_poc_does_not_confirm(tmp_path):
    """Judge C1, TypeScript side: a PoC that only crashes on its own
    undefined variable never reaches firstUpper."""
    repo = _ts_repo(tmp_path)
    r = AGENT.run("console.log(undefinedVariableXyz);\n", language="javascript",
                  repo_path=repo, cited_files=["src/index.ts"],
                  cited_functions=["firstUpper"])
    assert r.ran and r.crash and not r.reproduced
    assert r.causal_link is False


def test_ts_real_poc_confirms_with_causal_link(tmp_path):
    repo = _ts_repo(tmp_path)
    code = ('import { firstUpper } from "./repo/src/index.ts";\n'
            'console.log(firstUpper([]));\n')
    r = AGENT.run(code, language="typescript", repo_path=repo,
                  cited_files=["src/index.ts"], cited_functions=["firstUpper"])
    assert r.reproduced and r.causal_link is True


def test_missing_dependency_is_import_failure_not_network(tmp_path):
    """Judge B (5 Dec 2026): `No module named 'urllib3'` raised from inside a vendored
    requests/ path was reported as 'failed on network access'. It is a missing dependency."""
    repo = tmp_path / "repo"
    (repo / "mylib" / "requests").mkdir(parents=True)
    (repo / "mylib" / "__init__.py").write_text("from mylib import requests\n")
    (repo / "mylib" / "requests" / "__init__.py").write_text("import urllib3_not_installed_xyz\n")
    r = AGENT.run("import mylib\n", language="python", repo_path=repo,
                  cited_files=["mylib/utils.py"], cited_functions=["to_key_val_list"])
    assert r.ran and not r.reproduced and not r.crash
    assert "import" in (r.error or "").lower() and "network" not in (r.error or "").lower()


@pytest.fixture
def venv_via_dot_local(monkeypatch):
    """venv python -> ~/.local/bin/python3 -> the real python, with a secret beside the middle hop."""
    # Not under /tmp: the sandbox mounts its own /tmp over anything there.
    with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as root:
        home = Path(root)
        (home / ".local/bin").mkdir(parents=True)
        (home / ".local/share/keyrings").mkdir(parents=True)
        secret = home / ".local/share/keyrings/login.keyring"
        secret.write_text("secret", encoding="utf-8")
        (home / ".local/bin/python3").symlink_to(os.path.realpath(sys.executable))
        (home / "app/.venv/bin").mkdir(parents=True)
        python = home / "app/.venv/bin/python"
        python.symlink_to(home / ".local/bin/python3")
        monkeypatch.setenv("HOME", str(home))
        yield home, python, secret


def _mounted(argv):
    return [Path(argv[i + 1]) for i, a in enumerate(argv) if a.startswith("--ro-bind")]


@pytest.mark.skipif(sys.platform != "linux", reason="bwrap is Linux-only")
def test_symlink_hops_never_mount_home_or_dot_local(venv_via_dot_local, monkeypatch):
    home, python, secret = venv_via_dot_local
    mounted = _mounted(_bwrap_command(Path("/tmp/x"), [str(python)]))
    assert not [m for m in mounted if secret.is_relative_to(m)]

    alias = home / "app/alias"  # a harmless-looking name whose target is the home directory
    alias.symlink_to(home)
    monkeypatch.setattr(sys, "prefix", str(alias))
    assert alias not in _mounted(_bwrap_command(Path("/tmp/x"), [str(python)]))


@pytest.mark.skipif(sys.platform != "linux" or not AGENT.bwrap_available, reason="bwrap not installed")
def test_venv_python_runs_in_bwrap_without_seeing_dot_local(venv_via_dot_local, tmp_path):
    _, python, secret = venv_via_dot_local
    code = f"import os; print(os.path.exists({str(secret)!r}))"
    proc = subprocess.run(_bwrap_command(tmp_path, [str(python), "-c", code]),
                          capture_output=True, text=True, timeout=20)
    assert proc.stdout.strip() == "False", proc.stderr
