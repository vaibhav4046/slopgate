#!/usr/bin/env bash
# AXE_PYTHON: a Python with playwright installed (and its Chromium). Default: python3.
exec "${AXE_PYTHON:-python3}" "$(dirname "$0")/axe_cli.py" "$@"
