"""What a scan returns."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from enum import StrEnum


class Kind(StrEnum):
    SENTENCE = "sentence"
    OPENER = "opener"
    CLOSER = "closer"
    PHRASE = "phrase"
    VARIATION = "variation"
    SHAPE = "shape"
    CLAUSE = "clause"
    RULE = "rule"


@dataclass(frozen=True, slots=True)
class Example:
    """Where a repetition was found. ``before``, ``match`` and ``after`` are pieces of the original sentence."""

    record_id: str
    before: str
    match: str
    after: str


@dataclass(frozen=True, slots=True)
class Finding:
    kind: Kind
    text: str
    """The repeated wording in lower case, or the name of the rule."""
    count: int
    """How many passages (paragraphs, list items or short records) hold it."""
    records: int
    """How many different records hold it: the spread."""
    total_records: int
    expected: float
    """How many passages could be expected to hold something like it."""
    score: float
    why: str
    section: str = ""
    examples: tuple[Example, ...] = ()
    fillers: tuple[tuple[str, int], ...] = ()
    """For variations: the words found in the open slot, most common first."""
    advice: str = ""
    """For rules: what is wrong and what to do about it."""
    is_subject: bool = False
    """The phrase probably names something the texts are about, such as "king size bed", so it is not a habit."""

    @property
    def share(self) -> float:
        return self.records / self.total_records if self.total_records else 0.0

    @property
    def fingerprint(self) -> str:
        raw = "\x1f".join((self.section, self.kind, self.text))
        return hashlib.sha256(raw.encode()).hexdigest()[:16]


@dataclass(frozen=True, slots=True)
class SetAside:
    """Repetition that looks wanted, and the reason it was not reported."""

    text: str
    records: int
    reason: str


@dataclass(frozen=True, slots=True)
class Section:
    """One group of texts that were counted together, such as a column or a folder."""

    name: str
    profile: str
    records: int
    words: int
    findings: tuple[Finding, ...] = ()
    set_aside: tuple[SetAside, ...] = ()


@dataclass(frozen=True, slots=True)
class Report:
    sections: tuple[Section, ...] = ()

    @property
    def findings(self) -> list[Finding]:
        return [f for section in self.sections for f in section.findings]

    @property
    def habits(self) -> list[Finding]:
        """The findings without the ones that only name what the texts are about."""
        return [f for f in self.findings if not f.is_subject]
