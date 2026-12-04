"""Signal-based rule selector: pure, no browser."""
from __future__ import annotations

from slopgate.gate.rules import load_all
from slopgate.rules_select import detect_signals, rule_topics, select

RULES = load_all()["rules"]
BY_ID = {r["id"]: r for r in RULES}
PLAIN = "<!doctype html><html lang=en><title>Notes</title><h1>Notes</h1><p>Write a note and keep it.</p></html>"
FORM = PLAIN.replace("<p>", "<form><input name=q></form><p>")
ANIMATED = PLAIN.replace("<title>", "<style>h1{transition:opacity .2s}@keyframes x{}</style><title>")


def _ids(res):
    return {r["id"] for r in res["rules"]}


def test_signals_read_the_page():
    assert detect_signals(FORM)["has_form"] and not detect_signals(PLAIN)["has_form"]
    assert detect_signals(ANIMATED)["has_animation"] and not detect_signals(PLAIN)["has_animation"]
    # numbers are read from visible text, so CSS like width:50% is not a stat
    assert not detect_signals("<style>div{width:50%}</style><p>hello there</p>")["has_numbers"]
    assert detect_signals("<p>Trusted by 10,000+ teams</p>")["has_numbers"]


def test_rule_topics():
    assert "form" in rule_topics(BY_ID["antislop/form-label"])
    assert "motion" in rule_topics(BY_ID["emil-skills/no-ease-in"])
    assert rule_topics(BY_ID["antislop/em-dash"]) == []  # copy rules apply to every page


def test_form_rule_only_when_page_has_a_form():
    assert "antislop/form-label" not in _ids(select(PLAIN, rules=RULES))
    assert "antislop/form-label" in _ids(select(FORM, rules=RULES))


def test_motion_rules_only_when_page_animates():
    assert "emil-skills/no-ease-in" not in _ids(select(PLAIN, rules=RULES))
    assert "emil-skills/no-ease-in" in _ids(select(ANIMATED, rules=RULES))


def test_general_rules_always_kept():
    general = {r["id"] for r in RULES if not rule_topics(r)}
    assert general and general <= _ids(select(PLAIN, rules=RULES))


def test_stats_are_consistent_and_save_tokens():
    s = select(PLAIN, rules=RULES)["stats"]
    assert s["rules_total"] == len(RULES) and 0 < s["rules_selected"] < s["rules_total"]
    assert 0 < s["tokens_selected"] < s["tokens_all"]
    assert s["saved_pct"] == round(100 * (1 - s["tokens_selected"] / s["tokens_all"]), 1)
    assert s["tokenizer"]


def test_k_caps_and_puts_errors_first():
    res = select(FORM, k=5, rules=RULES)
    assert len(res["rules"]) == 5 and res["stats"]["rules_selected"] == 5
    assert res["rules"][0]["severity"] == "error"
