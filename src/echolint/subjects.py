"""Tell names of things ("king size bed") from ways of speaking ("everything you need").

Both repeat, but only the second is a habit. A set of hotel rooms has to mention the bed. The test goes by form: a name
is a run of plain words with no pronoun, no verb and no praise in it. It is meant to be cautious, because calling a
habit a name is the worse mistake.
"""

from __future__ import annotations

from collections import Counter
from itertools import pairwise

from .corpus import Corpus
from .matcher import Pattern
from .wordlists import GLUE, LIGHT, VAGUE

_JOINERS = frozenset("and or of in on off to".split())  # "washer and dryer", "off street parking", "end to end"
_OWNERS = frozenset("your our".split())
_BEFORE_VERBS = frozenset("to you we they i can could will would should may might must please".split())
_VERB_SHARE = 0.3  # a word that follows one of those this often is mostly used as a verb


class SubjectTerms:
    def __init__(self, corpus: Corpus) -> None:
        self._corpus = corpus
        self._before_verbs = {corpus.numbers[word] for word in _BEFORE_VERBS if word in corpus.numbers}
        self._after_those: Counter[int] | None = None

    def __contains__(self, pattern: Pattern) -> bool:
        words = [None if number is None else self._corpus.vocabulary[number] for number in pattern]
        if words[0] in _OWNERS and len(words) > 2:
            words, pattern = words[1:], pattern[1:]  # "your credit score"
        # "price of the stock" is as much a name as "stock price"
        kept = [i for i, word in enumerate(words) if not (word == "the" and i and words[i - 1] in _JOINERS)]
        words, pattern = [words[i] for i in kept], tuple(pattern[i] for i in kept)
        fixed = [word for word in words if word is not None]
        if len(fixed) < 2 or fixed[-1] in _JOINERS or fixed[0] in _JOINERS - {"off"}:
            return False
        if fixed[0].endswith(("ed", "ing")) and fixed[1] in _JOINERS - {"and", "or"}:
            return False  # "based on the idea"
        if any(word in VAGUE or word.endswith("ly") for word in fixed):
            return False
        if any(word in GLUE or word in LIGHT for word in fixed if word not in _JOINERS):
            return False
        return not any(self._is_verb(number) for number in pattern if number is not None)

    def _is_verb(self, number: int) -> bool:
        """Judge by the words that come before it in this very text, so no dictionary is needed."""
        if self._after_those is None:
            ids = self._corpus.ids
            self._after_those = Counter(second for first, second in pairwise(ids) if first in self._before_verbs)
        word = self._corpus.vocabulary[number]
        return word not in _JOINERS and self._after_those[number] > _VERB_SHARE * self._corpus.frequency[number]
