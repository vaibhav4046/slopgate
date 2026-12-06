#!/usr/bin/env bash
exec "${AXE_PYTHON:-python3}" "$(dirname "$0")/axe_cli_review.py" "$@"
