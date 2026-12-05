"""Remote MCP endpoint (POST /mcp): protocol shape, tool calls, guards, and no private-network fetch."""
import json

import pytest
from fastapi.testclient import TestClient

import app as broker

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
    assert "tools" in res["capabilities"] and res["serverInfo"]["name"] == "slopgate"


def test_initialize_unknown_version_falls_back_to_latest():
    assert rpc("initialize", {"protocolVersion": "1999-01-01"}).json()["result"]["protocolVersion"] == "2025-06-18"


def test_notification_gets_202_and_no_body():
    r = rpc("notifications/initialized", id_=None)
    assert r.status_code == 202 and r.content == b""


def test_tools_list_names_and_schemas():
    tools = rpc("tools/list").json()["result"]["tools"]
    assert [t["name"] for t in tools] == ["verify_report", "diagnose_slop", "rebuild_page"]
    assert all(t["inputSchema"]["type"] == "object" for t in tools)
    verify = tools[0]
    assert verify["annotations"]["readOnlyHint"] is False  # it stores the report
    assert "stored and readable by anyone" in verify["description"]


def test_ping():
    assert rpc("ping").json()["result"] == {}


def test_unknown_method_and_tool():
    assert rpc("resources/list").json()["error"]["code"] == -32601
    assert rpc("tools/call", {"name": "rm_rf", "arguments": {}}).json()["error"]["code"] == -32602


def test_diagnose_html_through_mcp():
    r = rpc("tools/call", {"name": "diagnose_slop", "arguments": {
        "html": "<html><body><h1>Trusted by 10,000+ teams</h1><p>Unlock the power of AI.</p></body></html>"}})
    res = r.json()["result"]
    assert res["isError"] is False
    data = json.loads(res["content"][0]["text"])
    assert "slop_score" in data


def test_rebuild_html_through_mcp_returns_html():
    r = rpc("tools/call", {"name": "rebuild_page", "arguments": {
        "html": "<html><body><h1>Ledgerly matches bank lines to invoices</h1><p>Trusted by 10,000+ businesses.</p></body></html>"}})
    res = r.json()["result"]
    assert res["isError"] is False and "<html" in res["content"][0]["text"]


def test_bad_arguments_are_a_tool_error_not_a_crash():
    res = rpc("tools/call", {"name": "verify_report", "arguments": {"report_text": ""}}).json()["result"]
    assert res["isError"] is True and "invalid arguments" in res["content"][0]["text"]


def test_missing_input_is_a_tool_error():
    res = rpc("tools/call", {"name": "diagnose_slop", "arguments": {}}).json()["result"]
    assert res["isError"] is True and "supply url or html" in res["content"][0]["text"]


def test_private_url_is_refused_on_public_host(monkeypatch):
    monkeypatch.setenv("SLOPGATE_PUBLIC", "1")
    res = rpc("tools/call", {"name": "rebuild_page", "arguments": {"url": "http://127.0.0.1:8000/"}}).json()["result"]
    text = res["content"][0]["text"].lower()
    assert res["isError"] is True and "could not fetch" not in text  # refused by the guard, not a failed connect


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
