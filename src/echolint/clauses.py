"""Find clauses that are nearly the same but not quite.

In contracts and policies repetition is the point, and the mistake to catch is the one copy that says "sixty days"
where the others say "thirty".
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterator, Sequence
from difflib import SequenceMatcher
from typing import TYPE_CHECKING

from .findings import Example, Finding
from .wordlists import CALENDAR

if TYPE_CHECKING:
    from .corpus import Corpus

_SHORTEST = 10  # words
_COMMON_RUN = 200  # a run of words in more clauses than this is too common to suggest a match

Clause = tuple[str, ...]


def near_matches(corpus: Corpus, similarity: float) -> Iterator[Finding]:
    places: dict[Clause, list[int]] = defaultdict(list)
    for index, sentence in enumerate(corpus.sentences):
        if len(sentence.tokens) >= _SHORTEST:
            places[tuple(t.word for t in sentence.tokens)].append(index)
    clauses = list(places)
    # The most used wording comes first, so each odd one out is compared with the usual one.
    clauses.sort(key=lambda c: (-len(places[c]), places[c][0]))
    runs = [{c[i : i + 3] for i in range(len(c) - 2)} for c in clauses]
    holders: dict[Clause, list[int]] = defaultdict(list)
    for number, clause_runs in enumerate(runs):
        for run in clause_runs:
            holders[run].append(number)

    explained: set[int] = set()
    for usual, clause in enumerate(clauses):
        if usual in explained:
            continue
        shared: Counter[int] = Counter()
        for run in runs[usual]:
            if len(holders[run]) <= _COMMON_RUN:
                shared.update(n for n in holders[run] if n > usual)
        for other, count in shared.items():
            if other in explained or count < 0.4 * min(len(runs[usual]), len(runs[other])):
                continue
            matcher = SequenceMatcher(None, clause, clauses[other], autojunk=False)
            ratio = matcher.ratio()
            if ratio < similarity:
                continue
            changes = [op for op in matcher.get_opcodes() if op[0] != "equal"]
            explained.add(other)
            if not _only_names(corpus, places[clause][0], places[clauses[other]][0], changes):
                yield _finding(corpus, places[clause], places[clauses[other]], changes, ratio)


def _only_names(corpus: Corpus, one: int, two: int, changes: Sequence[tuple[str, int, int, int, int]]) -> bool:
    """True when the only difference is who is named. A swapped date or defined term still counts as a difference."""
    left, right = corpus.sentences[one], corpus.sentences[two]
    if left.text.isupper() or right.text.isupper():
        return False
    terms = {word for term in corpus.defined_terms for word in term} | CALENDAR
    changed = [t for _, a, b, c, d in changes for t in (*left.tokens[a:b], *right.tokens[c:d])]
    return all(t.capital and t.word not in terms and t.start > 0 for t in changed)


def _finding(
    corpus: Corpus, usual: list[int], other: list[int], changes: Sequence[tuple[str, int, int, int, int]], ratio: float
) -> Finding:
    differences = []
    for _, a, b, c, d in changes[:3]:
        left, right = _quote(corpus, usual[0], a, b), _quote(corpus, other[0], c, d)
        if left and right:
            differences.append(f'"{left}" became "{right}"')
        elif left:
            differences.append(f'"{left}" is missing')
        else:
            differences.append(f'"{right}" was added')
    if len(changes) > 3:
        differences.append(f"and {len(changes) - 3} more")
    passages = {corpus.sentence_passage[i] for i in (*usual, *other)}
    first = changes[0]
    return Finding(
        kind="clause",
        text=" ".join(t.word for t in corpus.sentences[other[0]].tokens),
        count=len({corpus.sentence_passage[i] for i in other}),
        records=len(corpus.records_in({corpus.sentence_passage[i] for i in other})),
        total_records=len(corpus.records),
        expected=0.0,
        score=10 * ratio + min(len(usual), 50),
        why=(
            f"{ratio:.0%} the same as wording used {_times(len(usual))}: {'; '.join(differences)}. "
            "Check that the difference is meant."
        ),
        examples=(_example(corpus, usual[0], first[1], first[2]), _example(corpus, other[0], first[3], first[4])),
        fillers=(("passages in this family", len(passages)),),
    )


def _times(count: int) -> str:
    return "once elsewhere" if count == 1 else f"{count} times elsewhere"


def _span(corpus: Corpus, sentence: int, low: int, high: int) -> tuple[int, int]:
    """Character positions of some words. With no words, the gap where they would be."""
    text, tokens = corpus.sentences[sentence].text, corpus.sentences[sentence].tokens
    if low == high:
        at = tokens[low].start if low < len(tokens) else tokens[-1].end
        return at, at
    start, end = tokens[low].start, tokens[high - 1].end
    if "(" in text[start:end] and ")" not in text[start:end] and text[end : end + 1] == ")":
        end += 1
    return start, end


def _quote(corpus: Corpus, sentence: int, low: int, high: int) -> str:
    start, end = _span(corpus, sentence, low, high)
    text = corpus.sentences[sentence].text[start:end]
    return text if len(text) <= 60 else text[:57].rsplit(" ", 1)[0] + "..."


def _example(corpus: Corpus, sentence: int, low: int, high: int) -> Example:
    return corpus.example(sentence, *_span(corpus, sentence, low, high))
