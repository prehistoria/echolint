from echolint.text import split_passages, split_sentences, words


def test_words_are_lower_case_and_keep_numbers_and_apostrophes():
    assert words("Don\u2019t pay 1,250.50 for a cast-iron pan") == (
        "don't",
        "pay",
        "1,250.50",
        "for",
        "a",
        "cast",
        "iron",
        "pan",
    )
    assert words("sha256 and 5f60f stay whole") == ("sha256", "and", "5f60f", "stay", "whole")


def test_sentences_do_not_break_after_abbreviations_or_initials():
    text = 'Ask Dr. Lee or J. Smith. They know, e.g. about boats! "Really?" Yes.'
    assert split_sentences(text) == ["Ask Dr. Lee or J. Smith.", "They know, e.g. about boats!", '"Really?"', "Yes."]


def test_short_words_can_end_a_sentence():
    assert split_sentences("The answer is no. We asked. See fig. 3 and no. 7.") == [
        "The answer is no.",
        "We asked.",
        "See fig. 3 and no. 7.",
    ]


def test_markdown_leaves_only_prose_and_keeps_line_numbers():
    text = """---
title: Skip me
---
# A heading

First line
goes on **here** with a [link](https://example.com/x) and `code`.

```
code to skip
```

- one item
- two items

| a | table |
"""
    found = [(p.line, " ".join(s.text for s in p.sentences)) for p in split_passages(text, markdown=True)]
    assert found == [(6, "First line goes on here with a link and code."), (13, "one item"), (14, "two items")]


def test_underlined_headings_are_not_prose():
    text = "A heading\n=========\n\nFirst.\n\nAnother\n-------\nSecond\nline.\n"
    assert [s.text for p in split_passages(text, markdown=True) for s in p.sentences] == ["First.", "Second line."]


def test_windows_line_endings_keep_line_numbers():
    assert [p.line for p in split_passages("One.\r\n\r\nTwo.\r\n")] == [1, 3]


def test_marked_blocks_are_skipped():
    text = "Keep this.\n\n<!-- echolint: off -->\nSkip this.\n<!-- echolint: on -->\n\nAnd this."
    found = [(p.line, p.sentences[0].text) for p in split_passages(text, markdown=True)]
    assert found == [(1, "Keep this."), (7, "And this.")]


def test_html_is_removed():
    passages = split_passages("<p>Salt &amp; pepper.</p><p>Second <b>one</b>.</p>")
    assert [p.sentences[0].text for p in passages] == ["Salt & pepper.", "Second one ."]
