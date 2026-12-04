"""Vercel Python Function entry: serves the FastAPI broker in backend/app.py.

Deployed as its own Vercel project from the repo root (see docs/DEPLOY.md).
vercel.json rewrites every path to this function as /api/index?__path=/<path>;
the function itself only sees /api/index, so the shim below restores the
original path before FastAPI routes the request.
"""
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlencode

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app import app as broker  # noqa: E402


async def app(scope, receive, send):
    if scope["type"] == "http":
        params = parse_qsl(scope.get("query_string", b"").decode(), keep_blank_values=True)
        path = next((v for k, v in params if k == "__path"), None)
        if path is not None:
            rest = urlencode([(k, v) for k, v in params if k != "__path"])
            scope = {**scope, "path": "/" + path.lstrip("/"),
                     "raw_path": ("/" + path.lstrip("/")).encode(),
                     "query_string": rest.encode()}
    await broker(scope, receive, send)