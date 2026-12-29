"""Run the commands in the README and compare what they print. Run this file directly to update the README."""

from __future__ import annotations

import contextlib
import io
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

from echolint.cli import main

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
BLOCK = re.compile(r"```console\n(.*?)```", re.S)


def run(command: str) -> str:
    program, *arguments = shlex.split(command)
    if program == "python":
        return subprocess.run([sys.executable, *arguments], capture_output=True, text=True, check=True).stdout
    assert program == "echolint"
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        assert main(arguments) == 0
    return out.getvalue()


def with_real_output(text: str) -> str:
    def fill(match: re.Match[str]) -> str:
        commands = [line[2:] for line in match[1].splitlines() if line.startswith("$ ")]
        return "```console\n" + "\n".join(f"$ {c}\n{run(c)}" for c in commands) + "```"

    before = os.getcwd()
    with tempfile.TemporaryDirectory() as folder:
        shutil.copytree(ROOT / "examples", Path(folder, "examples"))
        os.chdir(folder)
        try:
            return BLOCK.sub(fill, text)
        finally:
            os.chdir(before)


def test_the_readme_shows_real_output():
    text = README.read_text("utf-8")
    assert len(BLOCK.findall(text)) >= 6
    assert with_real_output(text) == text


def test_the_settings_in_the_readme_are_the_example_file():
    shown = re.search(r"```toml\n(.*?)```", README.read_text("utf-8"), re.S)
    assert shown
    assert tomllib.loads(shown[1]) == tomllib.loads((ROOT / "examples" / "echolint.toml").read_text("utf-8"))


if __name__ == "__main__":
    README.write_text(with_real_output(README.read_text("utf-8")), "utf-8")
