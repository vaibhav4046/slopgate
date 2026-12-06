#!/usr/bin/env bash
# Round 8: run every arm on every request. Four workers: X, Y, and P split in two halves (P is the slow arm).
# Usage: run_all.sh   (needs the Polira backend on 127.0.0.1:8000)
cd "$(dirname "$0")" || exit 1
IDS=$(cut -f1 prompts.tsv)
worker() { local arm="$1"; shift; for id in "$@"; do bash run_one.sh "$arm" "$id"; done; }
H1=$(echo "$IDS" | sed -n 1,12p); H2=$(echo "$IDS" | sed -n 13,24p)
worker X $IDS &
worker Y $IDS &
worker P $H1 &
worker P $H2 &
wait
echo ALL DONE | tee -a progress.log
