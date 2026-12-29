"""Write a report as text, JSON or guidance for a prompt or style guide."""

from __future__ import annotations

import json
import textwrap
from collections.abc import Collection
from dataclasses import asdict

from .findings import Example, Finding, Kind, Report, Section, SetAside
from .matcher import percent

_WIDTH = 100
_LABELS = {Kind.VARIATION: "VARIATIONS", Kind.CLAUSE: "NEAR MATCH"}


def _plural(count: int, word: str) -> str:
    return f"{count:,} {word}{'' if count == 1 else 's'}"


def _title(section: Section) -> str:
    return section.name or "all text"


def as_text(report: Report, *, top: int = 20, new: Collection[str] | None = None) -> str:
    """The report for a terminal. ``new`` holds the fingerprints that are not in the baseline, when there is one."""
    lines: list[str] = []
    for section in report.sections:
        if lines:
            lines.append("")
        size = f"{_plural(section.records, 'record')}, {_plural(section.words, 'word')}"
        lines.append(f"{_title(section)}: {size}, profile {section.profile}")
        habits = [f for f in section.findings if not f.is_subject]
        findings = [f for f in habits if new is None or f.fingerprint in new]
        shown = findings if top <= 0 else findings[:top]
        for number, finding in enumerate(shown, 1):
            lines += ["", *_finding_lines(number, finding)]
        if len(findings) > len(shown):
            lines += ["", f"... and {len(findings) - len(shown)} more. Use --top 0 to see them all."]
        lines += ["", _summary(findings, len(habits) if new is not None else None)]
        lines += _probably_fine_lines(section, limit=5 if top > 0 else None)
    return "\n".join(lines) + "\n"


def _summary(findings: list[Finding], compared_with: int | None) -> str:
    if compared_with is not None:
        known = compared_with - len(findings)
        return f"{_plural(len(findings), 'new finding')}, {known} already in the baseline."
    return f"{_plural(len(findings), 'finding')}." if findings else "No unusual repetition found."


def _finding_lines(number: int, finding: Finding) -> list[str]:
    label = _LABELS.get(finding.kind, finding.kind.upper())
    text = finding.text if finding.kind in {Kind.RULE, Kind.SHAPE} else f'"{finding.text}"'
    text = textwrap.shorten(text, 90, placeholder=' ..."')
    spread = f"{_plural(finding.records, 'record')} ({percent(finding.share)})"
    if finding.count > finding.records:
        spread = f"{finding.count:,} times in {spread}"
    out = [f"{number:>3}. {label}  {text}", f"     {spread}, score {finding.score:.0f}"]
    out += _wrap(f"Why: {finding.why}")
    if finding.kind == Kind.VARIATION:
        out += _wrap("Words used: " + ", ".join(f"{word} ({count})" for word, count in finding.fillers))
    for example in finding.examples:
        out += _wrap(f"{example.record_id}: {quote(example)}", hanging=2)
    return out


def _wrap(text: str, hanging: int = 0) -> list[str]:
    indent = " " * 5
    return textwrap.wrap(
        text, _WIDTH, initial_indent=indent, subsequent_indent=indent + " " * hanging, break_on_hyphens=False
    )


def quote(example: Example) -> str:
    return (
        f"{example.before}[{example.match}]{example.after}"
        if example.match
        else f"{example.before}[missing] {example.after}"
    )


def _probably_fine_lines(section: Section, limit: int | None) -> list[str]:
    """What repeats without being reported as a habit, so that nothing is left out in silence."""
    subjects = [SetAside(_spelled_out(f), f.records, "names a thing") for f in section.findings if f.is_subject]
    subjects.sort(key=lambda item: -item.records)
    items = [*subjects, *section.set_aside]
    if not items:
        return []
    out = ["", "Repeated, but probably fine:"]
    shown = [*subjects[:limit], *section.set_aside[:limit]]
    for item in shown:
        text = textwrap.shorten(item.text, 60, placeholder=" ...")
        line = f'"{text}" in {_plural(item.records, "record")}: {item.reason}'
        out += textwrap.wrap(line, _WIDTH, initial_indent="  ", subsequent_indent="    ", break_on_hyphens=False)
    if len(items) > len(shown):
        out.append(f"  ... and {len(items) - len(shown)} more. Use --top 0 to see them all.")
    return out


def _spelled_out(finding: Finding) -> str:
    """Show what filled an open slot: "king/queen size bed"."""
    return finding.text.replace("*", "/".join(word for word, _ in finding.fillers[:3]))


def as_json(report: Report, *, new: Collection[str] | None = None) -> str:
    sections = []
    for section in report.sections:
        data = asdict(section)
        for finding, item in zip(section.findings, data["findings"], strict=True):
            item["id"] = finding.fingerprint
            item["share"] = round(finding.share, 4)
            item["score"] = round(finding.score, 2)
            item["expected"] = round(finding.expected, 3)
            if new is not None:
                item["new"] = finding.fingerprint in new
        sections.append(data)
    return json.dumps({"version": 1, "sections": sections}, indent=2, ensure_ascii=False) + "\n"


def as_guidance(report: Report, *, top: int = 20) -> str:
    """Plain instructions built from the findings, to paste into a prompt or a style guide."""
    findings = [f for f in report.habits if f.kind != Kind.CLAUSE]
    findings.sort(key=lambda f: -f.score)
    if top > 0:
        findings = findings[:top]
    if not findings:
        return "No unusual repetition found, so there is nothing to add.\n"
    groups = (
        (
            "Wording that is already used too often. Do not use it, and do not swap one word to get around it:",
            (Kind.SENTENCE, Kind.PHRASE, Kind.VARIATION),
            _wording,
        ),
        (
            "Ways of starting that are used too often. Start with something specific to the subject:",
            (Kind.OPENER,),
            _edge,
        ),
        ("Ways of ending that are used too often. Stop after the last fact:", (Kind.CLOSER,), _edge),
        ("Sentence patterns that are used too often. Build the sentence another way:", (Kind.SHAPE,), _edge),
        ("Habits to avoid:", (Kind.RULE,), _rule),
    )
    blocks = []
    for heading, kinds, write in groups:
        lines = list(dict.fromkeys(f"- {write(f)}" for f in findings if f.kind in kinds))
        if lines:
            blocks.append("\n".join([heading, *lines]))
    return "\n\n".join(blocks) + "\n"


def _wording(finding: Finding) -> str:
    if finding.kind != Kind.VARIATION:
        return f'"{finding.text}"'
    seen = ", ".join(f'"{word}"' for word, _ in finding.fillers[:4])
    return f'"{finding.text}", where * has been {seen} and others'


def _edge(finding: Finding) -> str:
    text = finding.text if finding.kind == Kind.SHAPE else f'"{finding.text}"'
    return f"{text} (in {percent(finding.share)} of records)"


def _rule(finding: Finding) -> str:
    example = f' Example: "{finding.examples[0].match.strip()}"' if finding.examples else ""
    return f"{finding.text}: {finding.advice}{example}"
