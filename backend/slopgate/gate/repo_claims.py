"""Claim-versus-reality for a repo: what the README/UI says vs what the code does.

Deterministic: greps and counts only. No LLM, no network. Output feeds the
gate verdict and the judge Q&A ('what is real vs mocked').
"""
# slopgate: ignore-file (defines the patterns it scans for)
from __future__ import annotations

import re
import subprocess
from pathlib import Path

SKIP_STUB_DIRS = {"fixtures", "demo-repos", "examples", "tests", "test", "__tests__"}
IGNORE_MARK = "slopgate: ignore-file"
SKIP = {"node_modules", ".git", ".venv", "venv", "__pycache__", "dist", "build", ".next", ".pytest_cache", "vendor", "coverage"}
CODE_EXT = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".go", ".rs", ".java", ".rb", ".php", ".vue", ".svelte"}
TEXT_EXT = CODE_EXT | {".html", ".css", ".md", ".json", ".yml", ".yaml", ".toml", ".txt"}
MODEL_CALL = re.compile(r"api\.openai\.com|api\.anthropic\.com|api\.groq\.com|generativelanguage\.googleapis|openrouter\.ai|"
                        r"api\.mistral\.ai|api\.together\.xyz|api\.deepseek|api\.cohere|huggingface\.co/(?:api|models)|"
                        r"\b(?:import|from|require\(['\"])\s*['\"]?(?:openai|anthropic|groq|google\.generativeai|google-genai|@google/genai|"
                        r"transformers|torch|tensorflow|sklearn|scikit-learn|langchain\w*|llama_index|ollama|litellm|ai-sdk|@ai-sdk/\w+)\b|"
                        r"messages\.create\(|chat\.completions|generateContent|\.generate_content\(", re.I)
AI_CLAIM = re.compile(r"\bAI[- ]powered\b|\bpowered by (?:AI|LLMs?|GPT|Claude|Gemini)\b|\bmachine[- ]learning\b|\buses? (?:an? )?LLM\b|\bAI agents?\b", re.I)
TESTS_CLAIM = re.compile(r"\b(\d{2,5})\+?\s+(?:passing\s+)?(?:unit\s+|e2e\s+|integration\s+)?tests?\b", re.I)
STUBS = [
    (re.compile(r"""href=["']#["']"""), "href=\"#\" link"),
    (re.compile(r"onClick=\{\s*\(\)\s*=>\s*\{\s*\}\s*\}"), "empty onClick handler"),
    (re.compile(r"onclick=[\"']\s*alert\("), "alert() as the feature"),
    (re.compile(r"\b(?:TODO|FIXME|XXX)\b"), "TODO/FIXME left in source"),
    (re.compile(r"lorem ipsum", re.I), "lorem ipsum in source"),
    (re.compile(r"setTimeout\([^)]*(?:success|done|complete)[^)]*,\s*\d{3,5}\)", re.I), "fake async: setTimeout pretending to work"),
    (re.compile(r"Math\.random\(\)[^\n]{0,60}(?:score|accuracy|confidence|percent|users?|price|revenue)", re.I), "random number shown as a metric"),
]
MOCK_NAME = re.compile(r"(?:mock|fake|stub|dummy|seed|fixture|sample)[-_ ]?(?:data|api|response|users?|db)?", re.I)
# Dev harnesses are not the shipped UI, and a README that already says the data is fake has done what the rule asks.
HARNESS_DIR = re.compile(r"(?:^|/)(?:[\w-]*-lab|lab|playground|sandbox|examples?|demos?|storybook|e2e|scripts?|tools?)/", re.I)
README_DISCLOSES = re.compile(
    r"\b(?:mock(?:ed)?|fake|simulated|synthetic|demo|sample|seed(?:ed)?|placeholder)\b[^.\n]{0,40}\b(?:data|candidates?|jobs?|users?|responses?|results?|api)\b"
    r"|\b(?:data|candidates?|jobs?|users?|responses?|results?)\b[^.\n]{0,30}\b(?:are|is)\b[^.\n]{0,12}\b(?:mock(?:ed)?|fake|simulated|synthetic|made[- ]up|fictional)\b",
    re.I)
LEFTOVERS = ["CLAUDE.md", "AGENTS.md", ".cursorrules", ".cursor", "GEMINI.md", ".windsurfrules", ".claude", "copilot-instructions.md"]


def _files(root: Path):
    for p in root.rglob("*"):
        if p.is_file() and not (set(p.relative_to(root).parts) & SKIP) and p.suffix.lower() in TEXT_EXT and p.stat().st_size < 400_000:
            yield p


def _git(root: Path, *a: str) -> str:
    try:
        return subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True, timeout=20).stdout.strip()
    except Exception:
        return ""


