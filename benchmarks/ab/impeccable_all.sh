#!/usr/bin/env bash
# Run the Impeccable detector (pbakaus/impeccable, Apache-2.0) on every run page. Writes runs/<id>/<V>/impeccable.json
AB="${AB_DIR:-$(cd "$(dirname "$0")" && pwd)}"
for f in "$AB"/runs/*/*/index.html; do
  d=$(dirname "$f")
  timeout 120 npx -y impeccable@latest detect --json --no-config "$f" > "$d/impeccable.json" 2> "$d/impeccable.err"
  echo "$d $(wc -c < "$d/impeccable.json")"
done
