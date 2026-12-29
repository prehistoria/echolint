"""A set of records laid out as one flat list of word numbers, which is what makes counting fast.

Every word gets a number. ``ids`` holds the numbers of all words in reading order, with ``GAP`` after each sentence so
that no phrase can run from one sentence into the next. A *position* is an index into ``ids``.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence

from .findings import Example
from .records import Record
from .text import Passage, Sentence
from .wordlists import CALENDAR, weight

GAP = -1
MASKED = -2
"""Stands in for a word that is allowed to repeat. Like a gap, it cannot be part of a finding."""

Spot = tuple[int, int, int]
"""Part of a sentence: its index, then the first and last character."""

_CONTEXT = 48  # characters shown on each side of a quoted match


class Corpus:
    def __init__(
        self, records: Sequence[Record], documents: Sequence[Sequence[Passage]], *, ignore_names: bool
    ) -> None:
        self.records = records
        self.sentences: list[Sentence] = []
        self.sentence_start: list[int] = []
        self.sentence_passage: list[int] = []
        self.passage_record: list[int] = []
        self.passage_line: list[int] = []
        self.passage_sentences: list[range] = []
        self.vocabulary: list[str] = []
        self.numbers: dict[str, int] = {}
        self.ids: list[int] = []
        self.position_sentence: list[int] = []

        for record, passages in enumerate(documents):
            for passage in passages:
                self._add(record, passage)
        self.frequency = Counter(i for i in self.ids if i >= 0)
        self.word_count = self.frequency.total()
        self.names = self._find_names() if ignore_names else frozenset[int]()
        self.weights = [0.0 if i in self.names else weight(word) for i, word in enumerate(self.vocabulary)]

    def _add(self, record: int, passage: Passage) -> None:
        first = len(self.sentences)
        for sentence in passage.sentences:
            self.sentence_start.append(len(self.ids))
            self.sentence_passage.append(len(self.passage_record))
            for token in sentence.tokens:
                number = self.numbers.setdefault(token.word, len(self.vocabulary))
                if number == len(self.vocabulary):
                    self.vocabulary.append(token.word)
                self.ids.append(number)
            self.ids.append(GAP)
            self.position_sentence += [len(self.sentences)] * (len(sentence.tokens) + 1)
            self.sentences.append(sentence)
        self.passage_record.append(record)
        self.passage_line.append(passage.line)
        self.passage_sentences.append(range(first, len(self.sentences)))

    def _find_names(self) -> frozenset[int]:
        """Words that are nearly always capitalized in the middle of a sentence: people, places, brands."""
        seen: Counter[int] = Counter()
        capitals: Counter[int] = Counter()
        for sentence, start in zip(self.sentences, self.sentence_start, strict=True):
            rest = sentence.tokens[1:]
            if sum(token.capital for token in rest) > 0.5 * len(rest):
                continue  # Title Case and headlines say nothing about names
            for position, token in enumerate(rest, start + 1):
                seen[self.ids[position]] += 1
                capitals[self.ids[position]] += token.capital
        return frozenset(
            number
            for number, count in capitals.items()
            if count and count >= 0.8 * seen[number] and self.vocabulary[number] not in CALENDAR
        )

    def mask(self, spans: Iterable[tuple[int, int]]) -> None:
        """Take words out of the count, given pairs of positions."""
        for start, end in spans:
            self.ids[start:end] = [MASKED] * (end - start)

    def passages_at(self, positions: Iterable[int]) -> set[int]:
        return {self.sentence_passage[self.position_sentence[p]] for p in positions}

    def records_of(self, passages: Iterable[int]) -> set[int]:
        return {self.passage_record[p] for p in passages}

    def spell(self, ids: Iterable[int]) -> str:
        return " ".join(self.vocabulary[i] for i in ids)

    def spot(self, position: int, length: int) -> Spot:
        """Where a run of words sits in its sentence."""
        index = self.position_sentence[position]
        first = position - self.sentence_start[index]
        tokens = self.sentences[index].tokens
        return index, tokens[first].start, tokens[first + length - 1].end

    def quote(self, spot: Spot) -> Example:
        """Quote part of a sentence with a little of what surrounds it."""
        index, start, end = spot
        text = self.sentences[index].text
        before, after = text[:start], text[end:]
        if len(before) > _CONTEXT:
            before = "..." + before[-_CONTEXT:].split(" ", 1)[-1]
        if len(after) > _CONTEXT:
            after = after[:_CONTEXT].rsplit(" ", 1)[0] + "..."
        passage = self.sentence_passage[index]
        record = self.records[self.passage_record[passage]]
        where = f"{record.path}:{self.passage_line[passage]}" if record.path else record.id
        return Example(where, before, text[start:end], after)

    def examples(self, spots: Iterable[Spot], limit: int = 3) -> tuple[Example, ...]:
        """Quote the first few spots, each from a different record."""
        chosen: dict[int, Spot] = {}
        for spot in spots:
            chosen.setdefault(self.passage_record[self.sentence_passage[spot[0]]], spot)
            if len(chosen) == limit:
                break
        return tuple(self.quote(spot) for spot in chosen.values())
