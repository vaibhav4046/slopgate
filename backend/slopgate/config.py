"""Runtime settings read from the environment.

Every variable is read as SLOPGATE_<NAME>. The older SLOPAGATE_<NAME>
spelling (a typo kept from the first days of the sprint) is still
accepted so existing deployments keep working.
"""
from __future__ import annotations

import os


def env(name: str, default: str | None = None) -> str | None:
    """SLOPGATE_<name>, falling back to the legacy SLOPAGATE_<name>."""
    for prefix in ("SLOPGATE_", "SLOPAGATE_"):
        # Strip a stray BOM / whitespace: values pasted or piped in from a
        # Windows shell often carry one, and "﻿/tmp" is not a path.
        value = (os.environ.get(prefix + name) or "").strip("﻿ \t\r\n")
        if value:
            return value
    return default


def public_mode() -> bool:
    """True on an internet-facing deployment (SLOPGATE_PUBLIC=1).

    Public mode refuses anything that trusts the caller: local paths
    outside demo-repos/, URLs that resolve to private addresses, and PoC
    execution without an isolating sandbox."""
    return env("PUBLIC") == "1"
