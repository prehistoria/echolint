import json

import pytest

from echolint import Finding, Kind, Report, Section
from echolint.baseline import BaselineError, new_findings, read_baseline, write_baseline


def report(text, count=10, kind=Kind.PHRASE, section="body"):
    finding = Finding(kind, text, count, count, 100, 1.0, 9.0, "", section)
    return Report((Section(section, "general", 100, 1000, (finding,)),))


@pytest.fixture
def known(tmp_path):
    path = tmp_path / "known.json"
    write_baseline(report("warm copper lamp"), path)
    return read_baseline(path)


@pytest.mark.parametrize(
    ("current", "is_new"),
    [
        (report("warm copper lamp"), False),
        (report("warm copper lamp", count=12), False),
        (report("warm copper lamp", count=13), True),
        (report("a warm copper lamp tonight", kind=Kind.CLOSER), False),
        (report("a warm copper lamp tonight", count=13), True),
        (report("warm copper kettle"), True),
        (report("warm copper lamp", section="title"), True),
        (report("warm copper lamp", kind=Kind.RULE), True),
    ],
)
def test_what_counts_as_new(known, current, is_new):
    assert bool(new_findings(current, known)) is is_new


@pytest.mark.parametrize(
    "data", ["", "[]", "{}", '{"version": 1, "findings": [{"id": "x"}]}', '{"version": 1, "findings": 3}']
)
def test_a_damaged_file_is_explained(tmp_path, data):
    path = tmp_path / "known.json"
    path.write_text(data)
    with pytest.raises(BaselineError, match="is not an echolint baseline"):
        read_baseline(path)


def test_another_version_is_explained(tmp_path):
    path = tmp_path / "known.json"
    path.write_text(json.dumps({"version": 99, "findings": []}))
    with pytest.raises(BaselineError, match="different version"):
        read_baseline(path)
