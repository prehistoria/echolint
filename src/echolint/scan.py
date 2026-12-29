"""Find repetition across a set of records."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, replace

from .clauses import near_matches
from .config import Config
from .corpus import Corpus
from .findings import Example, Finding, Report, Section
from .records import Record
from .rules import rules_for
from .settings import Settings
from .stats import surprise
from .text import Sentence
from .wordlists import GLUE as _PLAIN_GLUE
from .wordlists import is_function_word

# How often ordinary writing repeats itself, before the profile's tolerance is applied. These were set by scanning
# text written by people (see "How the limits were chosen" in the README) and are meant to be adjusted.
_LONGER_PHRASE = 0.6  # each word past three makes a chance repeat this much less likely
_VARIATION_RATE = 3.0  # an open slot gives a phrase more ways to match
_SENTENCE_RATE = 0.0002  # share of sentences, for one of four words
_LONGER_SENTENCE = 0.7
_LONGEST_SHOWN = 20  # words
_OPENER_SHARE = 0.02  # share of passages that start with the same two words
_CLOSER_SHARE = 0.01  # share of passages that end with the same two words
_LONGER_EDGE = 0.5  # each word past two halves it
_MINIMUM_RATIO = 2.0  # however large the set, a count must be at least twice the allowance

_SLOT = "\u2026"


def scan(records: Iterable[Record], config: Config | Settings | None = None) -> Report:
    """Scan records and return the repetition found, one section per column or folder rule."""
    chosen = Config() if config is None else config
    groups: dict[str, tuple[Settings, list[Record]]] = {}
    for record in records:
        name, settings = (record.field, chosen) if isinstance(chosen, Settings) else chosen.scope_for(record)
        groups.setdefault(name, (settings, []))[1].append(record)
    return Report(tuple(_scan_group(name, settings, group) for name, (settings, group) in groups.items()))


def _scan_group(name: str, settings: Settings, records: Sequence[Record]) -> Section:
    corpus = Corpus(records, settings)
    finder = _Finder(corpus, settings)
    findings: list[Finding] = []
    if corpus.passage_total:
        if "sentences" in settings.checks:
            findings += finder.sentences()
        if "openers" in settings.checks:
            findings += finder.edges("opener")
        if "closers" in settings.checks:
            findings += finder.edges("closer")
        if "phrases" in settings.checks:
            findings += finder.phrases()
        if "shapes" in settings.checks:
            findings += finder.shapes()
        findings += finder.rules()
        if "clauses" in settings.checks:
            # Clauses are compared with the shared wording that the other checks set aside.
            whole = corpus if settings.planned_share > 1 else Corpus(records, replace(settings, planned_share=2.0))
            findings += near_matches(whole, settings.clause_similarity)
    findings.sort(key=lambda f: (-f.score, -f.count, f.kind, f.text))
    return Section(
        name=name,
        profile=settings.profile,
        records=len(records),
        passages=corpus.passage_total,
        words=corpus.word_total,
        findings=tuple(replace(f, section=name) for f in findings),
        set_aside=tuple(corpus.set_aside),
    )


@dataclass(slots=True)
class _Candidate:
    """A run of words, with None for an open slot, and every place it starts."""

    pattern: tuple[int | None, ...]
    starts: list[int]
    expected: float
    score: float


class _Finder:
    def __init__(self, corpus: Corpus, settings: Settings) -> None:
        self.corpus = corpus
        self.settings = settings
        self.covered = bytearray(len(corpus.ids))
        self.words = max(1, sum(1 for i in corpus.ids if i >= 0))

    # Judging

    def _score(self, starts: Iterable[int], expected: float) -> float:
        """The surprise score, or 0 when the count or the spread is too small to report."""
        passages = self.corpus.passages_at(starts)
        return self._judge(passages, expected)

    def _judge(self, passages: set[int], expected: float) -> float:
        count = len(passages)
        if count < self.settings.min_count or count < _MINIMUM_RATIO * expected:
            return 0.0
        spread_needed = min(self.settings.min_records, len(self.corpus.records))
        if len(self.corpus.records_in(passages)) < spread_needed:
            return 0.0
        score = surprise(count, expected)
        return score if score >= self.settings.min_score else 0.0

    def _pick(self, kind: str, candidates: list[_Candidate], grow: tuple[bool, bool]) -> Iterator[Finding]:
        """Take the most surprising first and skip what it already explains, so one habit is reported once."""
        candidates.sort(key=lambda c: (-c.score, -len(c.pattern), c.starts[0]))
        for candidate in candidates:
            length = len(candidate.pattern)
            left = [s for s in candidate.starts if not self._explained(kind, s, length)]
            if not left or (len(left) < len(candidate.starts) and not self._score(left, candidate.expected)):
                continue
            pattern, starts = self._grow(candidate, *grow)
            for run_length, run_starts in ((length, candidate.starts), (len(pattern), starts)):
                for s in run_starts:
                    self.covered[s : s + run_length] = b"\x01" * run_length
            yield self._finding(kind, pattern, starts, candidate)

    def _explained(self, kind: str, start: int, length: int) -> bool:
        """An edge is explained once its outermost word is. Anything else, once half of its words are."""
        if kind == "opener":
            return bool(self.covered[start])
        if kind == "closer":
            return bool(self.covered[start + length - 1])
        return sum(self.covered[start : start + length]) * 2 >= length

    def _grow(self, candidate: _Candidate, to_left: bool, to_right: bool) -> tuple[tuple[int | None, ...], list[int]]:
        """Add neighboring words that nearly always come with the phrase, so the report shows the whole of it."""
        ids = self.corpus.ids
        pattern, starts = candidate.pattern, candidate.starts
        needed = 0.8 * len(starts)
        while len(pattern) < _LONGEST_SHOWN:
            best: tuple[int, int, bool] | None = None
            for wanted, step in ((to_right, len(pattern)), (to_left, -1)):
                if wanted:
                    near = Counter(ids[s + step] for s in starts if 0 <= s + step < len(ids))
                    word, count = near.most_common(1)[0] if near else (-1, 0)
                    if word >= 0 and count >= needed and (best is None or count > best[1]):
                        best = (word, count, step > 0)
            if best is None:
                break
            word, _, on_right = best
            if on_right:
                starts = [s for s in starts if ids[s + len(pattern)] == word]
                pattern = (*pattern, word)
            else:
                starts = [s - 1 for s in starts if s > 0 and ids[s - 1] == word]
                pattern = (word, *pattern)
        # Glue words left hanging at an open end ("... by the") add nothing.
        while len(pattern) > len(candidate.pattern) and to_right and not self._weight(pattern[-1]):
            pattern = pattern[:-1]
        while len(pattern) > len(candidate.pattern) and to_left and not self._weight(pattern[0]):
            pattern, starts = pattern[1:], [s + 1 for s in starts]
        return pattern, starts

    def _weight(self, word: int | None) -> float:
        return 1.0 if word is None else self.corpus.weights[word]

    def _finding(self, kind: str, pattern: tuple[int | None, ...], starts: list[int], candidate: _Candidate) -> Finding:
        corpus = self.corpus
        fillers: tuple[tuple[str, int], ...] = ()
        if None in pattern:
            slot = pattern.index(None)
            counted = Counter(corpus.ids[s + slot] for s in starts)
            fillers = tuple((corpus.vocabulary[i], n) for i, n in counted.most_common(6) if i >= 0)
            kind = "variation"
        text = " ".join("*" if i is None else corpus.vocabulary[i] for i in pattern)
        return self._report(
            kind, text, corpus.passages_at(starts), candidate.expected, candidate.score, starts, len(pattern), fillers
        )

    def _report(
        self,
        kind: str,
        text: str,
        passages: set[int],
        expected: float,
        score: float,
        starts: Sequence[int],
        length: int,
        fillers: tuple[tuple[str, int], ...] = (),
    ) -> Finding:
        records = len(self.corpus.records_in(passages))
        return Finding(
            kind=kind,
            text=text,
            count=len(passages),
            records=records,
            total_records=len(self.corpus.records),
            expected=expected,
            score=score,
            why=_WHY[kind].format(amount=_amount(expected), share=_share(len(passages) / self.corpus.passage_total)),
            examples=self.corpus.examples_at(starts, length),
            fillers=fillers,
        )

    # The checks

    def sentences(self) -> Iterator[Finding]:
        corpus = self.corpus
        places: dict[tuple[int, ...], list[int]] = defaultdict(list)
        for sentence, start in zip(corpus.sentences, corpus.sentence_start, strict=True):
            ids = tuple(corpus.ids[start : start + len(sentence.tokens)])
            if len(ids) >= 4 and min(ids) >= 0 and sum(corpus.weights[i] for i in ids) >= 1:
                places[ids].append(start)
        base = _SENTENCE_RATE * self.settings.tolerance * len(corpus.sentences)
        together: dict[frozenset[int], list[Finding]] = defaultdict(list)
        for ids, starts in places.items():
            expected = max(0.05, base * _LONGER_SENTENCE ** (len(ids) - 4))
            if len(starts) >= self.settings.min_count and (score := self._score(starts, expected)):
                for s in starts:
                    self.covered[s : s + len(ids)] = b"\x01" * len(ids)
                passages = corpus.passages_at(starts)
                finding = self._report("sentence", corpus.spell(ids), passages, expected, score, starts, len(ids))
                together[frozenset(corpus.records_in(passages))].append(finding)
        # Records copied from one another share many sentences. That is one finding, not dozens.
        for found in together.values():
            best = max(found, key=lambda f: (f.score, len(f.text)))
            if len(found) > 1:
                extra = f" These records share {len(found)} whole sentences, so they may be copies of one another."
                best = replace(best, why=best.why + extra)
            yield best

    def edges(self, kind: str) -> Iterator[Finding]:
        """Openers (the first words of a passage) and closers (the last words)."""
        corpus = self.corpus
        opening = kind == "opener"
        places: dict[tuple[int, ...], list[int]] = defaultdict(list)
        for first, last in corpus.passage_sentences:
            index = first if opening else last - 1
            size = len(corpus.sentences[index].tokens)
            start = corpus.sentence_start[index]
            for n in range(1 if opening else 2, min(6, size) + 1):
                at = start if opening else start + size - n
                ids = tuple(corpus.ids[at : at + n])
                if min(ids) >= 0:
                    places[ids].append(at)
        candidates = []
        for ids, starts in places.items():
            if len(starts) < self.settings.min_count or all(i in corpus.names for i in ids):
                continue
            total = sum(corpus.weights[i] for i in ids)
            if opening:
                share = self._opener_share(len(ids), total)
            elif total < 1:
                continue
            else:
                share = _CLOSER_SHARE * _LONGER_EDGE ** (len(ids) - 2)
            expected = max(0.05, share * self.settings.tolerance * corpus.passage_total)
            if score := self._score(starts, expected):
                candidates.append(_Candidate(ids, starts, expected, score))
        yield from self._pick(kind, candidates, (not opening, opening))

    @staticmethod
    def _opener_share(length: int, total_weight: float) -> float:
        if length == 1:
            return 0.02 if total_weight >= 1 else 0.05 if total_weight else 0.15
        share = _OPENER_SHARE * _LONGER_EDGE ** (length - 2)
        return share * 2 if total_weight == 0 else share

    def phrases(self) -> Iterator[Finding]:
        yield from self._pick("phrase", [*self._runs(), *self._variations()], (True, True))

    def _allowance(self, ids: Iterable[int], length: int, rate: float) -> float:
        """The larger of two estimates: ordinary repetition, and these words meeting by chance."""
        chance = float(self.words)
        for i in ids:
            chance *= self.corpus.frequency[i] / self.words
        per_word = rate * self.settings.phrase_rate / 10_000 * _LONGER_PHRASE ** (length - 3)
        return max(chance, per_word * self.words) * self.settings.tolerance

    def _runs(self) -> Iterator[_Candidate]:
        """Exact phrases. A run can only be common if both shorter runs inside it are, which keeps this quick."""
        ids, weights = self.corpus.ids, self.corpus.weights
        least = self.settings.min_count
        frequency = self.corpus.frequency
        current = [i if i >= 0 and frequency[i] >= least else -1 for i in ids]
        for length in range(2, self.settings.max_words + 1):
            places: dict[tuple[int, int], list[int]] = defaultdict(list)
            for position in range(len(current) - 1):
                one, two = current[position], current[position + 1]
                if one >= 0 and two >= 0:
                    places[one, two].append(position)
            current = [-1] * len(ids)
            number = 0
            for starts in places.values():
                if len(starts) < least:
                    continue
                for s in starts:
                    current[s] = number
                number += 1
                if length < self.settings.min_words:
                    continue
                run = tuple(ids[starts[0] : starts[0] + length])
                if not weights[run[0]] or not weights[run[-1]] or sum(weights[i] for i in run) < 2:
                    continue
                expected = self._allowance(run, length, 1.0)
                if score := self._score(starts, expected):
                    yield _Candidate(run, starts, expected, score)
            if not number:
                return

    def _variations(self) -> Iterator[_Candidate]:
        """Phrases with one word that changes: "one quiet corner", "one sunny corner", "one warm corner"."""
        ids, weights = self.corpus.ids, self.corpus.weights
        least = self.settings.min_count
        frequency = self.corpus.frequency
        common = [i >= 0 and frequency[i] >= least for i in ids]
        heavy = [weights[i] if i >= 0 else 0.0 for i in ids]
        # A name is a fair filler ("the best of Rome", "the best of Paris"), though it cannot hold a phrase together.
        fills = [i >= 0 and (weights[i] > 0 or i in self.corpus.names) for i in ids]
        places: dict[tuple[int | None, ...], list[int]] = defaultdict(list)
        for start in range(len(ids) - 2):
            if not common[start] or not heavy[start]:
                continue
            for length in (3, 4, 5):
                end = start + length
                if end > len(ids) or ids[end - 1] < 0:
                    break
                if not common[end - 1]:
                    continue
                total = sum(heavy[start:end])
                for slot in range(start + 1, end - 1):
                    fixed_common = all(common[start:slot]) and all(common[slot + 1 : end])
                    if fixed_common and fills[slot] and total - heavy[slot] >= 1.5:
                        places[(*ids[start:slot], None, *ids[slot + 1 : end])].append(start)
        for pattern, starts in places.items():
            if len(starts) < least:
                continue
            slot = pattern.index(None)
            fillers = Counter(ids[s + slot] for s in starts)
            if len(fillers) < 3 or fillers.most_common(1)[0][1] > 0.7 * len(starts):
                continue
            expected = self._allowance((i for i in pattern if i is not None), len(pattern), _VARIATION_RATE)
            if score := self._score(starts, expected):
                yield _Candidate(pattern, starts, expected, score)

    def shapes(self) -> Iterator[Finding]:
        """Sentences built the same way around different words."""
        corpus = self.corpus
        places: dict[tuple[str, tuple[str, ...]], list[tuple[int, int]]] = defaultdict(list)
        glue_count: dict[tuple[str, tuple[str, ...]], int] = {}
        for index, sentence in enumerate(corpus.sentences):
            if not 4 <= len(sentence.tokens) <= 30:
                continue
            start = corpus.sentence_start[index]
            for part, low, high in _parts(sentence):
                shape, kept, slots, heavy = _outline(sentence, low, high)
                enough = (kept >= 4 and slots >= 2) if part == "whole" else (kept >= 2 and slots >= 1 and heavy)
                if enough:
                    places[part, shape].append((start + low, high - low))
                    glue_count[part, shape] = kept
        candidates = []
        for (part, shape), found in places.items():
            if len(found) < self.settings.min_count:
                continue
            distinct = {tuple(corpus.ids[s : s + n]) for s, n in found}
            if len(distinct) < max(3, len(found) / 2):
                continue
            kept = glue_count[part, shape]
            share = 0.003 * 0.6 ** (kept - 4) if part == "whole" else 0.02 * 0.5 ** (kept - 2)
            expected = max(share, 0.0005) * self.settings.tolerance * len(corpus.sentences)
            if score := self._score([s for s, _ in found], expected):
                candidates.append((score, part, shape, found, expected))
        candidates.sort(key=lambda c: (-c[0], c[1], c[2]))
        for _, part, shape, found, expected in candidates:
            left = [(s, n) for s, n in found if sum(self.covered[s : s + n]) * 2 < n]
            score = self._score([s for s, _ in left], expected) if left else 0.0
            if not score:
                continue
            for s, n in left:
                self.covered[s : s + n] = b"\x01" * n
            passages = corpus.passages_at(s for s, _ in left)
            finding = self._report(
                "shape", _SHAPE_LABEL[part].format(" ".join(shape)), passages, expected, score, [], 0
            )
            examples: list[Example] = []
            seen: set[int] = set()
            for s, n in left:
                record = corpus.passage_record[corpus.sentence_passage[corpus.position_sentence[s]]]
                if record not in seen and len(examples) < 3:
                    seen.add(record)
                    examples += corpus.examples_at([s], n)
            yield replace(finding, examples=tuple(examples))

    def rules(self) -> Iterator[Finding]:
        corpus = self.corpus
        for rule in rules_for(self.settings.rules, self.settings.custom_rules):
            hits = []
            for index, sentence in enumerate(corpus.sentences):
                start = corpus.sentence_start[index]
                for low, high in rule.find(sentence):
                    inside = [k for k, t in enumerate(sentence.tokens) if t.start < high and t.end > low]
                    if inside and all(corpus.ids[start + k] >= 0 for k in inside):
                        hits.append((index, low, high))
            passages = {corpus.sentence_passage[index] for index, _, _ in hits}
            allowed = rule.max_share * corpus.passage_total
            if len(passages) < rule.min_count or len(passages) <= allowed:
                continue
            examples: list[Example] = []
            seen: set[int] = set()
            for index, low, high in hits:
                record = corpus.passage_record[corpus.sentence_passage[index]]
                if record not in seen and len(examples) < 3:
                    seen.add(record)
                    examples.append(corpus.example(index, low, high))
            share = _share(len(passages) / corpus.passage_total)
            limit = f" The limit is {_share(rule.max_share)}." if rule.max_share else ""
            yield Finding(
                kind="rule",
                text=rule.name,
                count=len(passages),
                records=len(corpus.records_in(passages)),
                total_records=len(corpus.records),
                expected=allowed,
                score=surprise(len(passages), max(allowed, 0.05)),
                why=f"{rule.why} Found in {share} of passages.{limit}",
                examples=tuple(examples),
            )


_WHY = {
    "sentence": "The same sentence, word for word. In this much text a repeat could be expected {amount}.",
    "opener": "{share} of passages start this way. In a set this size that could be expected {amount}.",
    "closer": "{share} of passages end this way. In a set this size that could be expected {amount}.",
    "phrase": "In this much text, a phrase like this could be expected {amount}.",
    "variation": "One phrase with a word swapped. In this much text it could be expected {amount}.",
    "shape": "Different words in the same frame. In this much text that could be expected {amount}.",
}
_SHAPE_LABEL = {"whole": "{}", "start": "{} , (start of sentence)", "end": ", {} (end of sentence)"}


def _amount(expected: float) -> str:
    if expected < 1:
        return "less than once"
    if expected < 1.5:
        return "about once"
    return f"about {expected:,.0f} times"


def _share(share: float) -> str:
    return f"{share:.0%}" if share >= 0.1 or share == 0 else f"{share:.1%}"


def _parts(sentence: Sentence) -> Iterator[tuple[str, int, int]]:
    """The whole sentence, and its first and last clause when commas mark them off."""
    size = len(sentence.tokens)
    yield "whole", 0, size
    commas = [k for k in range(1, size) if "," in sentence.text[sentence.tokens[k - 1].end : sentence.tokens[k].start]]
    if commas and 3 <= commas[0] <= 15:
        yield "start", 0, commas[0]
    if commas and 3 <= size - commas[-1] <= 15:
        yield "end", commas[-1], size


def _outline(sentence: Sentence, low: int, high: int) -> tuple[tuple[str, ...], int, int, bool]:
    """Keep the function words and commas, and turn everything else into slots."""
    out: list[str] = []
    kept = slots = 0
    heavy = False
    for k in range(low, high):
        token = sentence.tokens[k]
        if k > low and "," in sentence.text[sentence.tokens[k - 1].end : token.start]:
            out.append(",")
        if is_function_word(token.word):
            out.append(token.word)
            kept += 1
            heavy = heavy or token.word not in _PLAIN_GLUE
        elif not out or out[-1] != _SLOT:
            out.append(_SLOT)
            slots += 1
    return tuple(out), kept, slots, heavy
