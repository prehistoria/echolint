"""Sentences built the same way around different words: "come for the ..., stay for the ..."."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass

from ..findings import Finding, Kind
from ..matcher import Matcher
from ..text import Sentence
from ..wordlists import GLUE, is_function_word

_SLOT = "\u2026"
_SENTENCE_LENGTHS = range(4, 31)  # words
_CLAUSE_LENGTHS = range(3, 16)
_SMALLEST_SHARE = 0.0005  # of all sentences

_WHY = "Different words in the same frame. In this much text that could be expected {amount}."


@dataclass(frozen=True, slots=True)
class _Outline:
    """A sentence, or its first or last clause, with every word that carries meaning turned into a slot."""

    where: str
    parts: tuple[str, ...]

    @property
    def kept(self) -> list[str]:
        return [part for part in self.parts if part not in {_SLOT, ","}]

    def is_distinct(self) -> bool:
        """Whether enough is left to recognize. "the ... of the ..." alone is just English."""
        slots = self.parts.count(_SLOT)
        if not self.where:
            return len(self.kept) >= 4 and slots >= 2
        return len(self.kept) >= 2 and slots >= 1 and any(word not in GLUE for word in self.kept)

    def ordinary_share(self) -> float:
        """The share of sentences that may be built this way. The more fixed words, the fewer."""
        share = 0.02 * 0.5 ** (len(self.kept) - 2) if self.where else 0.003 * 0.6 ** (len(self.kept) - 4)
        return max(_SMALLEST_SHARE, share)

    def __str__(self) -> str:
        text = " ".join(self.parts).replace(" ,", ",")
        return f"{text} ({self.where})" if self.where else text


def find_shapes(matcher: Matcher) -> Iterator[Finding]:
    corpus = matcher.corpus
    places: dict[_Outline, list[tuple[int, int]]] = defaultdict(list)
    for sentence, start in zip(corpus.sentences, corpus.sentence_start, strict=True):
        if len(sentence.tokens) in _SENTENCE_LENGTHS:
            for where, low, high in _clauses(sentence):
                places[_Outline(where, _outline(sentence, low, high))].append((start + low, high - low))

    candidates = []
    for outline, runs in places.items():
        if len(runs) < matcher.settings.min_count or not outline.is_distinct():
            continue
        wordings = {tuple(corpus.ids[position : position + length]) for position, length in runs}
        if len(wordings) < max(3, len(runs) / 2):
            continue  # the same words again, which the other checks report
        expected = matcher.allowance(outline.ordinary_share() * len(corpus.sentences))
        score = matcher.score([position for position, _ in runs], expected)
        if score is not None:
            candidates.append((score, outline, runs, expected))

    for _, outline, runs, expected in sorted(candidates, key=lambda c: (-c[0], str(c[1]))):
        left = [run for run in runs if not matcher.is_explained(*run)]
        positions = [position for position, _ in left]
        if matcher.score(positions, expected) is None:
            continue
        for position, length in left:
            matcher.explain([position], length)
        spots = (corpus.spot(*run) for run in left)
        yield matcher.report(Kind.SHAPE, str(outline), corpus.passages_at(positions), expected, _WHY, spots)


def _comma_before(sentence: Sentence, index: int) -> bool:
    return "," in sentence.text[sentence.tokens[index - 1].end : sentence.tokens[index].start]


def _clauses(sentence: Sentence) -> Iterator[tuple[str, int, int]]:
    """The whole sentence, and its first and last clause when commas mark them off."""
    size = len(sentence.tokens)
    yield "", 0, size
    commas = [index for index in range(1, size) if _comma_before(sentence, index)]
    if commas and commas[0] in _CLAUSE_LENGTHS:
        yield "start of sentence", 0, commas[0]
    if commas and size - commas[-1] in _CLAUSE_LENGTHS:
        yield "end of sentence", commas[-1], size


def _outline(sentence: Sentence, low: int, high: int) -> tuple[str, ...]:
    parts: list[str] = []
    for index in range(low, high):
        if index > low and _comma_before(sentence, index):
            parts.append(",")
        word = sentence.tokens[index].word
        if is_function_word(word):
            parts.append(word)
        elif not parts or parts[-1] != _SLOT:
            parts.append(_SLOT)
    return tuple(parts)
