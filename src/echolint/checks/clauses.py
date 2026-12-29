"""Clauses that are nearly the same but not quite.

In contracts and policies repetition is the point, and the mistake to catch is the one copy that says "sixty days"
where the others say "thirty".
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterator, Sequence
from difflib import SequenceMatcher

from ..corpus import Corpus, Spot
from ..findings import Finding, Kind
from ..matcher import percent
from ..wordlists import CALENDAR

_SHORTEST = 10  # words
_RUN = 3  # words
_COMMON_RUN = 200  # a run of words in more clauses than this is too common to suggest a match
_SHARED_RUNS = 0.4  # compare two clauses in full only when they share this many of their runs
_CHANGES_SHOWN = 3

Clause = tuple[str, ...]
Change = tuple[str, int, int, int, int]
"""What happened, the words it happened to in the usual clause, and the words in the other one."""


def find_near_matches(corpus: Corpus, similarity: float, defined_terms: frozenset[str]) -> Iterator[Finding]:
    places: dict[Clause, list[int]] = defaultdict(list)
    for index, sentence in enumerate(corpus.sentences):
        if len(sentence.tokens) >= _SHORTEST:
            places[tuple(token.word for token in sentence.tokens)].append(index)
    # The most used wording comes first, so each odd one out is compared with the usual one.
    clauses = sorted(places, key=lambda clause: (-len(places[clause]), places[clause][0]))
    runs = [{clause[i : i + _RUN] for i in range(len(clause) - _RUN + 1)} for clause in clauses]
    holders: dict[Clause, list[int]] = defaultdict(list)
    for number, held in enumerate(runs):
        for run in held:
            holders[run].append(number)

    paired: set[int] = set()
    for usual, clause in enumerate(clauses):
        if usual in paired:
            continue
        shared: Counter[int] = Counter()
        for run in runs[usual]:
            if len(holders[run]) <= _COMMON_RUN:
                shared.update(number for number in holders[run] if number > usual)
        for other, count in sorted(shared.items()):
            if other in paired or count < _SHARED_RUNS * min(len(runs[usual]), len(runs[other])):
                continue
            comparison = SequenceMatcher(None, clause, clauses[other], autojunk=False)
            ratio = comparison.ratio()
            if ratio < similarity:
                continue
            paired.add(other)
            changes = [change for change in comparison.get_opcodes() if change[0] != "equal"]
            here, there = places[clause], places[clauses[other]]
            if not _only_names(corpus, here[0], there[0], changes, defined_terms | CALENDAR):
                yield _report(corpus, here, there, changes, ratio)


def _only_names(corpus: Corpus, usual: int, other: int, changes: Sequence[Change], not_names: frozenset[str]) -> bool:
    """True when the clauses differ only in who is named. A swapped date or defined term is a real difference."""
    left, right = corpus.sentences[usual], corpus.sentences[other]
    if left.text.isupper() or right.text.isupper():
        return False
    changed = [token for _, a, b, c, d in changes for token in (*left.tokens[a:b], *right.tokens[c:d])]
    return all(token.capital and token.start > 0 and token.word not in not_names for token in changed)


def _report(corpus: Corpus, usual: list[int], other: list[int], changes: Sequence[Change], ratio: float) -> Finding:
    passages = {corpus.sentence_passage[index] for index in other}
    differences = [_describe(corpus, usual[0], other[0], change) for change in changes[:_CHANGES_SHOWN]]
    if len(changes) > _CHANGES_SHOWN:
        differences.append(f"and {len(changes) - _CHANGES_SHOWN} more")
    times = "once" if len(usual) == 1 else f"{len(usual)} times"
    _, a, b, c, d = changes[0]
    return Finding(
        kind=Kind.CLAUSE,
        text=" ".join(token.word for token in corpus.sentences[other[0]].tokens),
        count=len(passages),
        records=len(corpus.records_of(passages)),
        total_records=len(corpus.records),
        expected=0.0,
        # Not a probability: close matches to widely used wording come first.
        score=10 * ratio + min(len(usual), 50),
        why=(
            f"{percent(ratio)} the same as wording used {times} elsewhere: {'; '.join(differences)}. "
            "Check that the difference is meant."
        ),
        examples=(corpus.quote(_spot(corpus, usual[0], a, b)), corpus.quote(_spot(corpus, other[0], c, d))),
    )


def _describe(corpus: Corpus, usual: int, other: int, change: Change) -> str:
    _, a, b, c, d = change
    left, right = _words(corpus, _spot(corpus, usual, a, b)), _words(corpus, _spot(corpus, other, c, d))
    if left and right:
        return f'"{left}" became "{right}"'
    return f'"{left}" is missing' if left else f'"{right}" was added'


def _spot(corpus: Corpus, index: int, low: int, high: int) -> Spot:
    """Where some words are. With no words, the gap where they would be."""
    text, tokens = corpus.sentences[index].text, corpus.sentences[index].tokens
    if low == high:
        gap = tokens[low].start if low < len(tokens) else tokens[-1].end
        return index, gap, gap
    start, end = tokens[low].start, tokens[high - 1].end
    if "(" in text[start:end] and ")" not in text[start:end] and text[end : end + 1] == ")":
        end += 1
    return index, start, end


def _words(corpus: Corpus, spot: Spot) -> str:
    index, start, end = spot
    text = corpus.sentences[index].text[start:end]
    return text if len(text) <= 60 else text[:57].rsplit(" ", 1)[0] + "..."
