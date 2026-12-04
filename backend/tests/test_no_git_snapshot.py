"""Hosts without git (e.g. a Vercel Function) fetch a GitHub snapshot instead.

Needs network to github.com, so it only runs with SLOPAGATE_RUN_REAL_REPO=1
(or SLOPGATE_RUN_REAL_REPO=1), like the other real-repo tests.
"""
import shutil

import pytest

from slopgate import evidence
from slopgate.config import env

pytestmark = pytest.mark.skipif(env("RUN_REAL_REPO") != "1",
                                reason="needs network (set SLOPGATE_RUN_REAL_REPO=1)")
REPO = "https://github.com/vaibhav4046/slopgate"
REAL_COMMIT = "ef2e6f1"  # plugin packaging commit, on main
FAKE_COMMIT = "deadbeefdeadbeefdeadbeefdeadbeefdeadbeef"


@pytest.fixture
def no_git(monkeypatch):
    real_which = shutil.which
    monkeypatch.setattr(evidence.shutil, "which",
                        lambda name, *a, **k: None if name == "git" else real_which(name, *a, **k))
    evidence._CACHE.clear()


def test_snapshot_at_real_commit(no_git):
    checkout, err = evidence.acquire_repo(REPO, REAL_COMMIT)
    assert err is None
    assert (checkout / "backend" / "slopgate" / "judge.py").is_file()
    assert evidence.repo_has_commit(checkout, REAL_COMMIT) is True


def test_fake_commit_is_reported_missing_not_an_error(no_git):
    checkout, err = evidence.acquire_repo(REPO, FAKE_COMMIT)
    assert err is None
    assert evidence.repo_has_commit(checkout, FAKE_COMMIT) is False
