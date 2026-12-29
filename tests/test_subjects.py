import json

import pytest
from helpers import records, varied

from echolint import Settings, scan
from echolint.baseline import new_findings, read_baseline, write_baseline
from echolint.output import as_guidance, as_json, as_text


def report(*phrases, **settings):
    """Each phrase in the middle of twelve texts out of three hundred."""
    texts = varied(300)
    for number, phrase in enumerate(phrases):
        for i in range(12):
            spot = i * 20 + number
            texts[spot] = f"{texts[spot][:-1]} {phrase} {texts[spot + 1].lower()}"
    return scan(records(texts), Settings(checks=frozenset({"phrases"}), **settings))


@pytest.mark.parametrize(
    "phrase",
    ["king size bed", "off street parking", "washer and dryer", "price of the stock", "your credit score"],
)
def test_names_of_things_are_set_apart(phrase):
    found = report(phrase)
    assert [(f.text, f.is_subject) for f in found.findings] == [(phrase, True)]
    assert found.habits == []


@pytest.mark.parametrize(
    "phrase",
    [
        "everything you need",
        "slow sunday morning",
        "peace of mind",
        "perfect home base",
        "based on the idea",
        "consult with a professional",
        "genuinely spacious bedroom",
    ],
)
def test_ways_of_speaking_are_habits(phrase):
    assert [f.is_subject for f in report(phrase).findings] == [False]


def test_a_word_used_as_a_verb_does_not_name_a_thing():
    texts = varied(300)
    for i in range(12):
        texts[i * 9] = f"{texts[i * 9][:-1]} to polish granite countertops {texts[i * 9 + 1].lower()}"
    found = scan(records(texts), Settings(checks=frozenset({"phrases"}))).findings
    assert [(f.text, f.is_subject) for f in found] == [("polish granite countertops", False)]


def test_the_report_lists_them_apart_with_the_reason():
    text = as_text(report("king size bed", "everything you need"))
    habits, fine = text.split("Repeated, but probably fine:")
    assert '"everything you need"' in habits
    assert "1 finding." in habits
    assert "king size bed" not in habits
    assert '"king size bed" in 12 records: names a thing' in fine


def test_an_open_slot_is_spelled_out():
    texts = varied(300)
    for i in range(24):
        size = "king" if i % 2 else "queen"
        texts[i * 9] = f"{texts[i * 9][:-1]} {size} size bed {texts[i * 9 + 1].lower()}"
    text = as_text(scan(records(texts), Settings(checks=frozenset({"phrases"}))))
    assert '"queen/king size bed" in 24 records' in text or '"king/queen size bed" in 24 records' in text


def test_a_long_list_is_cut_unless_everything_is_asked_for():
    beds = [f"{word} size bed frame" for word in ("king", "queen")]
    rooms = ["granite kitchen countertop", "washer and dryer", "off street parking", "smoke alarm battery"]
    found = report(*beds, *rooms, "copper pipe fitting", "ceiling fan switch")
    assert "more. Use --top 0 to see them all." in as_text(found)
    assert "more. Use --top 0" not in as_text(found, top=0)


def test_they_are_left_out_of_advice_and_baselines_but_not_of_json(tmp_path):
    found = report("king size bed")
    assert "nothing to add" in as_guidance(found)
    assert json.loads(as_json(found))["sections"][0]["findings"][0]["is_subject"] is True
    path = tmp_path / "known.json"
    write_baseline(report(), path)
    assert new_findings(found, read_baseline(path)) == []


def test_they_can_be_treated_like_any_other_phrase():
    assert [f.text for f in report("king size bed", subject_terms=False).habits] == ["king size bed"]
