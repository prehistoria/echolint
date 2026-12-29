import pytest
from helpers import records, varied

from echolint import CustomRule, Settings, scan
from echolint.rules import AI_HABITS
from echolint.text import split_passages

RULES = {rule.name: rule for rule in AI_HABITS}


def matches(name, text):
    sentence = split_passages(text)[0].sentences[0]
    return [sentence.text[a:b] for a, b in RULES[name].find(sentence)]


@pytest.mark.parametrize(
    ("name", "text", "expected"),
    [
        ("tacked-on closer", "The rack folds flat, with no tools to find.", ["with no tools to find"]),
        ("tacked-on closer", "The rack folds flat, making every morning easier.", ["making every morning easier"]),
        ("hype words", "A must-have for camping.", ["must-have"]),
        ("contrast", "It is not just a tool but a toy.", ["not just a tool but"]),
        ("contrast", "This isn't just a lamp, it's a mood.", ["isn't just a lamp, it's"]),
        ("hype words", "A seamless way to pack.", ["seamless"]),
        ("whether-you're opener", "Whether you're new or not, start here.", ["Whether you're"]),
        ("scene-setting opener", "In today's busy world, socks matter.", ["In today's"]),
    ],
)
def test_habits_are_found(name, text, expected):
    assert matches(name, text) == expected


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("tacked-on closer", "It ships flat, with no screws over 4 mm."),
        ("tacked-on closer", "She left early, and Tom locked up."),
        ("hype words", "You must have an account, and elevated blood pressure is common."),
        ("contrast", "Pay monthly rather than yearly."),
        ("tacked-on closer", "It is sold as a powder, and it is often used in cleaning products."),
        ("contrast", "It is not raining."),
        ("whether-you're opener", "Ask whether you're on the list."),
    ],
)
def test_ordinary_sentences_are_left_alone(name, text):
    assert matches(name, text) == []


def test_rules_are_off_unless_chosen():
    texts = [f"Whether you're in or out: {t}" if i % 5 == 0 else t for i, t in enumerate(varied(50))]
    assert not [f for f in scan(records(texts)).findings if f.kind == "rule"]
    found = {f.text: f for f in scan(records(texts), Settings(rules=("ai-habits",))).findings if f.kind == "rule"}
    assert found["whether-you're opener"].count == 10
    assert "The limit is 2.0%" in found["whether-you're opener"].why


def test_a_rare_habit_is_under_the_limit():
    texts = varied(400)
    texts[0] = texts[1] = texts[2] = "Pick not just wool but cotton."
    assert "contrast" not in {f.text for f in scan(records(texts), Settings(rules=("ai-habits",))).findings}


def test_your_own_rule():
    rule = CustomRule("no guarantees", r"\bguaranteed?\b", "Legal asked us not to promise this.")
    texts = [*varied(20), "Results are guaranteed."]
    found = [f for f in scan(records(texts), Settings(custom_rules=(rule,))).findings if f.kind == "rule"]
    assert found[0].why.startswith("Legal asked us not to promise this.")
    assert found[0].examples[0].record_id == "r21"
