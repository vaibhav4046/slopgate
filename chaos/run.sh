#!/bin/bash
# SlopGate Chaos Monkey — full run against a local broker.
# Run from the SlopGate repo root.
set -e
cd "$(dirname "$0")/.."
backend/.venv/bin/python -m chaos.cli run --out chaos/last-run.json
