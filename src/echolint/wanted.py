"""Take out the repetition that is there on purpose, and keep a note of what was taken out and why."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

from .corpus import Corpus
from .findings import SetAside
from .records import Record
from .settings import Settings
from .text import Passage, Sentence, split_passages, words

_SHORTEST_NOTICE = 4  # words
_FEWEST_RECORDS = 5  # below this, a shared sentence is not enough to call something boilerplate

# "Supplier" means ..., and (the "Supplier")
_DEFINITIONS = (
    re.compile(
        r"[\"\u201c]([A-Z][^\"\u201d]{1,60})[\"\u201d]\s*(?:means\b|shall mean\b|has the meaning\b|refers to\b)"
    ),
    re.compile(r"\((?:(?:the|each|an?|collectively|together)[ ,]*)*[\"\u201c]([A-Z][^\"\u201d]{1,60})[\"\u201d]\s*\)"),
)

Document = list[Passage]


@dataclass(frozen=True, slots=True)
class Prepared:
    corpus: Corpus
    word_total: int
    defined_terms: frozenset[str]
    set_aside: tuple[SetAside, ...]


def prepare(records: Sequence[Record], settings: Settings, *, keep_shared: bool = False) -> Prepared:
    """Split the records into words and set aside what may repeat.

    ``keep_shared`` leaves in the sentences that most records have in common, for checks that compare against them.
    """
    documents = [split_passages(record.text, markdown=record.markdown) for record in records]
    word_total = sum(len(s.tokens) for document in documents for passage in document for s in passage.sentences)
    set_aside: list[SetAside] = []
    if settings.boilerplate:
        documents = _drop_marked(documents, settings.boilerplate, set_aside)
    if not keep_shared:
        documents = _drop_shared(documents, settings.planned_share, set_aside)
    corpus = Corpus(records, documents, ignore_names=settings.ignore_names)
    terms = _defined_terms(records) if settings.defined_terms else []
    entries = [(entry, "on the allow list") for entry in settings.allow] + [(term, "a defined term") for term in terms]
    _mask_allowed(corpus, entries, set_aside)
    return Prepared(corpus, word_total, frozenset(w for term in terms for w in term.split()), tuple(set_aside))


def _key(sentence: Sentence) -> tuple[str, ...]:
    return tuple(token.word for token in sentence.tokens)


def _keep(documents: Iterable[Document], wanted: Callable[[int, Sentence], bool]) -> list[Document]:
    """Copy the documents with only the sentences that pass."""
    out = []
    for number, document in enumerate(documents):
        kept = ((tuple(s for s in passage.sentences if wanted(number, s)), passage.line) for passage in document)
        out.append([Passage(sentences, line) for sentences, line in kept if sentences])
    return out


def _drop_marked(documents: list[Document], entries: Sequence[str], set_aside: list[SetAside]) -> list[Document]:
    """Drop the sentences that the settings call boilerplate."""
    patterns = [(entry, re.compile(entry[3:])) for entry in entries if entry.startswith("re:")]
    exact = {
        _key(sentence): entry
        for entry in entries
        if not entry.startswith("re:")
        for passage in split_passages(entry)
        for sentence in passage.sentences
    }
    found: dict[str, set[int]] = defaultdict(set)

    def is_wanted(document: int, sentence: Sentence) -> bool:
        entry = exact.get(_key(sentence)) or next((e for e, p in patterns if p.search(sentence.text)), None)
        if entry is not None:
            found[entry].add(document)
        return entry is None

    kept = _keep(documents, is_wanted)
    set_aside += [
        SetAside(entry, len(where), "marked as boilerplate in your settings") for entry, where in found.items()
    ]
    return kept


def _drop_shared(documents: list[Document], planned_share: float, set_aside: list[SetAside]) -> list[Document]:
    """Drop whole sentences that a large share of the records have word for word: footers, notices, templates."""
    where: dict[tuple[str, ...], set[int]] = defaultdict(set)
    original: dict[tuple[str, ...], str] = {}
    for number, document in enumerate(documents):
        for sentence in (s for passage in document for s in passage.sentences):
            if len(sentence.tokens) >= _SHORTEST_NOTICE:
                key = _key(sentence)
                where[key].add(number)
                original.setdefault(key, sentence.text)
    needed = max(_FEWEST_RECORDS, planned_share * len(documents))
    shared = sorted((key for key, found in where.items() if len(found) >= needed), key=lambda key: -len(where[key]))
    if not shared:
        return documents
    for key in shared:
        share = len(where[key]) / len(documents)
        reason = f"the same sentence is in {share:.0%} of records, so it looks like boilerplate"
        set_aside.append(SetAside(original[key], len(where[key]), reason))
    dropped = set(shared)
    return _keep(documents, lambda _, sentence: _key(sentence) not in dropped)


def _defined_terms(records: Iterable[Record]) -> list[str]:
    found = {" ".join(words(term)) for r in records for pattern in _DEFINITIONS for term in pattern.findall(r.text)}
    return sorted(term for term in found if term)


def _mask_allowed(corpus: Corpus, entries: Iterable[tuple[str, str]], set_aside: list[SetAside]) -> None:
    """Mask every use of the allowed phrases. ``*`` in a phrase stands for any one word."""
    by_first_word: dict[int, list[tuple[tuple[str, str], list[int | None]]]] = defaultdict(list)
    for entry in entries:
        pattern = _pattern(entry[0])
        if pattern and pattern[0] is not None and all(w is None or w in corpus.numbers for w in pattern):
            numbers = [None if w is None else corpus.numbers[w] for w in pattern]
            by_first_word[corpus.numbers[pattern[0]]].append((entry, numbers))
    if not by_first_word:
        return
    found: dict[tuple[str, str], list[int]] = defaultdict(list)
    spans = []
    for position, number in enumerate(corpus.ids):
        for entry, numbers in by_first_word.get(number, ()):
            here = corpus.ids[position : position + len(numbers)]
            if len(here) == len(numbers) and all(h >= 0 and n in (None, h) for n, h in zip(numbers, here, strict=True)):
                found[entry].append(position)
                spans.append((position, position + len(numbers)))
    corpus.mask(spans)
    counted = [
        SetAside(text, len(corpus.records_of(corpus.passages_at(positions))), reason)
        for (text, reason), positions in found.items()
    ]
    set_aside += sorted((item for item in counted if item.records > 1), key=lambda item: (-item.records, item.text))


def _pattern(entry: str) -> list[str | None]:
    out: list[str | None] = []
    for index, part in enumerate(entry.split("*")):
        if index:
            out.append(None)
        out += words(part)
    return out