def scan(root: str | Path) -> dict:
    root = Path(root)
    files = list(_files(root))
    code = [p for p in files if p.suffix.lower() in CODE_EXT or p.suffix.lower() == ".html"]
    readme = next((p for p in root.glob("README*") if p.is_file()), None)
    rtext = readme.read_text(encoding="utf8", errors="ignore") if readme else ""
    findings: list[dict] = []

    def add(rule, sev, msg, ev=None):
        findings.append({"rule": rule, "source": "slopgate", "category": "claims", "severity": sev, "message": msg, "evidence": ev or []})

    # 1. AI claims need a model call
    model_hits = []
    for p in code:
        t = p.read_text(encoding="utf8", errors="ignore")
        m = MODEL_CALL.search(t)
        if m:
            model_hits.append(f"{p.relative_to(root).as_posix()}: {m.group(0)[:50]}")
    ai_claims = sorted({m.group(0) for m in AI_CLAIM.finditer(rtext)})
    if ai_claims and not model_hits:
        add("claim-ai-no-model-call", "error", "README claims AI/ML but no model API call or ML import exists in the code.", ai_claims[:4])
    # 2. tests claim vs real test count
    real_tests = 0
    for p in code:
        if re.search(r"(?:^|[/\\])(?:tests?|__tests__|spec)[/\\]|(?:test_|_test\.|\.test\.|\.spec\.)", p.as_posix()):
            real_tests += len(re.findall(r"^\s*(?:async\s+)?def test_|^\s*(?:it|test)\(", p.read_text(encoding="utf8", errors="ignore"), re.M))
    for m in TESTS_CLAIM.finditer(rtext):
        claimed = int(m.group(1))
        if claimed > real_tests * 1.1 + 2:
            add("claim-tests-exceed-real", "error", f"README claims {claimed} tests; {real_tests} test functions found.", [m.group(0)])
            break
    # 3. stubs in source
    stub_counts: dict[str, list[str]] = {}
    for p in code:
        if "test" in p.name.lower() or (set(p.relative_to(root).parts) & SKIP_STUB_DIRS):
            continue
        t = p.read_text(encoding="utf8", errors="ignore")
        if IGNORE_MARK in t[:400]:
            continue
        for rx, label in STUBS:
            if rx.search(t):
                stub_counts.setdefault(label, []).append(p.relative_to(root).as_posix())
    for label, where in stub_counts.items():
        sev = "error" if label.startswith(("href", "empty onClick", "alert", "fake async", "random")) else "warn"
        add("stub-in-source", sev, f"{label} in {len(where)} file(s).", where[:5])
    # 4. mocked surface: UI importing mock/fixture data
    mocked = []
    for p in code:
        rel = p.relative_to(root).as_posix()
        if re.search(r"(?:^|/)(?:src|app|pages|components|web|frontend)/", rel) and not re.search(r"test|spec|stories", rel) and not HARNESS_DIR.search(rel):
            t = p.read_text(encoding="utf8", errors="ignore")
            m = re.search(r"""(?:import|require)[^\n]*['"][^'"\n]*(?:mock|fixture|fake|dummy|sample-data)[^'"\n]*['"]""", t, re.I)
            if m:
                mocked.append(f"{rel}: {m.group(0)[:70]}")
    if mocked and not README_DISCLOSES.search(rtext):
        add("mocked-ui-data", "warn", f"{len(mocked)} UI file(s) import mock/fixture data and the README does not say the data is fake: say so.", mocked[:6])
    # 5. repo hygiene
    left = [n for n in LEFTOVERS if (root / n).exists()]
    if left:
        add("agent-config-leftover", "warn", "AI-assistant config files are committed (judges read this as unreviewed AI output).", left)
    commits = _git(root, "rev-list", "--count", "HEAD")
    if commits.isdigit() and int(commits) <= 2 and len(code) > 25:
        add("single-giant-commit", "warn", f"{commits} commit(s) for {len(code)} code files: no visible build history.", [commits])
    if (root / ".env").exists() and not _git(root, "check-ignore", ".env"):
        add("env-committed", "error", ".env exists and is not git-ignored.", [".env"])
    if not rtext:
        add("no-readme", "error", "No README.", [])
    elif not re.search(r"\b(?:install|run|usage|getting started|quick ?start|npm |pip |docker )", rtext, re.I):
        add("readme-no-run-steps", "warn", "README has no way to run the project.", [])
    if rtext and not re.search(r"https?://", rtext):
        add("readme-no-links", "advisory", "README has no live demo or doc link.", [])
    if not any((root / n).exists() for n in ("LICENSE", "LICENSE.md", "LICENSE.txt")):
        add("no-license", "advisory", "No LICENSE file.", [])
    return {"root": str(root), "findings": findings, "stats": {
        "code_files": len(code), "real_tests": real_tests, "model_call_files": len(model_hits),
        "ai_claims": ai_claims, "mocked_files": len(mocked), "commits": int(commits) if commits.isdigit() else None},
        "model_call_evidence": model_hits[:5], "mocked_evidence": mocked[:10], "readme_excerpt": rtext[:700]}
