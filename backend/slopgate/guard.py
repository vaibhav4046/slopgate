"""Input guards for the public HTTP API.

The broker runs a submitted report's PoC and fetches submitted URLs, so on
an internet-facing host (SLOPGATE_PUBLIC=1) it must not trust the caller:

- repo paths: only the seeded demo repos under demo-repos/ may be read;
  anything else must be an https git URL to clone.
- URLs to fetch: must resolve to public addresses only (no localhost,
  private ranges or cloud metadata), checked again on every redirect.
- request rate: a fixed window per client IP.
"""
from __future__ import annotations

import ipaddress
import re
import socket
import threading
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse, urlunparse

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEMO_ROOT = (PROJECT_ROOT / "demo-repos").resolve()
FETCH_MAX_BYTES = 1_000_000
FETCH_MAX_REDIRECTS = 3
_GIT_URL = re.compile(r"^https://[A-Za-z0-9.-]+(:\d+)?/[A-Za-z0-9._~/-]+$")


class GuardError(ValueError):
    """Input refused; the message is safe to show to the caller."""


FETCH_DEADLINE_SECONDS = 20


def check_repo_path(repo_path: str) -> None:
    p = Path(repo_path)
    resolved = (p if p.is_absolute() else PROJECT_ROOT / p).resolve()
    if not resolved.is_relative_to(DEMO_ROOT):
        raise GuardError("repo_path must be one of the seeded demo repos "
                         "(demo-repos/...) on this public host")


def check_repo_url(repo_url: str) -> None:
    if not _GIT_URL.match(repo_url):
        raise GuardError("repo_url must be an https git URL on this public "
                         "host (local paths are not accepted)")
    check_public_host(urlparse(repo_url).hostname or "")


_NAT64_WELL_KNOWN = ipaddress.ip_network("64:ff9b::/96")
_NAT64_LOCAL_USE = ipaddress.ip_network("64:ff9b:1::/48")
_SIX_TO_FOUR = ipaddress.ip_network("2002::/16")


def _is_public_addr(addr) -> bool:
    """is_global, plus the IPv4 address embedded in IPv6 forms that carry one.

    `64:ff9b::7f00:1` is is_global on some Python builds although a NAT64 gateway turns it into
    127.0.0.1, so the embedded IPv4 is checked too (IPv4-mapped and 6to4 as well). The local-use
    NAT64 prefix 64:ff9b:1::/48 embeds the IPv4 at a prefix-dependent offset: refused outright."""
    if addr.version == 4:
        return addr.is_global
    if addr in _NAT64_LOCAL_USE:
        return False
    if addr.ipv4_mapped is not None:
        return _is_public_addr(addr.ipv4_mapped)
    if addr in _NAT64_WELL_KNOWN:
        return _is_public_addr(ipaddress.IPv4Address(int(addr) & 0xFFFFFFFF))
    if addr in _SIX_TO_FOUR:
        return _is_public_addr(ipaddress.IPv4Address((int(addr) >> 80) & 0xFFFFFFFF))
    return addr.is_global


def check_public_host(host: str) -> str:
    """Refuse a host with any non-public address; return one checked address."""
    try:
        infos = socket.getaddrinfo(host, None)
    except (socket.gaierror, UnicodeError) as exc:
        raise GuardError(f"cannot resolve host {host!r}") from exc
    for info in infos:
        addr = ipaddress.ip_address(info[4][0].split("%")[0])
        if not _is_public_addr(addr):
            raise GuardError(f"host {host!r} resolves to a non-public "
                             f"address; refused")
    if not infos:
        raise GuardError(f"cannot resolve host {host!r}")
    return infos[0][4][0].split("%")[0]


def fetch_html(url: str, *, public_only: bool, client_kwargs: dict) -> tuple[str, str]:
    """GET url (http/https), at most FETCH_MAX_BYTES, redirects re-checked.

    Returns (html, final_url). Raises GuardError for refused input and
    httpx errors for network failures."""
    import httpx

    deadline = time.monotonic() + FETCH_DEADLINE_SECONDS
    with httpx.Client(timeout=15, follow_redirects=False, **client_kwargs,
                      headers={"User-Agent": "SlopGate-diagnose/0.1"}) as client:
        for _ in range(FETCH_MAX_REDIRECTS + 1):
            parsed = urlparse(url)
            if parsed.scheme not in ("http", "https") or not parsed.hostname:
                raise GuardError("url must be http(s) with a host")
            target, headers, ext = url, {}, {}
            if public_only:
                ip = check_public_host(parsed.hostname)
                if "proxy" not in client_kwargs:
                    # Connect to the address that was checked. Resolving again here
                    # would let a rebinding DNS answer swap in 127.0.0.1.
                    host_ip = f"[{ip}]" if ":" in ip else ip
                    port = f":{parsed.port}" if parsed.port else ""
                    target = urlunparse(parsed._replace(netloc=host_ip + port))
                    headers = {"Host": parsed.hostname + port}
                    ext = {"sni_hostname": parsed.hostname}
            with client.stream("GET", target, headers=headers, extensions=ext) as resp:
                if resp.is_redirect and "location" in resp.headers:
                    url = urljoin(url, resp.headers["location"])
                    continue
                resp.raise_for_status()
                body = bytearray()
                for chunk in resp.iter_bytes():
                    body.extend(chunk)
                    if len(body) > FETCH_MAX_BYTES:
                        raise GuardError(f"page larger than {FETCH_MAX_BYTES} bytes")
                    if time.monotonic() > deadline:
                        raise GuardError(f"page took longer than {FETCH_DEADLINE_SECONDS} s to download")
                return body.decode(resp.encoding or "utf-8", "replace"), url
    raise GuardError(f"more than {FETCH_MAX_REDIRECTS} redirects")


class RateLimiter:
    """Fixed-window counter per key. In-process only.

    ponytail: per-instance memory; a shared store (Redis) is the upgrade
    when the broker runs as many replicas."""

    def __init__(self, limit: int, window_seconds: int = 3600):
        self.limit = limit
        self.window = window_seconds
        self._hits: dict[str, tuple[float, int]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            start, count = self._hits.get(key, (now, 0))
            if now - start >= self.window:
                start, count = now, 0
            if count >= self.limit:
                return False
            self._hits[key] = (start, count + 1)
            if len(self._hits) > 10_000:  # drop stale keys
                self._hits = {k: v for k, v in self._hits.items()
                              if now - v[0] < self.window}
            return True
