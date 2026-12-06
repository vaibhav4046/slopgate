"""Remote MCP over plain HTTP (the "Streamable HTTP" transport, stateless).

One POST endpoint takes JSON-RPC 2.0 messages and answers with JSON. That is enough for
Claude (custom connector), ChatGPT (connector), Cursor, VS Code, Claude Code and any client
that speaks MCP over HTTP: they paste or install one URL and get the tools.

Only tools that are safe on a public host are offered: they call the same guarded code as the
REST routes (SSRF guard, size limits, rate limit). Nothing here touches the local disk or runs
a shell. The module is transport only: `app.py` supplies the tools and rate limiting.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable
from pydantic import ValidationError

LATEST_PROTOCOL = "2025-06-18"
SUPPORTED_PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
SERVER_INFO = {"name": "polira", "title": "Polira", "version": "0.1.0"}
INSTRUCTIONS = (
    "Polira is the accessibility harness for AI coding agents: it gives you art direction, real photos and a check "
    "loop so the pages you build look made for their product and pass WCAG 2.2 AA, then reads the page back as a "
    "screen-reader user would hear it (hear_page, an approximation, not a real screen reader). "
    "Before building or redesigning a page, call design_brief: it returns one art direction with a genome_id. "
    "Build from it, use find_images for its photo queries, then call check_site with the html and the "
    "genome_id; apply exactly the surgical delta it returns and check again, stopping when clean or "
    "after 3 passes. Show the user the page, ask for 1-5 stars and send them with rate_design. "
    "Other tools: use fix_site when the user shares a website address or pasted page and wants it fixed, "
    "redesigned or made production quality: it returns a link to the rebuilt page. Give the user "
    "that link and ask them the questions it lists; only they can supply those answers, so never "
    "make them up. Call it again with variation=1, 2, 3 for a different design, or pass the "
    "style code from an earlier result to give another site the same look. "
    "Use fix_writing when the user wants text rewritten so people can read it: plainer words, "
    "shorter sentences, no buzzwords; it never adds facts. "
    "Use check_site on a page you just wrote or changed: it lists what is wrong and how to fix "
    "each item; fix your own code and check again. "
    "Then call hear_page to hear the page as a screen-reader user would (an approximation, not a real "
    "screen reader) and fix every line it marks with '!'. "
    "Use verify_report when someone pastes a bug report and wants to know if it is real; report "
    "the verdict exactly as returned and never invent one. verify_report on this public host stores "
    "the report and verdict where anyone can read them, so do not send private reports."
)
MAX_RESULT_CHARS = 24_000

# JSON-RPC error codes
PARSE_ERROR, INVALID_REQUEST, METHOD_NOT_FOUND, INVALID_PARAMS = -32700, -32600, -32601, -32602


class ToolFailure(Exception):
    """A tool ran and refused or failed; the client sees isError=true with this message."""


@dataclass(frozen=True)
class Tool:
    name: str
    title: str
    description: str
    input_schema: dict
    run: Callable[[dict], Any]
    read_only: bool = True
    annotations: dict = field(default_factory=dict)

    def listing(self) -> dict:
        return {"name": self.name, "title": self.title, "description": self.description,
                "inputSchema": self.input_schema,
                "annotations": {"readOnlyHint": self.read_only, "openWorldHint": True,
                                "destructiveHint": False, **self.annotations}}


def _text_result(value: Any, is_error: bool = False) -> dict:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    if len(text) > MAX_RESULT_CHARS:
        text = text[:MAX_RESULT_CHARS] + f"\n...[truncated at {MAX_RESULT_CHARS} characters]"
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def _error(msg_id: Any, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


def _ok(msg_id: Any, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def handle_message(message: Any, tools: dict[str, Tool]) -> dict | None:
    """Answer one JSON-RPC message. None means 'notification, nothing to send back' (HTTP 202)."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
        return _error(message.get("id") if isinstance(message, dict) else None, INVALID_REQUEST, "not a JSON-RPC 2.0 request")
    method, msg_id = message["method"], message.get("id")
    params = message.get("params") if isinstance(message.get("params"), dict) else {}
    if "id" not in message:  # a notification (e.g. notifications/initialized): no reply
        return None
    if method == "initialize":
        asked = params.get("protocolVersion")
        return _ok(msg_id, {"protocolVersion": asked if asked in SUPPORTED_PROTOCOLS else LATEST_PROTOCOL,
                            "capabilities": {"tools": {"listChanged": False}},
                            "serverInfo": SERVER_INFO, "instructions": INSTRUCTIONS})
    if method == "ping":
        return _ok(msg_id, {})
    if method == "tools/list":
        return _ok(msg_id, {"tools": [t.listing() for t in tools.values()]})
    if method == "tools/call":
        tool = tools.get(params.get("name")) if isinstance(params.get("name"), str) else None
        if tool is None:
            return _error(msg_id, INVALID_PARAMS, f"unknown tool: {params.get('name')!r}")
        arguments = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        try:
            return _ok(msg_id, _text_result(tool.run(arguments)))
        except ToolFailure as exc:
            return _ok(msg_id, _text_result(str(exc), is_error=True))
        except ValidationError as exc:  # a wrong-typed or out-of-range argument is the caller's error, not ours
            first = exc.errors()[0]
            where = ".".join(str(x) for x in first["loc"]) or "arguments"
            return _ok(msg_id, _text_result(f"invalid arguments: {where}: {first['msg']}", is_error=True))
    return _error(msg_id, METHOD_NOT_FOUND, f"method not found: {method}")
