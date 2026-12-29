import random
import time

import pytest
from helpers import records, varied

from echolint import Record, Settings, scan
from echolint.settings import CHECKS


def kinds(report):
    return {(f.kind, f.text) for f in report.findings}


def only(report, kind):
    return [f for f in report.findings if f.kind == kind]


def test_a_planted_phrase_is_found_with_its_count_spread_and_examples():
    texts = varied(300)
    for i in range(0, 90, 10):
        texts[i] = texts[i][:-1] + " beside a warm copper lamp tonight."
    finding = only(scan(records(texts)), "closer")[0]
    assert finding.text == "beside a warm copper lamp tonight"
    assert (finding.count, finding.records, finding.total_records) == (9, 9, 300)
    assert [e.record_id for e in finding.examples] == ["r1", "r11", "r21"]
    assert finding.examples[0].match == "beside a warm copper lamp tonight"
    assert "less than once" in finding.why


def test_a_phrase_in_the_middle_is_a_phrase():
    texts = varied(300)
    for i in range(0, 80, 10):
        texts[i] = f"{texts[i][:-1]} near a warm copper lamp because of {texts[i + 1].split()[-1]}"
    assert any("warm copper lamp" in f.text for f in only(scan(records(texts)), "phrase"))


def test_one_phrase_with_a_swapped_word_is_reported_once():
    texts = varied(300)
    for i, word in enumerate(("quiet", "sunny", "Sunday", "winter", "rainy", "quiet", "sunny", "late")):
        texts[i * 7] = f"{texts[i * 7][:-1]} for one {word} afternoon."
    found = only(scan(records(texts)), "variation")
    assert [f.text for f in found] == ["one * afternoon"]
    assert found[0].count == 8
    assert dict(found[0].fillers)["quiet"] == 2
    assert "sunday" in dict(found[0].fillers)


def test_common_phrases_that_differ_by_one_word_are_reported_together():
    texts = varied(200)
    for i in range(24):
        first = "situated" if i % 2 else "located"
        texts[i * 7] = f"{texts[i * 7][:-1]} {first} in the heart {texts[i * 7 + 1].lower()}"
    found = scan(records(texts)).findings
    assert [(f.kind, f.text, f.count) for f in found] == [("variation", "* in the heart", 24)]
    assert dict(found[0].fillers) == {"located": 12, "situated": 12}


def test_phrases_that_share_only_joining_words_stay_apart():
    texts = varied(200)
    for i in range(24):
        phrase = "copper of the harbor" if i % 2 else "velvet of the canyon"
        texts[i * 7] = f"{texts[i * 7][:-1]} {phrase} {texts[i * 7 + 1].lower()}"
    assert sorted(f.text for f in scan(records(texts)).findings) == ["copper of the harbor", "velvet of the canyon"]


def test_a_sentence_that_is_also_a_phrase_is_reported_once():
    line = "Copper harbors welcome patient sailors"
    texts = varied(200)
    for i in range(20):
        before, after = texts[i * 7], texts[i * 7 + 1]
        texts[i * 7] = f"{before} {line}. {after}" if i % 2 else f"{before[:-1]} {line.lower()} {after.lower()}"
    found = [f for f in scan(records(texts)).findings if f.text == line.lower()]
    assert [(f.kind, f.count) for f in found] == [("phrase", 20)]


def test_openers():
    texts = varied(200)
    for i in range(0, 60, 5):
        texts[i] = f"Picture this: {texts[i]}"
    finding = only(scan(records(texts)), "opener")[0]
    assert finding.text.startswith("picture this")
    assert finding.count == 12


def test_a_shared_first_word_is_not_reported_again_with_what_follows():
    texts = [f"Behold {t[0].lower()}{t[1:]}" for t in varied(120)]
    for i in range(0, 60, 5):
        texts[i] = "Behold our finest " + texts[i][7:]
    assert [f.text for f in only(scan(records(texts)), "opener")] == ["behold"]


def test_sentences_built_the_same_way():
    texts = varied(300)
    pairs = [("markets", "noodles"), ("harbor", "music"), ("trails", "cider"), ("museums", "cake"), ("ferry", "lights")]
    pairs += [("orchards", "pie"), ("tower", "bakery"), ("lake", "bonfire")]
    for i, (one, two) in enumerate(pairs):
        texts[i * 9] = f"Visit for the {one}, but stay for the {two}."
    found = scan(records(texts), Settings(checks=frozenset({"shapes"}))).findings
    assert [f.text for f in found] == ["\u2026 for the \u2026, but \u2026 for the \u2026"]
    assert found[0].count == 8


