"""Gate v2 tests. Browser tests skip if no Chromium is available."""
import json
from pathlib import Path

import pytest

from slopgate.gate import brief, calibrate, ledger, repo_claims, judge_qa, rules

FIX = Path(__file__).parent / "fixtures" / "gate"


def _gate(name):
    pw = pytest.importorskip("playwright.sync_api")
    from slopgate.gate import gate_page
    try:
        return gate_page(html=(FIX / f"{name}.html").read_text(encoding="utf8"), template_blocks=True)
    except Exception as e:  # no browser installed
        if "Executable doesn't exist" in str(e):
            pytest.skip("no chromium")
        raise


def _rules(rep, sev=None):
    return {f["rule"] for f in rep["findings"] if sev is None or f["severity"] == sev}


def test_textbook_fails_on_template_and_stub_links():
    rep = _gate("textbook")
    assert rep["verdict"] == "FAIL"
    assert "layout-template-fingerprint" in _rules(rep, "error")
    assert "stub-link" in _rules(rep, "warn")  # a single href="#" warns; it only blocks from 3 up


def test_stub_links_block_only_in_numbers_and_template_is_advice_by_default():
    pytest.importorskip("playwright.sync_api")
    from slopgate.gate import gate_page
    page = ("<html lang=en><head><title>t</title></head><body><h1>Acme</h1><p>" + "words about invoices " * 30 + "</p>"
            + '<a href="#">One</a><a href="#">Two</a><a href="#">Three</a></body></html>')
    assert "stub-link" in _rules(gate_page(html=page), "error")
    two = page.replace('<a href="#">Three</a>', "")
    assert "stub-link" in _rules(gate_page(html=two), "warn") and "stub-link" not in _rules(gate_page(html=two), "error")
    tmpl = _gate("textbook")  # strict mode in the helper; default mode must only warn
    default = gate_page(html=(FIX / "textbook.html").read_text(encoding="utf8"))
    assert "layout-template-fingerprint" in _rules(tmpl, "error")
    assert "layout-template-fingerprint" in _rules(default, "warn") and "layout-template-fingerprint" not in _rules(default, "error")


def test_evasion_swap_still_fails_in_rendered_gate():
    """Same template, font + colour + banned words swapped: regex score drops, gate still fails."""
    rep = _gate("evaded")
    assert rep["verdict"] == "FAIL"
    assert "layout-template-fingerprint" in _rules(rep, "error")
    assert "ai-color-palette" not in _rules(rep)  # colour evasion worked, structure still caught
    assert rep["legacy_marker_score"] < 30        # the old detector alone would let it through


def test_specific_handwritten_page_passes():
    rep = _gate("human")
    assert rep["verdict"] == "PASS", rep["blocking"]
    assert "layout-template-fingerprint" not in _rules(rep)
    assert "identical-card-grid" not in _rules(rep)


def test_ledger_flags_unsourced_numbers_and_accepts_sourced():
    text = "Trusted by 10,000+ teams. Median reply in 4 ms. “Nova changed everything for us overnight.” — Sarah Johnson"
    assert ledger.check(text, None)["ledger_supplied"] is False
    r = ledger.check(text, [{"value": "10,000+ teams", "source": "stripe dashboard 2026-12-01", "kind": "number"}])
    keys = {c["text"] for c in r["unsourced"]}
    assert any("4 ms" in k for k in keys) and not any("10,000" in k for k in keys)
    assert any(c["kind"] == "quote" for c in r["unsourced"])


def test_repo_claims_catches_ai_and_test_count_lies(tmp_path):
    (tmp_path / "README.md").write_text("# Thing\nAn AI-powered assistant with 300 tests.\nRun: npm start\nhttps://x.dev\n")
    (tmp_path / "app.py").write_text("def classify(t):\n    return 'spam' if 'free' in t else 'ham'\n")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_a.py").write_text("def test_one():\n    assert True\n")
    (tmp_path / "index.html").write_text('<a href="#">Buy</a>')
    scan = repo_claims.scan(tmp_path)
    got = {f["rule"] for f in scan["findings"] if f["severity"] == "error"}
    assert {"claim-ai-no-model-call", "claim-tests-exceed-real", "stub-in-source"} <= got
    qa = judge_qa.build(tmp_path, scan)
    ai = next(q for q in qa["questions"] if q["question"].startswith("Is the AI real"))
    assert ai["status"] == "UNBACKED"
    assert qa["total"] == 10


def test_repo_with_real_model_call_is_not_flagged(tmp_path):
    (tmp_path / "README.md").write_text("# T\nAI-powered tagger. Run: pip install -r r.txt\n")
    (tmp_path / "a.py").write_text("import anthropic\nc = anthropic.Anthropic()\nc.messages.create(model='x', messages=[])\n")
    assert "claim-ai-no-model-call" not in {f["rule"] for f in repo_claims.scan(tmp_path)["findings"]}


