# Real Claude run of the fix workflow (4 Dec 2026)

`claude -p "$(cat prompt.txt)" --mcp-config <slopgate> --strict-mcp-config --allowedTools mcp__slopgate Read Edit --permission-mode acceptEdits`

Input: a deliberately messy throwaway project (`before/`: a stub, a NotImplementedError, a fixed-literal "price", a fake
`sleep()`+success, a test with no assert) and a synthetic session transcript with two false claims (`session.jsonl`).
Output: Claude's own final report (`out.txt`), the files it produced (`after/`), and what apply copied (`applied.json`).
The project and transcript are fixtures written for this test, not anyone's real work. Claude's report was not edited.
