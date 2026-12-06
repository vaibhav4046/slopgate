"""Remote MCP endpoint (POST /mcp): protocol shape, tool calls, guards, and no private-network fetch."""
import re
import sys
import types

import pytest
from fastapi.testclient import TestClient

import app as broker
from slopgate.mcp_http import MAX_RESULT_CHARS
from slopgate.store import BuildStore, FeedbackStore

client = TestClient(broker.app)


def rpc(method, params=None, id_=1):
    body = {"jsonrpc": "2.0", "method": method}
    if id_ is not None:
        body["id"] = id_
    if params is not None:
        body["params"] = params
    return client.post("/mcp", json=body)


def test_initialize_echoes_supported_version_and_declares_tools():
    r = rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                           "clientInfo": {"name": "t", "version": "1"}})
    res = r.json()["result"]
    assert res["protocolVersion"] == "2025-03-26"
    assert "tools" in res["capabilities"] and res["serverInfo"]["name"] == "polira"


def test_initialize_unknown_version_falls_back_to_latest():
    assert rpc("initialize", {"protocolVersion": "1999-01-01"}).json()["result"]["protocolVersion"] == "2025-06-18"


def test_notification_gets_202_and_no_body():
    r = rpc("notifications/initialized", id_=None)
    assert r.status_code == 202 and r.content == b""


def test_tools_list_names_and_schemas():
    tools = rpc("tools/list").json()["result"]["tools"]
    assert [t["name"] for t in tools] == ["design_brief", "find_images", "check_site", "hear_page", "rate_design",
                                         "fix_site", "fix_writing", "verify_report"]
    assert all(t["inputSchema"]["type"] == "object" for t in tools)
    brief_t, images_t, check_t, _hear_t, rate_t, fix_t, write_t, verify = tools
    assert brief_t["inputSchema"]["required"] == ["product"] and images_t["annotations"]["readOnlyHint"] is True
    assert rate_t["inputSchema"]["required"] == ["genome_id", "stars"] and rate_t["annotations"]["readOnlyHint"] is False
    assert check_t["inputSchema"]["properties"]["genome_id"]["type"] == "string"
    assert write_t["annotations"]["readOnlyHint"] is True and write_t["inputSchema"]["required"] == ["text"]
    assert "never adds facts" in write_t["description"] and "plainer words" in write_t["description"]
    assert fix_t["inputSchema"]["properties"]["style"]["type"] == "string"
    assert fix_t["annotations"]["readOnlyHint"] is False  # it stores a page
    assert check_t["annotations"]["readOnlyHint"] is True
    assert "shares a website address" in fix_t["description"]
    assert fix_t["inputSchema"]["properties"]["variation"]["type"] == "integer"
    assert verify["annotations"]["readOnlyHint"] is False  # it stores the report
    assert "stored and readable by anyone" in verify["description"]


def test_instructions_name_the_new_tools_and_no_old_ones():
    text = rpc("initialize", {"protocolVersion": "2025-06-18"}).json()["result"]["instructions"]
    assert all(name in text for name in ("fix_site", "check_site", "fix_writing", "verify_report"))
    assert "diagnose_slop" not in text and "rebuild_page" not in text


def test_ping():
    assert rpc("ping").json()["result"] == {}


def test_unknown_method_and_tool():
    assert rpc("resources/list").json()["error"]["code"] == -32601
    assert rpc("tools/call", {"name": "rm_rf", "arguments": {}}).json()["error"]["code"] == -32602


PAGE = "<html><body><h1>Ledgerly matches bank lines to invoices</h1><p>Trusted by 10,000+ businesses.</p></body></html>"


def fake_result(**over):
    return {"name": "Ledgerly", "html": "<html>SECRET-PAGE-BODY</html>", "assets": {"logo.svg": "<svg/>"},
            "direction": {"key": "swiss", "label": "Swiss grid", "mood": "calm and exact"},
            "removed": [{"text": f"claim {i}", "reason": "unsourced number"} for i in range(12)],
            "needs_human": ["No product screenshot: add one real screenshot."], "fixed": ["lang set"],
            "before": {"slop_score": 61, "markers": []}, "after": {"slop_score": 3, "markers": []},
            "variation": 0,
            "design": {"before": {"score": 40, "failed": [
                {"id": "contrast", "message": "Body text is too pale", "fix": "Use #222 on white"}]},
                "after": {"score": 92, "failed": []}, "rules_total": 25}, **over}


