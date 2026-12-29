import csv
import json
import os
import subprocess
import sys

import pytest
from helpers import varied

from echolint.cli import main


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return tmp_path


def write(path, texts):
    with open(path, "w", newline="", encoding="utf-8") as file:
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


def test_guidance_covers_every_kind(folder, capsys):
    texts = [f"Whether you're {t.split()[1]} or {t.split()[2]}, {t.lower()}" for t in varied(12)] + varied(150)
    for i, word in enumerate(("quiet", "sunny", "winter", "rainy", "late", "foggy")):
        texts[i * 9 + 20] = f"{texts[i * 9 + 20][:-1]} for one {word} afternoon with cake."
    write("a.csv", texts)
    main(["scan", "a.csv", "--format", "guidance", "--rules", "ai-habits"])
    out = capsys.readouterr().out
    assert "Ways of starting" in out
    assert "one * afternoon with cake" in out
    assert "whether-you're opener: It lists two imaginary readers" in out
    write("a.csv", varied(5))
    main(["scan", "a.csv", "--format", "guidance"])
    assert "nothing to add" in capsys.readouterr().out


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
        (["scan", "a.csv", "--sqlite", "x.db", "--query", "SELECT 1"], "not both at once"),
        (["scan", "--sqlite", "x.db", "--postgres-env", "X", "--query", "SELECT 1"], "choose one of"),
        (["scan", "a.csv", "--write-baseline", "no/such/folder.json"], "No such file"),
    ],
)
def test_mistakes_exit_with_2_and_no_traceback(folder, capsys, arguments, message):
    write("a.csv", varied(5))
    assert main(arguments) == 2
    assert message in capsys.readouterr().err


def run_in_shell(folder, *arguments, **environment):
    command = [sys.executable, "-m", "echolint", *arguments]
    return subprocess.run(command, cwd=folder, capture_output=True, env={**os.environ, **environment}, check=False)


def test_output_is_utf_8_whatever_the_system_uses(folder):
    write(folder / "a.csv", with_habit(8, ending="beside a caf\u00e9 au lait bowl"))
    done = run_in_shell(folder, "scan", "a.csv", PYTHONIOENCODING="ascii", PYTHONUTF8="0")
    assert done.returncode == 0, done.stderr
    assert "caf\u00e9 au lait" in done.stdout.decode("utf-8")


@pytest.mark.skipif(sys.platform == "win32", reason="needs a POSIX pipe")
def test_a_reader_that_stops_early_is_not_an_error(folder):
    write(folder / "a.csv", with_habit(8))
    command = [sys.executable, "-m", "echolint", "scan", "a.csv"]
    with subprocess.Popen(command, cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
        process.stdout.close()
        assert process.stderr.read() == b""


def test_two_files_with_the_same_name_can_be_told_apart(folder, capsys):
    for name in ("docs", "blog"):
        (folder / name).mkdir()
        (folder / name / "index.md").write_text("\n\n".join(with_habit(30)))
    main(["scan", "docs", "blog"])
    out = capsys.readouterr().out
    assert "docs/index.md:1:" in out
    assert "blog/index.md:1:" in out


def test_a_folder_rule_is_relative_to_the_settings_file(folder, capsys):
    (folder / "echolint.toml").write_text('[paths."terms/*"]\nprofile = "legal"\n')
    (folder / "terms").mkdir()
    (folder / "terms" / "a.md").write_text("Some words here.")
    os.chdir(folder / "terms")
    main(["scan", "."])
    assert "terms/*: 1 record, 3 words, profile legal" in capsys.readouterr().out


def test_rules_and_allow_options_and_top(folder, capsys):
    write("a.csv", [f"Whether you're in or out: {t}" for t in with_habit(12)])
    main(["scan", "a.csv", "--rules", "ai-habits", "--top", "1", "--allow", "beside a warm copper lamp tonight"])
    out = capsys.readouterr().out
    assert "more. Use --top 0 to see them all." in out
    assert '"beside a warm copper lamp tonight" in 12 records: on the allow list' in out


def test_nothing_to_scan(folder, capsys):
    (folder / "a.csv").write_text("id,body\n")
    assert main(["scan", "a.csv", "--ci"]) == 0
    assert "Nothing to scan" in capsys.readouterr().out


def test_names_of_things_do_not_fail_ci(folder, capsys):
    texts = varied(300)
    for i in range(12):
        texts[i * 9] = f"{texts[i * 9][:-1]} king size bed {texts[i * 9 + 1].lower()}"
    write("a.csv", texts)
    assert main(["scan", "a.csv", "--ci"]) == 0
    assert '"king size bed" in 12 records: names a thing' in capsys.readouterr().out


def test_profiles(capsys):
    assert main(["profiles"]) == 0
    assert "legal" in capsys.readouterr().out
