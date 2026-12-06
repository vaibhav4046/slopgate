#!/usr/bin/env bash
# Round 8 (held-out, pre-registered). Usage: run_one.sh <X|Y|P> <id>
# Every arm is Claude Haiku building the page from the one-line request, asked for WCAG 2.2 AA, 3 passes at most:
#   X = no tool.   Y = free axe-core checker (axe.sh) in a loop.   P = Polira tools in a loop.
# The 24 requests in prompts.tsv and the README plan were committed before any of these runs.
set -u
AB="${AB_DIR:-$(cd "$(dirname "$0")" && pwd)}"
V="$1"; ID="$2"
PROMPT=$(awk -F'\t' -v id="$ID" '$1==id{print $2}' "$AB/prompts.tsv" | tr -d '\r')
STYLE=$(awk -F'\t' -v id="$ID" '$1==id{print $3}' "$AB/prompts.tsv" | tr -d '\r')
if [ -z "$PROMPT" ]; then echo "$ID $V NO PROMPT" | tee -a "$AB/progress.log"; exit 2; fi
DIR="$AB/runs/$ID/$V"
rm -rf "$DIR"; mkdir -p "$DIR"; cd "$DIR" || exit 1
COMMON=(--model haiku --setting-sources project --disable-slash-commands --permission-mode acceptEdits --output-format json)
BASE="$PROMPT Make it look premium and distinctive and meet WCAG 2.2 AA accessibility (contrast, names, labels, keyboard access). Write it as one self-contained file named index.html in the current folder. Do not ask me any questions."
case "$V" in
  X)
    TEXT="$BASE"
    MCP="$AB/empty-mcp.json"; TOOLS="Write,Edit,Read" ;;
  Y)
    TEXT="$BASE When index.html is written, check it by running: bash $AB/axe.sh index.html (axe-core in a real browser at desktop and phone width). Fix every violation it lists, then run it again, at most 3 runs."
    MCP="$AB/empty-mcp.json"; TOOLS="Write,Edit,Read,Bash(bash $AB/axe.sh index.html)" ;;
  Z)
    TEXT="$BASE When index.html is written, check it by running: bash $AB/axe_review.sh index.html (axe-core in a real browser at desktop and phone width). Fix every violation it lists AND every colour-contrast element it marks needs review (put the text on a solid background colour so axe can decide), then run it again, at most 3 runs."
    MCP="$AB/empty-mcp.json"; TOOLS="Write,Edit,Read,Bash(bash $AB/axe_review.sh index.html)" ;;
  P|Q)  # Q = the P recipe re-run after the scroll-reveal fix; the 24 requests are no longer held-out for Q
    TEXT="$BASE Use the Polira tools: call design_brief first (product: what the page is for${STYLE:+, style: $STYLE}), call find_images when the subject is something a camera can see, build index.html following the brief, then call check_site with your full HTML and the brief's genome_id and hear_page with your full HTML, apply exactly the fixes they return, and check again, at most 3 passes."
    MCP="$AB/polira-mcp.json"; TOOLS="Write,Edit,Read,mcp__polira__design_brief,mcp__polira__find_images,mcp__polira__check_site,mcp__polira__hear_page" ;;
esac
printf '%s\n' "$TEXT" > prompt.txt
START=$(date +%s)
CLAUDE_CODE_DISABLE_CLAUDE_MDS=1 timeout 1500 claude -p "$TEXT" "${COMMON[@]}" --strict-mcp-config --mcp-config "$MCP" --allowedTools "$TOOLS" > run.json 2> err.txt
echo "$ID $V exit=$? secs=$(( $(date +%s) - START )) html=$( [ -f index.html ] && wc -c < index.html || echo 0)" | tee -a "$AB/progress.log"