@pytest.fixture()
def engine(monkeypatch):
    calls = []

    def fake(html, source_url=None, *, direction_key=None, variation=0, weights=None):
        calls.append({"variation": variation, "weights": weights})
        return fake_result(variation=variation)

    monkeypatch.setattr(broker, "rebuild_html", fake)
    monkeypatch.setattr(broker, "_builds", BuildStore())
    monkeypatch.setattr(broker, "_feedback", FeedbackStore())
    return calls


def call(name, **arguments):
    return rpc("tools/call", {"name": name, "arguments": arguments}).json()["result"]


def test_fix_site_returns_compact_text_with_link_and_instruction(engine):
    res = call("fix_site", html=PAGE, variation=2)
    text = res["content"][0]["text"]
    assert res["isError"] is False and engine == [{"variation": 2, "weights": None}]
    assert 'Rebuilt "Ledgerly"' in text and "Swiss grid" in text and "calm and exact" in text
    assert "Design score: 40 -> 92" in text and "Slop score: 61 -> 3" in text
    preview = re.search(r"preview_url: (http://testserver/p/[0-9a-f]{12})", text).group(1)
    assert "...and 4 more" in text and text.count('"claim ') == 8  # at most 8 removed lines
    assert "No product screenshot" in text and "Ask the user" in text
    assert text.splitlines()[-1] == ("Give the user preview_url; ask them the needs_human questions; "
                                     "re-run with variation=N to get a different direction.")
    assert client.get(preview.replace("http://testserver", "")).status_code == 200  # the link works


def test_fix_site_does_not_leak_the_page_or_internals(engine):
    text = call("fix_site", html=PAGE)["content"][0]["text"]
    assert "SECRET-PAGE-BODY" not in text and "logo.svg" not in text and "<html" not in text
    assert "Traceback" not in text and "weights" not in text


def test_fix_site_result_stays_under_the_cap(engine, monkeypatch):
    monkeypatch.setattr(broker, "rebuild_html", lambda *a, **k: fake_result(
        needs_human=["q" * 5000] * 500, removed=[{"text": "t" * 5000, "reason": "r" * 5000}] * 500))
    text = call("fix_site", html=PAGE)["content"][0]["text"]
    assert len(text) < MAX_RESULT_CHARS and "truncated" not in text


def test_fix_site_errors(engine):
    assert "supply url or html" in call("fix_site")["content"][0]["text"]
    bad = call("fix_site", html=PAGE, variation=-3)
    assert bad["isError"] is True and "invalid arguments" in bad["content"][0]["text"]
    assert engine == []


