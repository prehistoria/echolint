"""Phrases that repeat, exactly or with one word swapped."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import replace
from math import prod

from ..findings import Finding, Kind
from ..matcher import Candidate, Matcher

_PER_WORD = 0.6  # each word past three makes a chance repeat this much less likely
_PHRASE_WEIGHT = 2.0  # see wordlists.py

_VARIATION_LENGTHS = (3, 4, 5)
_VARIATION_WEIGHT = 1.5
_VARIATION_RATE = 3.0  # an open slot gives a phrase more ways to match
_FEWEST_FILLERS = 3
_LARGEST_FILLER_SHARE = 0.7  # above this it is one exact phrase with a few exceptions

_WHY = "In this much text, a phrase like this could be expected {amount}."
_SWAPPED = "One phrase with a word swapped."


def find_phrases(matcher: Matcher) -> Iterator[Finding]:
    """Both kinds compete, so "one quiet corner" is not reported again next to "one * corner"."""
    for finding in matcher.pick(Kind.PHRASE, [*_exact(matcher), *_variations(matcher)], _WHY):
        yield replace(finding, kind=Kind.VARIATION, why=f"{_SWAPPED} {finding.why}") if finding.fillers else finding


def _expected(matcher: Matcher, ids: Iterable[int], length: int, rate: float = 1.0) -> float:
    """The larger of two estimates: ordinary repetition, and these words meeting by chance."""
    corpus = matcher.corpus
    ordinary = rate * matcher.settings.phrase_rate / 10_000 * _PER_WORD ** (length - 3)
    chance = prod(corpus.frequency[i] / corpus.word_count for i in ids)
    return matcher.allowance(max(ordinary, chance) * corpus.word_count)


def _exact(matcher: Matcher) -> Iterator[Candidate]:
    """Grow phrases a word at a time.

    A phrase can only be common if the two shorter phrases inside it are. ``current`` holds, for each position, the
    number of the common phrase of the last length that starts there. Two neighbors make a phrase one word longer.
    """
    corpus, settings = matcher.corpus, matcher.settings
    ids, weights = corpus.ids, corpus.weights
    current = [i if i >= 0 and corpus.frequency[i] >= settings.min_count else -1 for i in ids]
    for length in range(2, settings.max_words + 1):
        places: dict[tuple[int, int], list[int]] = defaultdict(list)
        for position in range(len(current) - 1):
            if current[position] >= 0 and current[position + 1] >= 0:
                places[current[position], current[position + 1]].append(position)
        common = [positions for positions in places.values() if len(positions) >= settings.min_count]
        if not common:
            return
        current = [-1] * len(ids)
        for number, positions in enumerate(common):
            for position in positions:
                current[position] = number
            if length < settings.min_words:
                continue
            phrase = tuple(ids[positions[0] : positions[0] + length])
            if not weights[phrase[0]] or not weights[phrase[-1]] or sum(weights[i] for i in phrase) < _PHRASE_WEIGHT:
                continue
            if candidate := matcher.propose(phrase, positions, _expected(matcher, phrase, length)):
                yield candidate


def _variations(matcher: Matcher) -> Iterator[Candidate]:
    """Find phrases such as "one * corner", where the open slot has held several words."""
    corpus, least = matcher.corpus, matcher.settings.min_count
    ids = corpus.ids
    common = [i >= 0 and corpus.frequency[i] >= least for i in ids]
    weights = [corpus.weights[i] if i >= 0 else 0.0 for i in ids]
    # A name is a fair filler ("the best of Rome", "the best of Paris"), though it cannot hold a phrase together.
    can_fill = [i >= 0 and (weights[p] > 0 or i in corpus.names) for p, i in enumerate(ids)]

    places: dict[tuple[int | None, ...], list[int]] = defaultdict(list)
    for start in range(len(ids)):
        if not common[start] or not weights[start]:
            continue
        for length in _VARIATION_LENGTHS:
            end = start + length
            if end > len(ids) or ids[end - 1] < 0:
                break
            if not common[end - 1]:
                continue
            total = sum(weights[start:end])
            for slot in range(start + 1, end - 1):
                heavy_enough = can_fill[slot] and total - weights[slot] >= _VARIATION_WEIGHT
                if heavy_enough and all(common[start:slot]) and all(common[slot + 1 : end]):
                    places[(*ids[start:slot], None, *ids[slot + 1 : end])].append(start)

    for pattern, positions in places.items():
        if len(positions) < least:
            continue
        slot = pattern.index(None)
        fillers = Counter(ids[p + slot] for p in positions)
        if len(fillers) < _FEWEST_FILLERS or max(fillers.values()) > _LARGEST_FILLER_SHARE * len(positions):
            continue
        fixed = (i for i in pattern if i is not None)
        if candidate := matcher.propose(pattern, positions, _expected(matcher, fixed, len(pattern), _VARIATION_RATE)):
            yield candidate
