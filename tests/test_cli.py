import csv
import json

import pytest
from helpers import varied

from echolint.cli import main


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return tmp_path


def write(path, texts):
    with open(path, "w", newline="") as file:
        rows = csv.writer(file)
        rows.writerow(["id", "body"])
        rows.writerows((n, t) for n, t in enumerate(texts, 1))


def with_habit(count, ending="beside a warm copper lamp tonight"):
    texts = varied(200)
    for i in range(count):
        texts[i * 3] = f"{texts[i * 3][:-1]} {ending}."
    return texts


def test_ci_passes_known_repetition_and_fails_on_new(folder, capsys):
    write("a.csv", with_habit(8))
    assert main(["scan", "a.csv"]) == 0
    assert main(["scan", "a.csv", "--ci"]) == 1
    assert main(["scan", "a.csv", "--write-baseline", "known.json"]) == 0
    assert "warm copper lamp" in (folder / "known.json").read_text()
    capsys.readouterr()

    assert main(["scan", "a.csv", "--ci", "--baseline", "known.json"]) == 0
    assert "0 new findings" in capsys.readouterr().out

    write("a.csv", with_habit(9))
    assert main(["scan", "a.csv", "--ci", "--baseline", "known.json"]) == 0

    write("a.csv", with_habit(20))
    assert main(["scan", "a.csv", "--ci", "--baseline", "known.json"]) == 1

    texts = with_habit(8)
    for i in range(8):
        texts[i * 3 + 1] = f"{texts[i * 3 + 1][:-1]} under seven tin stars."
    write("a.csv", texts)
    capsys.readouterr()
    assert main(["scan", "a.csv", "--ci", "--baseline", "known.json"]) == 1
    out = capsys.readouterr().out
    assert "seven tin stars" in out
    assert "copper lamp" not in out


def test_json(folder, capsys):
    write("a.csv", with_habit(8))
    main(["scan", "a.csv", "--format", "json"])
    section = json.loads(capsys.readouterr().out)["sections"][0]
    finding = section["findings"][0]
    assert (section["name"], section["records"]) == ("body", 200)
    assert {"id", "kind", "text", "count", "records", "share", "score", "expected", "why", "examples"} <= finding.keys()


def test_guidance(folder, capsys):
    write("a.csv", with_habit(8))
    main(["scan", "a.csv", "--format", "guidance"])
    out = capsys.readouterr().out
    assert "Ways of ending that are used too often" in out
    assert '- "beside a warm copper lamp tonight" (in 4.0% of records)' in out


def test_the_profile_option_beats_the_file(folder, capsys):
    (folder / "echolint.toml").write_text('profile = "support"\n')
    write("a.csv", varied(20))
    main(["scan", "a.csv"])
    assert "profile support" in capsys.readouterr().out
    main(["scan", "a.csv", "--profile", "marketing"])
    assert "profile marketing" in capsys.readouterr().out
    main(["scan", "a.csv", "--no-config"])
    assert "profile general" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (["scan"], "name a folder or file"),
        (["scan", "none.csv"], "no such file"),
        (["scan", "--sqlite", "x.db"], "needs --query"),
        (["scan", "--query", "SELECT 1"], "needs --sqlite or --postgres-env"),
        (["scan", "a.csv", "--baseline", "none.json"], "no baseline at"),
        (["scan", "a.csv", "--baseline", "a.csv"], "not an echolint baseline"),
        (["scan", "a.csv", "--config", "none.toml"], "cannot read none.toml"),
    ],
)
def test_mistakes_exit_with_2_and_no_traceback(folder, capsys, arguments, message):
    write("a.csv", varied(5))
    assert main(arguments) == 2
    assert message in capsys.readouterr().err


def test_profiles(capsys):
    assert main(["profiles"]) == 0
    assert "legal" in capsys.readouterr().out