def test_fix_site_engine_crash_is_a_tool_error_without_internals(engine, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("secret engine detail")
    monkeypatch.setattr(broker, "rebuild_html", boom)
    res = call("fix_site", html=PAGE)
    assert res["isError"] is True and "internal error" in res["content"][0]["text"]
    assert "secret engine detail" not in res["content"][0]["text"]


FAKE_DESIGN = {"score": 40, "failed": [{"id": "contrast", "message": "Body text is too pale",
                                         "fix": "Use #222 on white"}], "rules_total": 25}


def test_check_site_uses_the_lint_entry_point_when_the_engine_has_one(engine, monkeypatch):
    seen = []
    monkeypatch.setattr("slopgate.design.lint.lint_html", lambda html: seen.append(html) or FAKE_DESIGN, raising=False)
    res = call("check_site", html=PAGE)
    text = res["content"][0]["text"]
    assert res["isError"] is False and seen == [PAGE] and engine == []  # no render needed
    assert "Slop score:" in text and "Design score: 40" in text
    assert "Body text is too pale -> fix: Use #222 on white" in text
    assert "-> fix:" in text and "check_site again" in text  # slop findings carry fixes too
    assert "SECRET-PAGE-BODY" not in text and "<html" not in text


def test_check_site_falls_back_to_the_rebuild_when_there_is_no_lint_entry_point(engine, monkeypatch):
    monkeypatch.delattr("slopgate.design.lint.lint_html", raising=False)
    text = call("check_site", html=PAGE)["content"][0]["text"]
    assert "Design score: 40" in text and "Body text is too pale -> fix: Use #222 on white" in text
    assert len(engine) == 1  # the fallback rebuilt once to read its "before" lint


def test_check_site_clean_page(engine, monkeypatch):
    monkeypatch.setattr(broker, "diagnose_html", lambda *a, **k: {"slop_score": 0, "band": "clean", "findings": []})
    monkeypatch.setattr("slopgate.design.lint.lint_html", lambda html: {"score": 100, "failed": []}, raising=False)
    assert "Nothing to fix." in call("check_site", html=PAGE)["content"][0]["text"]


def test_check_site_missing_input_is_a_tool_error(engine):
    res = call("check_site")
    assert res["isError"] is True and "supply url or html" in res["content"][0]["text"]


def test_fix_site_text_carries_the_style_code_and_before_link(engine):
    text = call("fix_site", html=PAGE)["content"][0]["text"]
    code = re.search(r"Reuse style=([0-9a-f]{8}) on your next site to keep this look\.", text).group(1)
    before = re.search(r"before_url: (http://testserver/p/[0-9a-f]{12}/before)", text).group(1)
    assert client.get(before.replace("http://testserver", "")).status_code == 200
    assert text.splitlines()[-1].startswith("Give the user preview_url")  # the instruction stays last
    assert code in text


def test_fix_site_reuses_a_style_code(engine):
    first = call("fix_site", html=PAGE, variation=2)["content"][0]["text"]
    code = re.search(r"style=([0-9a-f]{8})", first).group(1)
    second = call("fix_site", html=PAGE, style=code)
    assert second["isError"] is False and f"style={code}" in second["content"][0]["text"]
    assert engine[-1]["variation"] == 2  # the style's variation, not the default


def test_fix_site_unknown_or_malformed_style_is_a_tool_error(engine):
    unknown = call("fix_site", html=PAGE, style="deadbeef")
    assert unknown["isError"] is True and "unknown style" in unknown["content"][0]["text"]
    bad = call("fix_site", html=PAGE, style="nope")
    assert bad["isError"] is True and "invalid arguments" in bad["content"][0]["text"]
    assert engine == []


def install_humanize(monkeypatch, fn):
    module = types.ModuleType("slopgate.humanize")
    module.humanize = fn
    monkeypatch.setitem(sys.modules, "slopgate.humanize", module)


def test_fix_writing_returns_text_numbered_changes_and_readability(monkeypatch):
    install_humanize(monkeypatch, lambda text: {
        "text": "We help you save time.",
        "changes": [{"before": "leverage synergies", "after": "work together", "reason": "buzzword"},
                    "Split one long sentence in two"],
        "readability": {"before": {"grade": 14.2}, "after": {"grade": 6.1}}})
    res = call("fix_writing", text="We leverage synergies to enable time savings.")
    text = res["content"][0]["text"]
    assert res["isError"] is False
    lines = text.splitlines()
    assert lines[0] == "Readability: before grade 14.2 -> after grade 6.1."
    assert "Rewritten text:" in lines and "We help you save time." in lines
    assert 'Changes (2):' in lines
    assert '1. "leverage synergies" -> "work together" (buzzword)' in lines
    assert "2. Split one long sentence in two" in lines


def test_fix_writing_caps_the_change_list_and_the_result(monkeypatch):
    install_humanize(monkeypatch, lambda text: {"text": text, "changes": [f"change {i}" for i in range(500)]})
    text = call("fix_writing", text="hello there")["content"][0]["text"]
    assert text.count("\nchange ") == 0 and "20. change 19" in text and "21. change 20" not in text
    assert "...and 480 more" in text and len(text) < MAX_RESULT_CHARS


def test_fix_writing_without_changes_says_so(monkeypatch):
    install_humanize(monkeypatch, lambda text: {"text": text})
    assert "No changes were needed." in call("fix_writing", text="Short and plain.")["content"][0]["text"]


def test_fix_writing_errors(monkeypatch):
    install_humanize(monkeypatch, lambda text: {"text": text})
    empty = call("fix_writing", text="")
    assert empty["isError"] is True and "invalid arguments" in empty["content"][0]["text"]
    assert call("fix_writing")["isError"] is True
    too_long = call("fix_writing", text="a" * 20_001)
    assert too_long["isError"] is True and "invalid arguments" in too_long["content"][0]["text"]
    monkeypatch.setitem(sys.modules, "slopgate.humanize", None)  # the module is not installed
    missing = call("fix_writing", text="hello")
    assert missing["isError"] is True and "not available" in missing["content"][0]["text"]


def test_fix_writing_module_crash_is_a_tool_error_without_internals(monkeypatch):
    def boom(text):
        raise RuntimeError("secret humanize detail")
    install_humanize(monkeypatch, boom)
    res = call("fix_writing", text="hello")
    assert res["isError"] is True and "internal error" in res["content"][0]["text"]
    assert "secret humanize detail" not in res["content"][0]["text"]


def test_retired_tool_names_are_unknown():
    for name in ("diagnose_slop", "rebuild_page"):
        assert rpc("tools/call", {"name": name, "arguments": {}}).json()["error"]["code"] == -32602


def test_bad_arguments_are_a_tool_error_not_a_crash():
    res = rpc("tools/call", {"name": "verify_report", "arguments": {"report_text": ""}}).json()["result"]
    assert res["isError"] is True and "invalid arguments" in res["content"][0]["text"]


def test_private_url_is_refused_on_public_host(monkeypatch):
    monkeypatch.setenv("SLOPGATE_PUBLIC", "1")
    for tool in ("fix_site", "check_site"):
        res = call(tool, url="http://127.0.0.1:8000/")
        text = res["content"][0]["text"].lower()
        assert res["isError"] is True and "non-public" in text and "could not fetch" not in text  # guard, not a failed connect


def test_parse_error_and_invalid_request():
    r = client.post("/mcp", content=b"{not json", headers={"content-type": "application/json"})
    assert r.status_code == 400 and r.json()["error"]["code"] == -32700
    assert client.post("/mcp", json={"hello": "world"}).json()["error"]["code"] == -32600


def test_get_is_405_with_allow_post():
    r = client.get("/mcp")
    assert r.status_code == 405 and r.headers["allow"] == "POST"


def test_oversized_body_rejected():
    r = client.post("/mcp", content=b"x" * (broker.MAX_MCP_BODY_BYTES + 1))
    assert r.status_code == 413


@pytest.mark.parametrize("payload", [[], [{"jsonrpc": "2.0", "method": "notifications/initialized"}]])
def test_batch_of_notifications_is_202(payload):
    assert client.post("/mcp", json=payload).status_code == 202


def test_unexpected_exception_is_a_tool_error_not_http_500(monkeypatch):
    def boom(*_a, **_k):
        raise PermissionError("disk")
    monkeypatch.setattr(broker, "create_report", boom)
    r = rpc("tools/call", {"name": "verify_report", "arguments": {"report_text": "x", "repo_url": "https://github.com/a/b"}})
    assert r.status_code == 200
    res = r.json()["result"]
    assert res["isError"] is True and "internal error" in res["content"][0]["text"]
    assert "disk" not in res["content"][0]["text"]  # internals are not echoed


def test_a_wrong_typed_argument_is_a_tool_error_not_an_internal_error():
    res = call("design_brief", product="a bakery", genome_id=12345)
    assert res["isError"] is True and "invalid arguments" in res["content"][0]["text"]


def test_check_site_wrong_typed_genome_id_is_a_tool_error_not_an_internal_error():
    res = call("check_site", html=PAGE, genome_id=42)
    text = res["content"][0]["text"]
    assert res["isError"] is True and "invalid arguments" in text and "internal error" not in text
