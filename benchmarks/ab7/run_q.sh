#!/usr/bin/env bash
cd "$(dirname "$0")" || exit 1
IDS=$(cut -f1 prompts.tsv)
worker() { for id in "$@"; do bash run_one.sh Q "$id"; done; }
worker $(echo "$IDS" | sed -n 1,12p) &
worker $(echo "$IDS" | sed -n 13,24p) &
wait
echo Q DONE | tee -a progress.log
