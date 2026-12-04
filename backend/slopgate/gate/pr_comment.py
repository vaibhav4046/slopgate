"""Post or update the single SlopGate comment on a pull request.

One comment per PR, found by its hidden marker, so re-runs edit it instead of
stacking new ones. Uses the GitHub REST API with GITHUB_TOKEN from the
environment; the token is never printed.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import httpx

from .report import MARKER

API = "https://api.github.com"


def _client(token: str, transport: httpx.BaseTransport | None = None) -> httpx.Client:
    return httpx.Client(base_url=API, transport=transport, timeout=20, headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "slopgate-gate"})


def find_existing(client: httpx.Client, repo: str, pr: int) -> int | None:
    page = 1
    while True:
        r = client.get(f"/repos/{repo}/issues/{pr}/comments", params={"per_page": 100, "page": page})
        r.raise_for_status()
        batch = r.json()
        for c in batch:
            if MARKER in (c.get("body") or ""):
                return c["id"]
        if len(batch) < 100:
            return None
        page += 1


def upsert(client: httpx.Client, repo: str, pr: int, body: str) -> dict:
    if MARKER not in body:
        raise ValueError("comment body is missing the SlopGate marker; refusing to post")
    existing = find_existing(client, repo, pr)
    if existing:
        r = client.patch(f"/repos/{repo}/issues/comments/{existing}", json={"body": body})
        action = "updated"
    else:
        r = client.post(f"/repos/{repo}/issues/{pr}/comments", json={"body": body})
        action = "created"
    r.raise_for_status()
    return {"action": action, "id": r.json()["id"], "url": r.json().get("html_url")}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="slopgate.gate.pr_comment")
    ap.add_argument("--md", required=True, help="Markdown file from `slopgate.gate --md`.")
    ap.add_argument("--repo", required=True, help="owner/name")
    ap.add_argument("--pr", required=True, type=int)
    args = ap.parse_args(argv)
    token = os.environ.get("GITHUB_TOKEN", "")
    if not token:
        print("slopgate: GITHUB_TOKEN is not set; not posting.", file=sys.stderr)
        return 2
    with _client(token) as c:
        res = upsert(c, args.repo, args.pr, Path(args.md).read_text(encoding="utf8"))
    print(f"slopgate: comment {res['action']} ({res['url']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
