"""Whole sentences that repeat word for word."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import replace

from ..findings import Finding, Kind
from ..matcher import Matcher

_SHORTEST = 4  # words
_RATE = 0.0002  # share of all sentences that may be the same four-word sentence
_PER_WORD = 0.7  # each further word makes a repeat this much less likely

_WHY = "The same sentence, word for word. In this much text a repeat could be expected {amount}."


def find_sentences(matcher: Matcher) -> Iterator[Finding]:
    corpus = matcher.corpus
    places: dict[tuple[int, ...], list[int]] = defaultdict(list)
    for sentence, start in zip(corpus.sentences, corpus.sentence_start, strict=True):
        ids = tuple(corpus.ids[start : start + len(sentence.tokens)])
        if len(ids) >= _SHORTEST and min(ids) >= 0 and sum(corpus.weights[i] for i in ids) >= 1:
            places[ids].append(start)

    by_records: dict[frozenset[int], list[Finding]] = defaultdict(list)
    for ids, positions in places.items():
        length = len(ids)
        expected = matcher.allowance(_RATE * _PER_WORD ** (length - _SHORTEST) * len(corpus.sentences))
        if matcher.score(positions, expected) is None:
            continue
        matcher.explain(positions, length)
        passages = corpus.passages_at(positions)
        spots = (corpus.spot(p, length) for p in positions)
        finding = matcher.report(Kind.SENTENCE, corpus.spell(ids), passages, expected, _WHY, spots)
        by_records[frozenset(corpus.records_of(passages))].append(finding)

    # Records copied from one another share many sentences. That is one finding, not dozens.
    for shared in by_records.values():
        best = max(shared, key=lambda finding: (finding.score, len(finding.text)))
        if len(shared) > 1:
            note = f"These records share {len(shared)} whole sentences, so they may be copies of one another."
            best = replace(best, why=f"{best.why} {note}")
        yield best
