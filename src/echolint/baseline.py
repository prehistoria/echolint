"""Remember what is already there, so a check only fails on repetition that is new or growing."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .findings import Finding, Kind, Report

_VERSION = 1
_GROWTH = 1.25  # a known finding is reported again once its share is a quarter larger
_GROWTH_COUNT = 3  # and at least this many more passages hold it
_WORDING = {Kind.PHRASE, Kind.VARIATION, Kind.OPENER, Kind.CLOSER, Kind.SENTENCE}


class BaselineError(ValueError):
    """The baseline file cannot be used."""


def write_baseline(report: Report, path: Path) -> None:
    findings = sorted(report.findings, key=lambda f: (f.section, f.kind, f.text))
    data = {
        "version": _VERSION,
        "findings": [
            {
                "id": f.fingerprint,
                "section": f.section,
                "kind": f.kind,
                "text": f.text,
                "count": f.count,
                "share": round(f.share, 4),
            }
            for f in findings
        ],
    }
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", "utf-8")


def read_baseline(path: Path) -> list[Mapping[str, Any]]:
    try:
        data = json.loads(path.read_text("utf-8"))
        if data["version"] != _VERSION:
            raise BaselineError(f"{path} was written by a different version. Write it again with --write-baseline")
        known: list[Mapping[str, Any]] = data["findings"]
        if not all({"id", "section", "kind", "text", "count", "share"} <= entry.keys() for entry in known):
            raise KeyError
        return known
    except FileNotFoundError:
        raise BaselineError(f"no baseline at {path}. Create it with --write-baseline {path}") from None
    except (OSError, json.JSONDecodeError, KeyError, TypeError, AttributeError):
        raise BaselineError(f"{path} is not an echolint baseline") from None


def new_findings(report: Report, known: list[Mapping[str, Any]]) -> list[Finding]:
    by_id = {entry["id"]: entry for entry in known}
    return [f for f in report.findings if _is_new(f, by_id.get(f.fingerprint) or _related(f, known))]


def _is_new(finding: Finding, entry: Mapping[str, Any] | None) -> bool:
    if entry is None:
        return True
    grown = finding.share > entry["share"] * _GROWTH and finding.count >= entry["count"] + _GROWTH_COUNT
    return bool(grown)


def _related(finding: Finding, known: list[Mapping[str, Any]]) -> Mapping[str, Any] | None:
    """The same habit can be reported a word longer or shorter after an edit. Match on the words they share."""
    if finding.kind not in _WORDING:
        return None
    text = f" {finding.text} "
    for entry in known:
        if entry["section"] == finding.section and entry["kind"] in _WORDING:
            other = f" {entry['text']} "
            shorter, longer = sorted((text, other), key=len)
            if shorter in longer and len(shorter.split()) >= 2 and len(longer.split()) - len(shorter.split()) <= 3:
                return entry
    return None
