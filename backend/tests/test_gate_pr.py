"""PR integration: SARIF shape, markdown delta, exit policy, comment upsert (no network, no browser)."""
import json

import httpx
import pytest

from slopgate.gate import pr_comment
from slopgate.gate.report import MARKER, exit_code, to_markdown, to_sarif


def _rep(target, findings, overflow=None):
    n = lambda s: sum(1 for f in findings if f["severity"] == s)
    verdict = "FAIL" if n("error") else "PASS"
    return {"target": target, "verdict": verdict, "errors": n("error"), "warnings": n("warn"), "advisories": n("advisory"),
            "findings": findings, "overflow": overflow or {}, "not_checked": ["Taste."]}


def _f(rule, sev, msg="m", ev=None):
    return {"rule": rule, "source": "slopgate", "category": "layout", "severity": sev, "message": msg, "evidence": ev or []}


FAIL = _rep("http://x/", [_f("mobile-overflow", "error", "Page scrolls sideways."), _f("missing-favicon", "warn"), _f("pulsing-dot", "advisory")],
            overflow={390: True, 1440: False})
PASS = _rep("http://x/", [_f("pulsing-dot", "advisory")])


def test_sarif_levels_rules_and_anchor():
    s = to_sarif([FAIL], anchor="web/src/app/page.tsx")
    assert s["version"] == "2.1.0"
    run = s["runs"][0]
    assert [r["level"] for r in run["results"]] == ["error", "warning", "note"]
    assert {r["id"] for r in run["tool"]["driver"]["rules"]} == {"mobile-overflow", "missing-favicon", "pulsing-dot"}
    loc = run["results"][0]["locations"][0]["physicalLocation"]
    assert loc["artifactLocation"]["uri"] == "web/src/app/page.tsx" and loc["region"]["startLine"] == 1
    assert run["results"][0]["ruleIndex"] == 0
    json.dumps(s)  # serialisable


def test_sarif_without_anchor_points_at_target_and_fingerprints_are_stable():
    a, b = to_sarif([FAIL]), to_sarif([FAIL])
    assert a["runs"][0]["results"][0]["locations"][0]["physicalLocation"]["artifactLocation"]["uri"] == "http://x/"
    fp = lambda s: [r["partialFingerprints"]["slopgate/v1"] for r in s["runs"][0]["results"]]
    assert fp(a) == fp(b) and len(set(fp(a))) == 3


def test_markdown_has_marker_delta_and_overflow_width():
    md = to_markdown([PASS], baseline=[FAIL])
    assert md.startswith(MARKER) and "clear" in md
    assert "fixed: `missing-favicon`, `mobile-overflow`" in md
    md_bad = to_markdown([FAIL], baseline=[PASS])
    assert "blocking" in md_bad and "**new: `missing-favicon`, `mobile-overflow`**" in md_bad
    assert "390px" in md_bad and "1440" not in md_bad.split("Scrolls sideways")[1].split("\n")[0]


def test_markdown_escapes_table_pipes_and_caps_rows():
    many = _rep("http://x/", [_f(f"r{i}", "warn", "a|b") for i in range(60)])
    md = to_markdown([many])
    assert "a\\|b" in md and "20 more finding(s)" in md


@pytest.mark.parametrize("policy,expected", [("error", 1), ("warn", 1), ("never", 0)])
def test_exit_policy_on_errors(policy, expected):
    assert exit_code([FAIL], policy) == expected


def test_exit_policy_warnings_only():
    warn_only = _rep("http://x/", [_f("missing-favicon", "warn")])
    assert exit_code([warn_only], "error") == 0 and exit_code([warn_only], "warn") == 1 and exit_code([PASS], "warn") == 0


def test_baseline_loader_handles_bom_and_garbage(tmp_path):
    from slopgate.gate.__main__ import _load_baseline
    bom = tmp_path / "bom.json"
    bom.write_bytes(b"\xef\xbb\xbf" + json.dumps([PASS]).encode())
    assert _load_baseline(str(bom))[0]["target"] == "http://x/"
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    assert _load_baseline(str(bad)) is None
    assert _load_baseline(str(tmp_path / "missing.json")) is None


def _fake_github(existing):
    calls = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append((req.method, req.url.path))
        assert req.headers["authorization"] == "Bearer t0k"
        if req.method == "GET":
            return httpx.Response(200, json=existing)
        if req.method == "PATCH":
            return httpx.Response(200, json={"id": 7, "html_url": "u"})
        return httpx.Response(201, json={"id": 9, "html_url": "u"})
    return httpx.Client(base_url=pr_comment.API, transport=httpx.MockTransport(handler), headers={"Authorization": "Bearer t0k"}), calls


def test_comment_created_when_none_exists():
    c, calls = _fake_github([{"id": 1, "body": "unrelated"}])
    assert pr_comment.upsert(c, "o/r", 5, MARKER + "x")["action"] == "created"
    assert calls[-1] == ("POST", "/repos/o/r/issues/5/comments")


def test_comment_updated_in_place_when_marker_found():
    c, calls = _fake_github([{"id": 1, "body": "hi"}, {"id": 7, "body": MARKER + "old"}])
    res = pr_comment.upsert(c, "o/r", 5, MARKER + "new")
    assert res["action"] == "updated" and calls[-1] == ("PATCH", "/repos/o/r/issues/comments/7")


def test_comment_refuses_body_without_marker():
    c, _ = _fake_github([])
    with pytest.raises(ValueError):
        pr_comment.upsert(c, "o/r", 5, "no marker here")
