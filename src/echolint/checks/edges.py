"""Openers, the first words of a passage, and closers, the last ones."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator

from ..findings import Finding, Kind
from ..matcher import Matcher

_LONGEST = 6  # words
_PER_WORD = 0.5  # each word past two halves the share that is ordinary

# The share of passages that may start with the same two words, or end with them.
_OPENER_SHARE = 0.02
_CLOSER_SHARE = 0.01

# One-word openers, by the word's weight. A fair share of any text starts with "The".
_GLUE_WORD_SHARE = 0.15
_LIGHT_WORD_SHARE = 0.05
_CONTENT_WORD_SHARE = 0.02

_WHY_OPENER = "{share} of passages start this way. In a set this size that could be expected {amount}."
_WHY_CLOSER = "{share} of passages end this way. In a set this size that could be expected {amount}."


def find_openers(matcher: Matcher) -> Iterator[Finding]:
    corpus = matcher.corpus
    places: dict[tuple[int, ...], list[int]] = defaultdict(list)
    for sentences in corpus.passage_sentences:
        start = corpus.sentence_start[sentences[0]]
        size = len(corpus.sentences[sentences[0]].tokens)
        for length in range(1, min(_LONGEST, size) + 1):
            places[tuple(corpus.ids[start : start + length])].append(start)
    shares = {ids: _opener_share(len(ids), _weight(matcher, ids)) for ids in places}
    yield from _pick(matcher, Kind.OPENER, places, shares, _WHY_OPENER)


def find_closers(matcher: Matcher) -> Iterator[Finding]:
    corpus = matcher.corpus
    places: dict[tuple[int, ...], list[int]] = defaultdict(list)
    for sentences in corpus.passage_sentences:
        size = len(corpus.sentences[sentences[-1]].tokens)
        end = corpus.sentence_start[sentences[-1]] + size
        for length in range(2, min(_LONGEST, size) + 1):
            places[tuple(corpus.ids[end - length : end])].append(end - length)
    # "... in it" is how sentences end, so a closer needs a word that carries meaning.
    shares = {ids: _CLOSER_SHARE * _PER_WORD ** (len(ids) - 2) for ids in places if _weight(matcher, ids) >= 1}
    yield from _pick(matcher, Kind.CLOSER, places, shares, _WHY_CLOSER)


def _weight(matcher: Matcher, ids: tuple[int, ...]) -> float:
    return sum(matcher.corpus.weights[i] for i in ids if i >= 0)


def _opener_share(length: int, weight: float) -> float:
    if length == 1:
        return _CONTENT_WORD_SHARE if weight >= 1 else _LIGHT_WORD_SHARE if weight else _GLUE_WORD_SHARE
    share = _OPENER_SHARE * _PER_WORD ** (length - 2)
    return share if weight else 2 * share


def _pick(
    matcher: Matcher,
    kind: Kind,
    places: dict[tuple[int, ...], list[int]],
    shares: dict[tuple[int, ...], float],
    why: str,
) -> Iterator[Finding]:
    corpus = matcher.corpus
    candidates = []
    for ids, share in shares.items():
        if min(ids) < 0 or all(i in corpus.names for i in ids):
            continue
        expected = matcher.allowance(share * len(corpus.passage_sentences))
        if candidate := matcher.propose(ids, places[ids], expected):
            candidates.append(candidate)
    yield from matcher.pick(kind, candidates, why)
