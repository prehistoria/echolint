"""Decide which repeated words are worth reporting, and report each habit once.

The checks propose candidates. The matcher compares each count with its allowance, takes the most surprising first, and
skips whatever an earlier finding already explains.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, replace

from .corpus import Corpus, Spot
from .findings import Finding, Kind
from .settings import Settings
from .stats import surprise

_MINIMUM_RATIO = 2.0  # however large the set, a count must be at least twice its allowance
_SMALLEST_ALLOWANCE = 0.05  # keeps a tiny set from making any repeat look astonishing
_NEARLY_ALWAYS = 0.8  # a neighboring word joins a phrase when it is there this often
_LONGEST_SHOWN = 20  # words

Pattern = tuple[int | None, ...]
"""Word numbers, with None for an open slot."""


@dataclass(frozen=True, slots=True)
class Candidate:
    pattern: Pattern
    positions: list[int]
    expected: float
    score: float


class Matcher:
    def __init__(self, corpus: Corpus, settings: Settings) -> None:
        self.corpus = corpus
        self.settings = settings
        self._explained = bytearray(len(corpus.ids))

    def allowance(self, expected: float) -> float:
        """How many passages may hold something before it counts as unusual, after the profile's tolerance."""
        return max(_SMALLEST_ALLOWANCE, expected * self.settings.tolerance)

    def score(self, positions: Sequence[int], expected: float) -> float | None:
        """How surprising it is to find something at these positions, or None if it is not worth reporting."""
        if len(positions) < self.settings.min_count:
            return None
        passages = self.corpus.passages_at(positions)
        if len(passages) < max(self.settings.min_count, _MINIMUM_RATIO * expected):
            return None
        if len(self.corpus.records_of(passages)) < min(self.settings.min_records, len(self.corpus.records)):
            return None
        score = surprise(len(passages), expected)
        return score if score >= self.settings.min_score else None

    def propose(self, pattern: Pattern, positions: list[int], expected: float) -> Candidate | None:
        score = self.score(positions, expected)
        return None if score is None else Candidate(pattern, positions, expected, score)

    def explain(self, positions: Iterable[int], length: int) -> None:
        """Mark words as covered by a finding."""
        for position in positions:
            self._explained[position : position + length] = b"\x01" * length

    def is_explained(self, position: int, length: int) -> bool:
        """True when a finding already covers at least half of these words."""
        return 2 * sum(self._explained[position : position + length]) >= length

    def pick(self, kind: Kind, candidates: Iterable[Candidate], why: str) -> Iterator[Finding]:
        for candidate in self.choose(kind, candidates):
            yield self.report_pattern(kind, candidate, why)

    def choose(self, kind: Kind, candidates: Iterable[Candidate]) -> Iterator[Candidate]:
        """Take the most surprising candidates first, in their longest useful form, and leave out what they explain."""
        for candidate in sorted(candidates, key=lambda c: (-c.score, -len(c.pattern), c.positions[0])):
            length = len(candidate.pattern)
            left = [p for p in candidate.positions if not self._is_known(kind, p, length)]
            if len(left) < len(candidate.positions) and self.score(left, candidate.expected) is None:
                continue
            pattern, positions = self._grow(candidate, to_left=kind != Kind.OPENER, to_right=kind != Kind.CLOSER)
            self.explain(candidate.positions, length)
            self.explain(positions, len(pattern))
            yield replace(candidate, pattern=pattern, positions=positions)

    def report_pattern(self, kind: Kind, candidate: Candidate, why: str) -> Finding:
        pattern, positions = candidate.pattern, candidate.positions
        text = " ".join("*" if i is None else self.corpus.vocabulary[i] for i in pattern)
        spots = (self.corpus.spot(p, len(pattern)) for p in positions)
        fillers = self._fillers(pattern, positions)
        return self.report(
            kind, text, self.corpus.passages_at(positions), candidate.expected, why, spots, fillers=fillers
        )

    def _is_known(self, kind: Kind, position: int, length: int) -> bool:
        """An opener is known once its first word is, and a closer once its last word is."""
        if kind == Kind.OPENER:
            return bool(self._explained[position])
        if kind == Kind.CLOSER:
            return bool(self._explained[position + length - 1])
        return self.is_explained(position, length)

    def _grow(self, candidate: Candidate, *, to_left: bool, to_right: bool) -> tuple[Pattern, list[int]]:
        """Add the words that nearly always come with a phrase, so the report shows the whole of it."""
        ids = self.corpus.ids
        pattern, positions = candidate.pattern, candidate.positions
        needed = _NEARLY_ALWAYS * len(positions)
        while len(pattern) < _LONGEST_SHOWN:
            options = []
            if to_right:
                word, count = Counter(ids[p + len(pattern)] for p in positions).most_common(1)[0]
                options.append((count, word, True))
            if to_left:
                # Position 0 has nothing before it. Index -1 is the final GAP, which is what "nothing" should read as.
                word, count = Counter(ids[p - 1] for p in positions).most_common(1)[0]
                options.append((count, word, False))
            count, word, on_right = max(options, key=lambda option: option[0])
            if word < 0 or count < needed:
                break
            if on_right:
                positions = [p for p in positions if ids[p + len(pattern)] == word]
                pattern = (*pattern, word)
            else:
                positions = [p - 1 for p in positions if ids[p - 1] == word]
                pattern = (word, *pattern)
        # Glue words left hanging at an open end ("... by the") add nothing.
        while to_right and len(pattern) > len(candidate.pattern) and not self._weight(pattern[-1]):
            pattern = pattern[:-1]
        while to_left and len(pattern) > len(candidate.pattern) and not self._weight(pattern[0]):
            pattern, positions = pattern[1:], [p + 1 for p in positions]
        return pattern, positions

    def _weight(self, word: int | None) -> float:
        return 1.0 if word is None else self.corpus.weights[word]

    def _fillers(self, pattern: Pattern, positions: Iterable[int]) -> tuple[tuple[str, int], ...]:
        if None not in pattern:
            return ()
        slot = pattern.index(None)
        counted = Counter(self.corpus.ids[p + slot] for p in positions)
        return tuple((self.corpus.vocabulary[i], count) for i, count in counted.most_common(6))

    def report(
        self,
        kind: Kind,
        text: str,
        passages: set[int],
        expected: float,
        why: str,
        spots: Iterable[Spot],
        *,
        fillers: tuple[tuple[str, int], ...] = (),
    ) -> Finding:
        """Build a finding. ``why`` may use {share}, the share of passages, and {amount}, the allowance in words."""
        share = len(passages) / len(self.corpus.passage_record)
        return Finding(
            kind=kind,
            text=text,
            count=len(passages),
            records=len(self.corpus.records_of(passages)),
            total_records=len(self.corpus.records),
            expected=expected,
            score=surprise(len(passages), expected),
            why=why.replace("{share}", percent(share)).replace("{amount}", _amount(expected)),
            examples=self.corpus.examples(spots),
            fillers=fillers,
        )


def percent(share: float) -> str:
    if share >= 0.1:
        return f"{share:.0%}"
    return f"{share:.1%}" if share >= 0.001 else "under 0.1%"


def _amount(expected: float) -> str:
    if expected < 1:
        return "less than once"
    return "about once" if expected < 1.5 else f"about {expected:,.0f} times"
