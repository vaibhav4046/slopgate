"""Shared fixtures for the SlopGate backend tests.

No network, no API keys. Demo repos are the real seeded git repos in
demo-repos/ (pinned commits recorded here).
"""
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

DEMO_ROOT = BACKEND.parent / "demo-repos"
PY_BUGGY = DEMO_ROOT / "py-buggy"
TS_BUGGY = DEMO_ROOT / "ts-buggy"
# Pinned commits for the seeded demo repos. The demo repos are plain
# trees tracked in THIS repo (not standalone git repos — that broke the
# commit check when they were converted from empty gitlinks to real
# files on 2 Dec 2026, and standalone nested repos would not survive a
# fresh clone). The pinned commit is therefore the SlopGate commit that
# introduced the demo trees, verified against the enclosing repo by
# evidence.repo_has_commit. Both trees were added in the same commit.
# Looked up from history, not hard-coded: a hard-coded SHA went stale when the
# public repo's history was squashed (3 Dec 2026) and every CONFIRMED test broke.
def _added_in(path: str) -> str:
    out = subprocess.run(["git", "-C", str(BACKEND.parent), "log", "--diff-filter=A", "--format=%H", "--", path],
                         capture_output=True, text=True, check=True).stdout.split()
    assert out, f"{path} is not committed; demo trees must be tracked in this repo"
    return out[-1]  # oldest commit that added it


PY_BUGGY_COMMIT = _added_in("demo-repos/py-buggy/py_buggy/calc.py")
TS_BUGGY_COMMIT = _added_in("demo-repos/ts-buggy/src/index.ts")
_DEMO_PINNED_COMMIT = PY_BUGGY_COMMIT


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True,
        check=True).stdout.strip()


@pytest.fixture(scope="session")
def py_buggy_commit():
    from slopgate.evidence import repo_has_commit
    assert repo_has_commit(PY_BUGGY, PY_BUGGY_COMMIT) is True
    return PY_BUGGY_COMMIT


@pytest.fixture(scope="session")
def ts_buggy_commit():
    from slopgate.evidence import repo_has_commit
    assert repo_has_commit(TS_BUGGY, TS_BUGGY_COMMIT) is True
    return TS_BUGGY_COMMIT


@pytest.fixture()
def sample_repo(tmp_path):
    """A small git repo with Python, TypeScript and C code."""
    repo = tmp_path / "sample"
    repo.mkdir()
    (repo / "src").mkdir()
    (repo / "src" / "calc.py").write_text(
        '"""Calculator. version 1.2.3"""\n\n\n'
        "def add(a, b):\n    return a + b\n\n\n"
        "def divide(a, b):\n    return a / b\n\n\n"
        "class Calculator:\n    def multiply(self, a, b):\n        return a * b\n\n\n"
        "async def fetch_rate():\n    return 1.0\n\n\n"
        "PI = 3.14159\n")
    (repo / "src" / "app.ts").write_text(
        "export function fetchUser(id: string) { return { id }; }\n"
        "export const handler = async (req: any) => req;\n"
        "export class Service { start() { return true; } }\n"
        "export interface Config { debug: boolean; }\n")
    (repo / "src" / "native.c").write_text(
        "int compute_total(int a, int b) {\n    return a + b;\n}\n"
        "static void helper(void) {}\n")
    (repo / "README.md").write_text("# Sample\n")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-qm", "init"], cwd=repo, check=True)
    commit = _git(repo, "rev-parse", "HEAD")
    return repo, commit


@pytest.fixture()
def plain_tree(tmp_path):
    """A source tree with no .git — file/symbol checks work, commit does not."""
    root = tmp_path / "plain"
    (root / "pkg").mkdir(parents=True)
    (root / "pkg" / "mod.py").write_text("def hello():\n    return 'hi'\n")
    return root
