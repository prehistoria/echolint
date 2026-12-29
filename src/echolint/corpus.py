"""One group of records laid out as a flat list of word numbers, which is what makes counting fast."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence

from .findings import Example, SetAside
from .records import Record
from .settings import Settings
from .text import Passage, Sentence, split_passages, words
from .wordlists import CALENDAR, weight

GAP = -1  # between sentences
MASKED = -2  # allowed or boilerplate words

_DEFINED = (
    re.compile(
        r"[\"\u201c]([A-Z][^\"\u201d]{1,60})[\"\u201d]\s*(?:means\b|shall mean\b|has the meaning\b|refers to\b)"
    ),
    re.compile(r"\((?:(?:the|each|an?|collectively|together)[ ,]*)*[\"\u201c]([A-Z][^\"\u201d]{1,60})[\"\u201d]\s*\)"),
)

Pattern = tuple[str | None, ...]


class Corpus:
    def __init__(self, records: Sequence[Record], settings: Settings) -> None:
        self.records = records
        self.settings = settings
        self.set_aside: list[SetAside] = []
        self.defined_terms: set[tuple[str, ...]] = set()

        parsed = [split_passages(r.text, markdown=r.markdown) for r in records]
        self.word_total = sum(len(s.tokens) for ps in parsed for p in ps for s in p.sentences)
        parsed = self._drop_marked_boilerplate(parsed)
        parsed = self._drop_shared_sentences(parsed)

        self.sentences: list[Sentence] = []
        self.sentence_passage: list[int] = []
        self.sentence_start: list[int] = []
        self.passage_record: list[int] = []
        self.passage_line: list[int] = []
        self.passage_sentences: list[tuple[int, int]] = []

        self.vocabulary: list[str] = []
        self.ids: list[int] = []
        self.position_sentence: list[int] = []
        numbers: dict[str, int] = {}
        for record_index, passages in enumerate(parsed):
            for passage in passages:
                first = len(self.sentences)
                for sentence in passage.sentences:
                    self.sentence_passage.append(len(self.passage_record))
                    self.sentence_start.append(len(self.ids))
                    for token in sentence.tokens:
                        number = numbers.get(token.word)
                        if number is None:
                            number = numbers[token.word] = len(self.vocabulary)
                            self.vocabulary.append(token.word)
                        self.ids.append(number)
                        self.position_sentence.append(len(self.sentences))
                    self.ids.append(GAP)
                    self.position_sentence.append(-1)
                    self.sentences.append(sentence)
                self.passage_record.append(record_index)
                self.passage_line.append(passage.line)
                self.passage_sentences.append((first, len(self.sentences)))

        self.frequency = Counter(self.ids)
        self.names = self._find_names() if settings.ignore_names else set()
        self.weights = [0.0 if i in self.names else weight(w) for i, w in enumerate(self.vocabulary)]
        self._mask_allowed(numbers)

    # Counting helpers

    @property
    def passage_total(self) -> int:
        return len(self.passage_record)

    def passages_at(self, starts: Iterable[int]) -> set[int]:
        return {self.sentence_passage[self.position_sentence[s]] for s in starts}

    def records_in(self, passages: Iterable[int]) -> set[int]:
        return {self.passage_record[p] for p in passages}

    def spell(self, ids: Sequence[int]) -> str:
        return " ".join(self.vocabulary[i] for i in ids)

    def where(self, passage: int) -> str:
        record = self.records[self.passage_record[passage]]
        return f"{record.path}:{self.passage_line[passage]}" if record.path else record.id

    def example(self, sentence_index: int, start: int, end: int, *, room: int = 48) -> Example:
        """Quote part of a sentence, given character positions, with a little of what surrounds it."""
        text = self.sentences[sentence_index].text
        before, after = text[:start], text[end:]
        if len(before) > room:
            before = "..." + before[-room:].split(" ", 1)[-1]
        if len(after) > room:
            after = after[:room].rsplit(" ", 1)[0] + "..."
        return Example(self.where(self.sentence_passage[sentence_index]), before, text[start:end], after)

    def examples_at(self, starts: Iterable[int], length: int, limit: int = 3) -> tuple[Example, ...]:
        """Up to ``limit`` examples, each from a different record."""
        out: list[Example] = []
        seen: set[int] = set()
        for start in starts:
            index = self.position_sentence[start]
            record = self.passage_record[self.sentence_passage[index]]
            if record in seen:
                continue
            seen.add(record)
            first = start - self.sentence_start[index]
            tokens = self.sentences[index].tokens
            out.append(self.example(index, tokens[first].start, tokens[first + length - 1].end))
            if len(out) == limit:
                break
        return tuple(out)

    # What to leave out

    def _drop_marked_boilerplate(self, parsed: list[list[Passage]]) -> list[list[Passage]]:
        entries = self.settings.boilerplate
        if not entries:
            return parsed
        expressions = [(e, re.compile(e[3:])) for e in entries if e.startswith("re:")]
        exact = {tuple(words(s)): e for e in entries if not e.startswith("re:") for s in _sentences_of(e)}
        used: dict[str, set[int]] = defaultdict(set)

        def keep(sentence: Sentence, record: int) -> bool:
            entry = exact.get(tuple(t.word for t in sentence.tokens))
            if entry is None:
                entry = next((e for e, expression in expressions if expression.search(sentence.text)), None)
            if entry is not None:
                used[entry].add(record)
            return entry is None

        kept = _filter(parsed, keep)
        self.set_aside += [SetAside(e, len(r), "marked as boilerplate in your settings") for e, r in used.items()]
        return kept

    def _drop_shared_sentences(self, parsed: list[list[Passage]]) -> list[list[Passage]]:
        """Drop whole sentences that a large share of the records hold word for word: footers, notices, templates."""
        where: dict[tuple[str, ...], set[int]] = defaultdict(set)
        original: dict[tuple[str, ...], str] = {}
        for record, passages in enumerate(parsed):
            for passage in passages:
                for sentence in passage.sentences:
                    if len(sentence.tokens) >= 4:
                        key = tuple(t.word for t in sentence.tokens)
                        where[key].add(record)
                        original.setdefault(key, sentence.text)
        needed = max(5, self.settings.planned_share * len(parsed))
        shared = {key for key, found in where.items() if len(found) >= needed}
        if not shared:
            return parsed
        for key in sorted(shared, key=lambda k: -len(where[k])):
            share = len(where[key]) / len(parsed)
            reason = f"the same sentence is in {share:.0%} of records, so it looks like boilerplate"
            self.set_aside.append(SetAside(original[key], len(where[key]), reason))
        return _filter(parsed, lambda sentence, _: tuple(t.word for t in sentence.tokens) not in shared)

    def _find_names(self) -> set[int]:
        """Words that are nearly always capitalized in the middle of a sentence: people, places, brands."""
        middle: Counter[int] = Counter()
        capital: Counter[int] = Counter()
        for sentence, start in zip(self.sentences, self.sentence_start, strict=True):
            rest = sentence.tokens[1:]
            if not rest or sum(t.capital for t in rest) > 0.5 * len(rest):
                continue  # Title Case and headlines say nothing about names
            for offset, token in enumerate(rest, 1):
                number = self.ids[start + offset]
                middle[number] += 1
                capital[number] += token.capital
        return {
            n
            for n, count in capital.items()
            if count and count >= 0.8 * middle[n] and self.vocabulary[n] not in CALENDAR
        }

    def _mask_allowed(self, numbers: dict[str, int]) -> None:
        wanted: list[tuple[str, Pattern, str]] = [
            (entry, _pattern_of(entry), "on the allow list") for entry in self.settings.allow
        ]
        if self.settings.defined_terms:
            for record in self.records:
                for expression in _DEFINED:
                    self.defined_terms.update(words(m) for m in expression.findall(record.text))
            wanted += [(" ".join(term), term, "a defined term") for term in sorted(self.defined_terms)]
        by_first: dict[int, list[tuple[str, list[int | None], str]]] = defaultdict(list)
        for entry, pattern, reason in wanted:
            if pattern and pattern[0] is not None and all(w is None or w in numbers for w in pattern):
                numbered = [None if w is None else numbers[w] for w in pattern]
                by_first[numbers[pattern[0]]].append((entry, numbered, reason))
        if not by_first:
            return
        used: dict[tuple[str, str], set[int]] = defaultdict(set)
        masked: list[tuple[int, int]] = []
        for position, number in enumerate(self.ids):
            for entry, ids, reason in by_first.get(number, ()):
                found = self.ids[position : position + len(ids)]
                if len(found) != len(ids):
                    continue
                if all(f >= 0 and i in (None, f) for i, f in zip(ids, found, strict=True)):
                    masked.append((position, position + len(ids)))
                    used[entry, reason] |= self.records_in(self.passages_at([position]))
        for start, end in masked:
            self.ids[start:end] = [MASKED] * (end - start)
        ranked = sorted(used.items(), key=lambda item: (-len(item[1]), item[0]))
        self.set_aside += [SetAside(entry, len(found), reason) for (entry, reason), found in ranked if len(found) > 1]


def _sentences_of(entry: str) -> list[str]:
    return [s.text for p in split_passages(entry) for s in p.sentences]


def _pattern_of(entry: str) -> Pattern:
    """Words to match, with None for each ``*`` (any one word)."""
    out: list[str | None] = []
    for index, part in enumerate(entry.split("*")):
        if index:
            out.append(None)
        out += words(part)
    return tuple(out)


def _filter(parsed: list[list[Passage]], keep: Callable[[Sentence, int], bool]) -> list[list[Passage]]:
    out: list[list[Passage]] = []
    for record, passages in enumerate(parsed):
        kept = []
        for passage in passages:
            sentences = tuple(s for s in passage.sentences if keep(s, record))
            if sentences:
                kept.append(Passage(sentences, passage.line))
        out.append(kept)
    return out