def test_first_clauses_built_the_same_way():
    texts = varied(120)
    pairs = [("tired", "cold"), ("baking", "roasting"), ("moving", "staying"), ("early", "late"), ("ten", "ninety")]
    pairs += [("alone", "together"), ("local", "visiting"), ("happy", "bored")]
    for i, (one, two) in enumerate(pairs):
        texts[i * 9] = f"If you're {one} or {two}, {texts[i][:-1].lower()}."
    found = scan(records(texts), Settings(checks=frozenset({"shapes"}))).findings
    assert [f.text for f in found] == ["if you're \u2026 or \u2026 (start of sentence)"]


def test_shared_boilerplate_is_set_aside_and_does_not_hide_closers():
    footer = " Orders leave our warehouse within two days."
    texts = varied(100)
    for i in range(0, 60, 6):
        texts[i] = texts[i][:-1] + " and that is plenty."
    section = scan(records([t + footer for t in texts])).sections[0]
    assert [(s.text, s.records) for s in section.set_aside] == [(footer.strip(), 100)]
    assert "boilerplate" in section.set_aside[0].reason
    assert ("closer", "and that is plenty") in {(f.kind, f.text) for f in section.findings}


def test_allowed_phrases_are_set_aside_with_a_reason():
    texts = varied(200)
    for i in range(0, 100, 10):
        texts[i] = texts[i][:-1] + " with a lifetime repair promise."
    loud = scan(records(texts))
    quiet = scan(records(texts), Settings(allow=("with a lifetime * promise",)))
    assert any("lifetime repair promise" in f.text for f in loud.findings)
    assert not any("promise" in f.text for f in quiet.findings)
    assert quiet.sections[0].set_aside[0].reason == "on the allow list"


def test_marked_boilerplate_can_be_exact_or_a_pattern():
    texts = [f"{t} Ref {n}-AB." for n, t in enumerate(varied(60))]
    texts = [t + (" Please recycle the box." if n % 6 == 0 else "") for n, t in enumerate(texts)]
    settings = Settings(boilerplate=("Please recycle the box.", r"re:^Ref \d+"))
    section = scan(records(texts), settings).sections[0]
    assert not any("recycle" in f.text or "ref" in f.text for f in section.findings)
    assert {s.records for s in section.set_aside} == {10, 60}


def test_names_are_not_reported():
    texts = varied(200)
    for i in range(0, 100, 5):
        texts[i] = f"{texts[i][:-1]} from Great Marlow Bridge in autumn {i}."
    assert not any("marlow" in f.text for f in scan(records(texts)).findings)


def test_one_record_repeating_itself_is_not_spread():
    texts = varied(100)
    texts[0] = "\n\n".join(f"{t[:-1]} under a bright copper moon, as before." for t in varied(12, seed=9))
    assert not any("copper moon" in f.text for f in scan(records(texts)).findings)


def test_the_same_count_matters_less_in_a_bigger_set():
    def score(size):
        texts = varied(size)
        for i in range(8):
            texts[i * 5] = texts[i * 5][:-1] + " beside a warm copper lamp tonight."
        return only(scan(records(texts), Settings(min_score=0.5)), "closer")[0].score

    assert score(100) > score(700)


def test_columns_are_counted_apart():
    texts = varied(40)
    found = scan([*records(texts, "title"), *records(texts, "body")])
    assert [(s.name, s.records) for s in found.sections] == [("title", 40), ("body", 40)]


@pytest.mark.parametrize("texts", [[], [""], ["One."], ["...", "\n\n"]])
def test_almost_nothing_to_read(texts):
    assert scan(records(texts)).findings == []


def test_other_languages_do_not_crash_and_still_match():
    texts = [f"{t[:-1]} \u00e0 deux pas du vieux port." if i % 9 == 0 else t for i, t in enumerate(varied(90))]
    assert any("vieux port" in f.text for f in scan(records(texts)).findings)


def test_results_do_not_depend_on_the_run():
    texts = varied(400)
    assert scan(records(texts)) == scan(records(texts))


def test_five_thousand_short_records_take_seconds():
    texts = [" ".join(pair) for pair in zip(varied(5000), varied(5000, seed=5), strict=True)]
    started = time.perf_counter()
    scan([Record(id=str(i), text=t) for i, t in enumerate(texts)])
    assert time.perf_counter() - started < 10


def test_random_text_never_crashes():
    pick = random.Random(3)
    letters = "ab cd. ,!?*_`[]()<>&;#-\n\t'\"\u201c\u2019\u00e9\u4e2d0 9|~\\\u2028\x00\r"
    settings = Settings(
        checks=frozenset(CHECKS),
        rules=("ai-habits",),
        defined_terms=True,
        min_count=2,
        min_records=1,
        min_score=0.1,
        min_words=2,
        allow=("ab * cd", "*", "ab"),
        boilerplate=("cd", "re:ab"),
    )
    for turn in range(150):
        texts = ["".join(pick.choices(letters, k=pick.randint(0, 120))) for _ in range(12)]
        scan([Record(str(n), text, markdown=turn % 2 == 0) for n, text in enumerate(texts)], settings)
