"""The checks, in the order they run. An earlier check gets to explain a repeat before a later one sees it."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping

from ..findings import Finding
from ..matcher import Matcher
from .edges import find_closers, find_openers
from .phrases import find_phrases
from .sentences import find_sentences
from .shapes import find_shapes

Check = Callable[[Matcher], Iterator[Finding]]

REPETITION_CHECKS: Mapping[str, Check] = {
    "sentences": find_sentences,
    "openers": find_openers,
    "closers": find_closers,
    "phrases": find_phrases,
    "shapes": find_shapes,
}
