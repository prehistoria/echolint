"""What a scan returns."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

KIND_LABELS = {
    "sentence": "SENTENCE",
    "opener": "OPENER",
    "closer": "CLOSER",
    "phrase": "PHRASE",
    "variation": "VARIATIONS",
    "shape": "SHAPE",
    "rule": "RULE",
    "clause": "NEAR MATCH",
}


@dataclass(frozen=True, slots=True)
class Example:
    """Where a repetition was found. ``before``, ``match`` and ``after`` are pieces of the original sentence."""

    record_id: str
    before: str
    match: str
    after: str


@dataclass(frozen=True, slots=True)
class Finding:
    kind: str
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
    passages: int
    words: int
    findings: tuple[Finding, ...] = ()
    set_aside: tuple[SetAside, ...] = ()


@dataclass(frozen=True, slots=True)
class Report:
    sections: tuple[Section, ...] = field(default_factory=tuple)

    @property
    def findings(self) -> list[Finding]:
        return [f for section in self.sections for f in section.findings]
