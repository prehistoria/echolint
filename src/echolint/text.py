"""Turn raw text into passages, sentences and words.

A *passage* is a paragraph, a list item or, for short records, the whole record. Openers and closers are read from
passages, and phrases never cross the end of a sentence.
"""

from __future__ import annotations

import html
import re
from collections.abc import Iterator
from dataclasses import dataclass

# Numbers keep their inner commas and points. Hyphenated words are split, so "cast-iron" and "cast iron" match.
_TOKEN = re.compile(r"\d+(?:[.,:]\d+)*(?![^\W\d_])|[^\W_]+(?:['\u2019][^\W\d_]+)*")

_SENTENCE_END = re.compile(r"[.!?\u2026]+[\"'\u201d\u2019)\]]*(?=\s|$)")
_ABBREVIATIONS = frozenset(
    "mr mrs ms dr prof sr jr st vs etc eg ie e.g i.e u.s u.k inc ltd co corp approx dept".split()
)
_BEFORE_A_NUMBER = frozenset("no fig vol sec art est p pp".split())

_OFF = re.compile(r"<!--\s*echolint:\s*off\s*-->", re.I)
_ON = re.compile(r"<!--\s*echolint:\s*on\s*-->", re.I)
_BREAK_TAG = re.compile(r"<\s*(?:br|/p|/div|/li|/h[1-6]|/tr)\s*/?\s*>", re.I)
_TAG = re.compile(r"</?[a-zA-Z][^<>]*>|<!--.*?-->", re.S)

_FENCE = re.compile(r"^\s*(```|~~~)")
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s")
_LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d{1,3}[.)])\s+")
_TABLE_ROW = re.compile(r"^\s*\|")
_RULE_LINE = re.compile(r"^\s*(?:[-*_=~^#+]\s*){3,}$")
_MD_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_MD_LINK = re.compile(r"\[([^\]]+)\](?:\([^)]*\)|\[[^\]]*\])")
_MD_CODE = re.compile(r"`+([^`]*)`+")
_MD_EMPHASIS = re.compile(r"(\*\*|__|(?<!\w)[*_](?=\S)|(?<=\S)[*_](?!\w))")
_URL = re.compile(r"\bhttps?://\S+")


@dataclass(frozen=True, slots=True)
class Token:
    """One word: its lower-case form and where it sits in the sentence."""

    word: str
    start: int
    end: int
    capital: bool


@dataclass(frozen=True, slots=True)
class Sentence:
    text: str
    tokens: tuple[Token, ...]


@dataclass(frozen=True, slots=True)
class Passage:
    sentences: tuple[Sentence, ...]
    line: int


def tokenize(text: str) -> tuple[Token, ...]:
    return tuple(
        Token(m.group().lower().replace("\u2019", "'"), m.start(), m.end(), m.group()[0].isupper())
        for m in _TOKEN.finditer(text)
    )


def words(text: str) -> tuple[str, ...]:
    return tuple(t.word for t in tokenize(text))


def _is_abbreviation(word: str, following: str) -> bool:
    if len(word) == 1 and word.isupper() and word != "I":
        return True  # an initial, as in "J. Smith"
    return word.lower() in _ABBREVIATIONS or (word.lower() in _BEFORE_A_NUMBER and following[:1].isdigit())


def split_sentences(text: str) -> list[str]:
    out: list[str] = []
    start = 0
    for match in _SENTENCE_END.finditer(text):
        before = text[start : match.start()].rsplit(None, 1)
        last = before[-1].lstrip("(\"'\u201c") if before else ""
        if match.group() == "." and _is_abbreviation(last, text[match.end() : match.end() + 2].strip()):
            continue
        piece = text[start : match.end()].strip()
        if piece:
            out.append(piece)
        start = match.end()
    tail = text[start:].strip()
    if tail:
        out.append(tail)
    return out


def _blank_out_marked(text: str) -> str:
    """Drop everything between the "echolint: off" and "echolint: on" comments, keeping the line count."""
    out: list[str] = []
    at = 0
    while (off := _OFF.search(text, at)) is not None:
        out.append(text[at : off.start()])
        on = _ON.search(text, off.end())
        end = on.end() if on else len(text)
        out.append("\n\n" + "\n" * max(0, text.count("\n", off.start(), end) - 2))
        at = end
    out.append(text[at:])
    return "".join(out)


def _strip_html(text: str, *, keep_lines: bool) -> str:
    if "<" in text:
        if not keep_lines:
            text = _BREAK_TAG.sub("\n\n", text)
        text = _TAG.sub(lambda m: "\n" * m.group().count("\n") or " ", text)
    return html.unescape(text) if "&" in text else text


def _blocks(text: str, markdown: bool) -> Iterator[tuple[int, str]]:
    """Yield (line number, text) for each paragraph or list item."""
    lines = text.split("\n")
    begin = 0
    if markdown and lines and lines[0].strip() in {"---", "+++"}:
        closing = next((i for i, line in enumerate(lines[1:], 1) if line.strip() == lines[0].strip()), None)
        begin = closing + 1 if closing else 0
    block: list[str] = []
    block_line = 1
    fenced = False
    for number, line in enumerate(lines[begin:], begin + 1):
        if markdown and _FENCE.match(line):
            fenced = not fenced
            line = ""
        elif _RULE_LINE.match(line):
            if len(block) == 1:
                block = []  # one line with a rule under it is a heading
            line = ""
        elif fenced or (markdown and (_HEADING.match(line) or _TABLE_ROW.match(line))):
            line = ""
        item = _LIST_ITEM.match(line)
        if (not line.strip() or item) and block:
            yield block_line, " ".join(block)
            block = []
        if item:
            line = line[item.end() :]
        if line.strip():
            if not block:
                block_line = number
            block.append(line.strip().lstrip("> ") if markdown else line.strip())
    if block:
        yield block_line, " ".join(block)


def _strip_inline_markdown(text: str) -> str:
    text = _MD_IMAGE.sub(" ", text)
    text = _MD_LINK.sub(r"\1", text)
    text = _MD_CODE.sub(r"\1", text)
    return _MD_EMPHASIS.sub("", text)


def split_passages(text: str, *, markdown: bool = False) -> list[Passage]:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _strip_html(_blank_out_marked(text), keep_lines=markdown)
    passages: list[Passage] = []
    for line, block in _blocks(text, markdown):
        if markdown:
            block = _strip_inline_markdown(block)
        block = re.sub(r"\s+", " ", _URL.sub(" ", block)).strip()
        sentences = tuple(Sentence(s, t) for s in split_sentences(block) if (t := tokenize(s)))
        if sentences:
            passages.append(Passage(sentences, line))
    return passages
