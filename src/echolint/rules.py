"""Optional rules for writing habits that are easy to spot by their form.

These are off unless you choose them. They describe habits that are common in AI-written copy, but people write this
way too. A match says nothing about who wrote the text.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass

from .settings import CustomRule
from .text import Sentence
from .wordlists import GLUE, LIGHT

Span = tuple[int, int]
Finder = Callable[[Sentence], Iterator[Span]]


@dataclass(frozen=True, slots=True)
class Rule:
    name: str
    why: str
    find: Finder
    max_share: float
    min_count: int = 3


def _pattern(expression: str) -> Finder:
    compiled = re.compile(expression, re.I)

    def find(sentence: Sentence) -> Iterator[Span]:
        for match in compiled.finditer(sentence.text):
            if match.end() > match.start():
                yield match.span()

    return find


_TAIL = re.compile(
    r",\s+(?:and\s+)?(?:"
    r"(?:with\s+)?no\s+[\w'\u2019 -]+|without\s+[\w'\u2019 -]+|and\s+(?:that|it)\s+[\w'\u2019 -]+|"
    r"(?:making|ensuring|creating|offering|providing|allowing|giving|leaving|adding|bringing|proving)\s+[\w'\u2019 -]+"
    r")[.!]?$",
    re.I,
)


def _tacked_on(sentence: Sentence) -> Iterator[Span]:
    """A short last clause that adds a feeling. One with a number or a name in it is probably a fact, so it is left."""
    match = _TAIL.search(sentence.text)
    if match is None:
        return
    tail = [t for t in sentence.tokens if t.start >= match.start()]
    if 3 <= len(tail) <= 11 and not any(t.capital or t.word[0].isdigit() for t in tail):
        yield tail[0].start, tail[-1].end


_ENDINGS = ("ly", "ed", "ing", "ous", "ful", "ive", "less", "able", "ible", "ic")


def _stacked_nouns(sentence: Sentence) -> Iterator[Span]:
    """Four or more plain words in a row with no joining word. Works from word endings, so it is only a guess."""
    run: list[Span] = []
    previous_end = 0
    for token in (*sentence.tokens, None):
        plain = (
            token is not None
            and not token.capital
            and token.word not in GLUE
            and token.word not in LIGHT
            and not token.word[0].isdigit()
            and not token.word.endswith(_ENDINGS)
        )
        joined = token is not None and (not run or sentence.text[previous_end : token.start] in {" ", "-"})
        if run and not (plain and joined):
            if len(run) >= 4:
                yield run[0][0], run[-1][1]
            run = []
        if plain and token is not None:
            run.append((token.start, token.end))
        previous_end = token.end if token else 0


AI_HABITS = (
    Rule("tacked-on closer", "The sentence ends on a clause that adds a feeling and no fact.", _tacked_on, 0.03),
    Rule("stacked nouns", "Several nouns in a row are hard to read. Say how they relate.", _stacked_nouns, 0.02),
    Rule(
        "contrast",
        "It says what something is not in order to say what it is. State the second half on its own.",
        _pattern(
            r"\brather than\b|\bnot (?:just|only|merely|simply)\b[^.!?]{1,80}?(?:\bbut\b|[,;\u2014-]\s*it['\u2019]s\b)"
            r"|\bmore than just\b"
            r"|\b(?:isn['\u2019]t|is not) (?:just |only |about )[^.!?]{1,60}?[,;\u2014]\s*it['\u2019]s\b"
        ),
        0.02,
    ),
    Rule(
        "hype words",
        "Praise with nothing behind it. Say what makes it good.",
        _pattern(
            r"\b(?:elevate[sd]?|effortless(?:ly)?|seamless(?:ly)?|unparalleled|unforgettable|game[- ]chang(?:er|ing)|"
            r"cutting[- ]edge|next[- ]level|world[- ]class|best[- ]in[- ]class|revolutioni[sz]e[sd]?|supercharge[sd]?|"
            r"stunning|vibrant|nestled|hidden gems?|tapestry|testament to|perfect blend|must[- ]have|transformative|"
            r"unlock(?:s|ed)? (?:the|your)|look no further|takes? [\w ]{1,20} to the next level)\b"
        ),
        0.02,
    ),
    Rule(
        "whether-you're opener",
        "It lists two imaginary readers before it says anything. Start with the fact.",
        _pattern(r"^whether you(?:['\u2019]re| are|['\u2019]ve| have| want| need)\b"),
        0.02,
    ),
    Rule(
        "scene-setting opener",
        "A remark about the world before the subject. Start with the subject.",
        _pattern(r"^in (?:today['\u2019]s|a world|an age|an era|the world of|the realm of)\b"),
        0.01,
    ),
)

RULE_PACKS: Mapping[str, tuple[Rule, ...]] = {"ai-habits": AI_HABITS}


def rules_for(packs: tuple[str, ...], custom: tuple[CustomRule, ...]) -> list[Rule]:
    chosen = [rule for pack in packs for rule in RULE_PACKS[pack]]
    chosen += [Rule(c.name, c.why, _pattern(c.pattern), c.max_share, c.min_count) for c in custom]
    return chosen