def test_brief_demands_real_facts_then_diverges():
    assert brief.design_brief({"audience": "x"})["status"] == "needs_input"
    a = brief.design_brief({"audience": "Cornish surfers", "job": "pick a surf window", "one_number": "14 beaches", "number_source": "cmd", "demo_path": "pick beach > see window > share"})
    b = brief.design_brief({"audience": "night-shift nurses", "job": "swap shifts", "one_number": "38 s median swap", "number_source": "cmd", "demo_path": "open > pick shift > confirm"})
    assert a["status"] == b["status"] == "ok" and len(a["directions"]) == 3
    assert [d["layout"]["name"] for d in a["directions"]] != [d["layout"]["name"] for d in b["directions"]]
    for d in a["directions"] + b["directions"]:
        assert d["fonts"]["display"].lower() not in brief.BANNED_FONTS and d["fonts"]["body"].lower() not in brief.BANNED_FONTS
        assert d["palette"]["ink_on_bg"] >= 4.5 and d["palette"]["accent_on_bg"] >= 4.5
        assert not (255 <= d["palette"]["hue_deg"] <= 295)
    assert len({d["layout"]["name"] for d in a["directions"]}) == 3


def test_calibration_numbers_are_recorded_honestly():
    m = json.loads(calibrate.OUT.read_text(encoding="utf8"))
    assert m["holdout"]["auc"] >= 0.85
    assert m["winner_vs_nonwinner_holdout_auc"] < 0.65, "if this rises, recheck for leakage before celebrating"
    assert 0 <= calibrate.score(["identical-hero", "centred-template"], m) <= 1
    assert calibrate.score(["identical-hero", "centred-template", "hype-superlative"], m) > calibrate.score([], m)


def test_rule_modules_credit_every_source_and_flag_coverage():
    a = rules.load_all()
    ids = {s["id"] for s in a["sources"]}
    assert {"impeccable", "web-design-guidelines"} <= ids
    assert all(r["source"] in ids for r in a["rules"])
    c = rules.coverage()
    assert c["rules"] >= 62 and c["gate_measured"] >= 20


def _ui_repo(tmp_path, readme):
    (tmp_path / "README.md").write_text(readme)
    (tmp_path / "web" / "src").mkdir(parents=True)
    (tmp_path / "web" / "src" / "Page.tsx").write_text("import { rows } from './mockRows';\nexport const P = () => rows;\n")
    (tmp_path / "web" / "voice-lab").mkdir()
    (tmp_path / "web" / "voice-lab" / "main.tsx").write_text("import { installFakeMic } from './fakeMic';\n")
    return {f["rule"] for f in repo_claims.scan(tmp_path)["findings"]}


def test_mocked_ui_data_warns_when_readme_is_silent(tmp_path):
    assert "mocked-ui-data" in _ui_repo(tmp_path, "# T\nA dashboard. Run: npm start\n")


def test_mocked_ui_data_is_quiet_when_readme_discloses(tmp_path):
    assert "mocked-ui-data" not in _ui_repo(tmp_path, "# T\nA dashboard. The sample rows are synthetic demo data. Run: npm start\n")


def test_dev_harness_dirs_are_not_the_shipped_ui(tmp_path):
    (tmp_path / "README.md").write_text("# T\nRun: npm start\n")
    (tmp_path / "web" / "voice-lab").mkdir(parents=True)
    (tmp_path / "web" / "voice-lab" / "main.tsx").write_text("import { installFakeMic } from './fakeMic';\n")
    assert "mocked-ui-data" not in {f["rule"] for f in repo_claims.scan(tmp_path)["findings"]}


def test_bot_blocked_page_is_inconclusive_not_fail():
    from slopgate.gate import checks, run
    r = {"facts": {}, "runtime": {"main_status": 403}, "overflow": {}}
    findings = checks.check_rendered(r)
    assert [f["rule"] for f in findings] == ["site-blocked"]
    assert run._summarise(findings)["verdict"] == "INCONCLUSIVE"


def test_placeholder_rule_ignores_product_words():
    from slopgate.gate.checks import PLACEHOLDER, PLACEHOLDER_SOFT
    assert not PLACEHOLDER.search("Todo lists, inbox and example.com docs for developers")
    assert PLACEHOLDER.search("Lorem ipsum dolor") and PLACEHOLDER.search("Fix the TODO")
    assert not PLACEHOLDER.search("ada@example.com") and PLACEHOLDER_SOFT.search("ada@example.com")  # a demo email warns, never blocks
