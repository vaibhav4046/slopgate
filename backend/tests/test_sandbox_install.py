"""Dependency install inside the Vercel Sandbox: policy order, bounds, own-name guard.

The real sandbox needs network and a token, so these drive `run_in_vercel_sandbox` against a
scripted fake of the SDK. What they pin down is the part that must never regress: the PoC
only ever runs under deny-all, PyPI-only is opened for one wheel at a time and always re-locked
(fail closed), the repo's own packages are never fetched from PyPI, and the loop is bounded.
"""
import sys
import types
from pathlib import Path

import pytest

from slopgate import sandbox_vercel as sv

MISSING = "Traceback (most recent call last):\nModuleNotFoundError: No module named '{}'\n"


class _Done:
    def __init__(self, rc=0, out="", err=""):
        self.returncode, self.stdout, self.stderr = rc, out.encode(), err.encode()


class _Policy:
    def __init__(self, mode, hosts=()):
        self.mode, self.hosts = mode, tuple(sorted(hosts))

    @classmethod
    def deny_all(cls):
        return cls("deny")

    @classmethod
    def custom(cls, allow):
        return cls("custom", allow.keys())


class _Fs:
    def mkdir(self, *_a):
        pass

    def write_bytes(self, *_a):
        pass


class FakeBox:
    """poc_script: stderr of each successive PoC run (rc=1 unless it is empty)."""

    def __init__(self, poc_script, pip_rc=0, fail_lock=False):
        self.poc_script, self.pip_rc, self.fail_lock = list(poc_script), pip_rc, fail_lock
        self.policy_log, self.poc_envs, self.pip_targets = [], [], []
        self.fs = _Fs()
        self.current = "deny"

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False

    def update(self, network_policy):
        if self.fail_lock and network_policy.mode == "deny" and self.policy_log:
            raise RuntimeError("cannot apply policy")
        self.current = network_policy.mode
        self.policy_log.append((network_policy.mode, network_policy.hosts))

    def run_command(self, cmd, args, cwd=None, env=None, capture_output=True):
        if cmd == "tar":
            return _Done()
        if "pip" in args:
            self.pip_targets.append(args[-1])
            return _Done(self.pip_rc, err="" if self.pip_rc == 0 else "ERROR: no matching wheel")
        assert self.current == "deny", "PoC must never run with the network open"
        self.poc_envs.append(env or {})
        err = self.poc_script.pop(0) if self.poc_script else ""
        return _Done(1 if err else 0, err=err)


@pytest.fixture
def run(monkeypatch, tmp_path):
    (tmp_path / "repo" / "mypkg").mkdir(parents=True)
    (tmp_path / "poc.py").write_text("import mypkg")

    def go(box, argv=("python3", "poc.py")):
        sandbox = types.ModuleType("vercel.sandbox")
        sandbox.NetworkPolicy = _Policy
        sync = types.ModuleType("vercel.sandbox.sync")
        sync.create_sandbox = lambda **_k: box
        sandbox.sync = sync
        monkeypatch.setitem(sys.modules, "vercel", types.ModuleType("vercel"))
        monkeypatch.setitem(sys.modules, "vercel.sandbox", sandbox)
        monkeypatch.setitem(sys.modules, "vercel.sandbox.sync", sync)
        return sv.run_in_vercel_sandbox(Path(tmp_path), list(argv),
                                        {"PYTHONPATH": "/tmp/slopgate-poc/repo"}, 5)
    return go


def test_missing_third_party_module_is_installed_then_rerun_under_deny_all(run):
    box = FakeBox([MISSING.format("urllib3"), ""])
    res = run(box)
    assert res.installed == ("urllib3",) and res.exit_code == 0
    # opened to PyPI only, for the install only, then locked again before the re-run
    assert box.policy_log == [("custom", ("files.pythonhosted.org", "pypi.org")), ("deny", ())]
    assert sv.DEPS_DIR in box.poc_envs[-1]["PYTHONPATH"]
    assert box.poc_envs[-1]["PYTHONPATH"].startswith("/tmp/slopgate-poc/repo")  # repo wins


def test_import_name_is_mapped_to_distribution_name(run):
    box = FakeBox([MISSING.format("yaml"), ""])
    assert run(box).installed == ("PyYAML",)


def test_repo_own_package_is_never_fetched_from_pypi(run):
    box = FakeBox([MISSING.format("mypkg")])
    res = run(box)
    assert res.installed == () and box.pip_targets == [] and box.policy_log == []


def test_install_failure_is_reported_and_poc_not_rerun(run):
    box = FakeBox([MISSING.format("nosuchpkg")], pip_rc=1)
    res = run(box)
    assert res.installed == () and "could not install nosuchpkg" in (res.install_error or "")
    assert box.policy_log[-1][0] == "deny" and len(box.poc_envs) == 1


def test_install_count_is_bounded(run):
    box = FakeBox([MISSING.format(f"dep{i}") for i in range(20)])
    res = run(box)
    assert len(res.installed) == sv.MAX_INSTALLS


def test_same_module_is_not_installed_twice(run):
    box = FakeBox([MISSING.format("urllib3")] * 4)
    assert run(box).installed == ("urllib3",)


def test_javascript_never_installs(run):
    box = FakeBox([MISSING.format("left_pad")])
    res = run(box, argv=("node", "poc.mjs"))
    assert res.installed == () and box.policy_log == []


def test_failure_to_relock_fails_closed(run):
    box = FakeBox([MISSING.format("urllib3"), ""], fail_lock=True)
    with pytest.raises(RuntimeError):
        run(box)
    assert len(box.poc_envs) == 1  # the PoC never ran again with an unknown policy


def test_clean_run_never_opens_the_network(run):
    box = FakeBox([""])
    res = run(box)
    assert res.installed == () and box.policy_log == []
