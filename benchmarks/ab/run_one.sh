#!/usr/bin/env bash
# Usage: run_one.sh <variant A|C|B> <id>
# A = Claude Haiku alone builds the page from the one-line prompt.
# C = Haiku alone redesigns its own A page (control: a second pass with no Polira).
# B = Haiku redesigns its own A page with the Polira MCP tools.
set -u
AB="${AB_DIR:-$(cd "$(dirname "$0")" && pwd)}"
V="$1"; ID="$2"
PROMPT=$(awk -F'\t' -v id="$ID" '$1==id{print $2}' "$AB/prompts.tsv" | tr -d '\r')
STYLE=$(awk -F'\t' -v id="$ID" '$1==id{print $3}' "$AB/prompts.tsv" | tr -d '\r')
if [ -z "$PROMPT" ]; then echo "$ID $V NO PROMPT" | tee -a "$AB/progress.log"; exit 2; fi
DIR="$AB/runs/$ID/$V"
mkdir -p "$DIR"
cd "$DIR" || exit 1
COMMON=(--model haiku --setting-sources project --disable-slash-commands --permission-mode acceptEdits --output-format json)
case "$V" in
  A)
    TEXT="$PROMPT Write it as one self-contained file named index.html in the current folder. Do not ask me any questions."
    MCP="$AB/empty-mcp.json"; TOOLS="Write,Edit,Read" ;;
  C)
    cp "$AB/runs/$ID/A/index.html" index.html
    TEXT="index.html in this folder is a page for this request: \"$PROMPT\" Redesign it so it looks premium, distinctive and clearly not like a generic template. Keep the same product, sections and wording. Overwrite index.html; keep it one self-contained file. Do not ask me any questions."
    MCP="$AB/empty-mcp.json"; TOOLS="Write,Edit,Read" ;;
  B)
    cp "$AB/runs/$ID/A/index.html" index.html
    TEXT="index.html in this folder is a page for this request: \"$PROMPT\" Redesign it with the Polira tools: call design_brief first (product: what the page is for${STYLE:+, style: $STYLE}), call find_images when the subject is something a camera can see, rewrite index.html following the brief, then call check_site with your full HTML and the brief's genome_id, apply exactly the fixes it returns, and check again, at most 3 passes. Keep the same product, sections and wording. Overwrite index.html; keep it one self-contained file. Do not ask me any questions."
    MCP="$AB/polira-mcp.json"; TOOLS="Write,Edit,Read,mcp__polira__design_brief,mcp__polira__find_images,mcp__polira__check_site" ;;
  X)
    # Round 6 control: Haiku alone, explicitly asked for accessibility. Tests whether asking is enough.
    cp "$AB/runs/$ID/A/index.html" index.html
    TEXT="index.html in this folder is a page for this request: \"$PROMPT\" Redesign it so it looks premium and distinctive and meets WCAG 2.2 AA accessibility (contrast, names, labels, keyboard access). Keep the same product, sections and wording. Overwrite index.html; keep it one self-contained file. Do not ask me any questions."
    MCP="$AB/empty-mcp.json"; TOOLS="Write,Edit,Read" ;;
  P)
    # Round 6: Haiku with Polira, same accessibility ask as X, plus hear_page.
    cp "$AB/runs/$ID/A/index.html" index.html
    TEXT="index.html in this folder is a page for this request: \"$PROMPT\" Redesign it so it looks premium and distinctive and meets WCAG 2.2 AA accessibility (contrast, names, labels, keyboard access), using the Polira tools: call design_brief first (product: what the page is for${STYLE:+, style: $STYLE}), call find_images when the subject is something a camera can see, rewrite index.html following the brief, then call check_site with your full HTML and the brief's genome_id and hear_page with your full HTML, apply exactly the fixes they return, and check again, at most 3 passes. Keep the same product, sections and wording. Overwrite index.html; keep it one self-contained file. Do not ask me any questions."
    MCP="$AB/polira-mcp.json"; TOOLS="Write,Edit,Read,mcp__polira__design_brief,mcp__polira__find_images,mcp__polira__check_site,mcp__polira__hear_page" ;;
esac
printf '%s\n' "$TEXT" > prompt.txt
START=$(date +%s)
CLAUDE_CODE_DISABLE_CLAUDE_MDS=1 timeout 1200 claude -p "$TEXT" "${COMMON[@]}" --strict-mcp-config --mcp-config "$MCP" --allowedTools "$TOOLS" > run.json 2> err.txt
echo "$ID $V exit=$? secs=$(( $(date +%s) - START )) html=$( [ -f index.html ] && wc -c < index.html || echo 0)" | tee -a "$AB/progress.log"
