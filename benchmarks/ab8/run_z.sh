#!/usr/bin/env bash
# Round 8 addendum: arm Z (axe loop that is also shown the needs-review contrast items), three workers.
cd "$(dirname "$0")" || exit 1
IDS=$(cut -f1 prompts.tsv)
worker() { for id in "$@"; do bash run_one.sh Z "$id"; done; }
worker $(echo "$IDS" | sed -n 1,8p) &
worker $(echo "$IDS" | sed -n 9,16p) &
worker $(echo "$IDS" | sed -n 17,24p) &
wait
echo "Z DONE" | tee -a progress.log
