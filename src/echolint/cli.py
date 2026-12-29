"""The ``echolint`` command."""

from __future__ import annotations

import argparse
import io
import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from . import __version__
from .baseline import BaselineError, new_findings, read_baseline, write_baseline
from .config import Config, ConfigError, find_config, load_config
from .output import as_guidance, as_json, as_text
from .records import Record
from .rules import RULE_PACKS
from .scan import scan
from .settings import PROFILES
from .sources import SourceError, read_path, read_postgres, read_sqlite

_EXIT_HELP = "Exit codes: 0 fine, 1 repetition found with --ci, 2 something is wrong with the input or settings."


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="echolint",
        description="Find wording that repeats across a whole set of texts when nobody meant it to.",
        epilog=_EXIT_HELP,
    )
    parser.add_argument("--version", action="version", version=f"echolint {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    run = commands.add_parser("scan", help="scan a folder, file or database", epilog=_EXIT_HELP)
    run.add_argument("paths", nargs="*", type=Path, help="folders, or .txt, .md, .csv, .tsv and .jsonl files")

    source = run.add_argument_group("choosing the text")
    source.add_argument("--field", action="append", default=[], metavar="NAME", help="column to scan (repeatable)")
    source.add_argument("--id", metavar="NAME", help="column that identifies a record")
    source.add_argument("--sqlite", type=Path, metavar="FILE", help="read from a SQLite file, opened read-only")
    source.add_argument(
        "--postgres-env", metavar="VARIABLE", help="read from Postgres, using the address in this environment variable"
    )
    source.add_argument("--query", metavar="SELECT", help="the query to run on the database")

    judge = run.add_argument_group("choosing what counts")
    judge.add_argument("--profile", choices=list(PROFILES), help="starting settings for a kind of text")
    judge.add_argument("--rules", action="append", default=[], choices=list(RULE_PACKS), help="turn on a rule pack")
    judge.add_argument("--allow", action="append", default=[], metavar="PHRASE", help="a phrase that may repeat")
    judge.add_argument("--config", type=Path, metavar="FILE", help="settings file (default: the nearest echolint.toml)")
    judge.add_argument("--no-config", action="store_true", help="ignore settings files")

    show = run.add_argument_group("output")
    show.add_argument("--format", choices=["text", "json", "guidance"], default="text")
    show.add_argument("--top", type=int, default=20, metavar="N", help="findings to show per section (0 for all)")

    check = run.add_argument_group("checking in CI")
    check.add_argument("--ci", action="store_true", help="exit with 1 when repetition is found")
    check.add_argument("--baseline", type=Path, metavar="FILE", help="only report what this file does not list")
    check.add_argument("--write-baseline", type=Path, metavar="FILE", help="save the current findings and exit")

    commands.add_parser("profiles", help="list the starting profiles")
    return parser


def _read(args: argparse.Namespace) -> list[Record]:
    if args.sqlite and args.postgres_env:
        raise SourceError("choose one of --sqlite and --postgres-env")
    if args.sqlite or args.postgres_env:
        if args.paths:
            raise SourceError("scan a database or files, not both at once")
        if not args.query:
            raise SourceError("a database needs --query")
        if args.sqlite:
            return read_sqlite(args.sqlite, args.query, args.field, args.id)
        return read_postgres(args.postgres_env, args.query, args.field, args.id)
    if args.query:
        raise SourceError("--query needs --sqlite or --postgres-env")
    if not args.paths:
        raise SourceError("name a folder or file to scan")
    return [record for path in args.paths for record in read_path(path, args.field, args.id)]


def _config(args: argparse.Namespace) -> Config:
    path = args.config or (None if args.no_config else find_config(Path.cwd()))
    config = load_config(path) if path else Config()
    changes: dict[str, Any] = {}
    if args.profile:
        changes["profile"] = args.profile
    if args.rules:
        changes["rules"] = tuple(args.rules)
    if args.allow:
        changes["allow"] = tuple(args.allow)
    return config.override(changes)


def _write(text: str) -> None:
    try:
        sys.stdout.write(text)
        sys.stdout.flush()
    except BrokenPipeError:  # the reader, such as "head", has seen enough
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())


def _profiles() -> str:
    width = max(map(len, PROFILES))
    return "".join(f"{name:<{width}}  {profile.description}\n" for name, profile in PROFILES.items())


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8")  # some systems default to one that cannot print the text scanned
    args = _parser().parse_args(argv)
    if args.command == "profiles":
        _write(_profiles())
        return 0
    try:
        config = _config(args)
        known = read_baseline(args.baseline) if args.baseline else None
        report = scan(_read(args), config)
        if args.write_baseline:
            write_baseline(report, args.write_baseline)
            _write(f"Saved {len(report.findings)} findings to {args.write_baseline}\n")
            return 0
    except (BaselineError, ConfigError, SourceError) as error:
        print(f"echolint: {error}", file=sys.stderr)
        return 2
    except OSError as error:
        print(f"echolint: {error.filename or ''}: {error.strerror}", file=sys.stderr)
        return 2
    new = None if known is None else {f.fingerprint for f in new_findings(report, known)}
    if args.format == "json":
        _write(as_json(report, new=new))
    elif args.format == "guidance":
        _write(as_guidance(report, top=args.top))
    else:
        _write(as_text(report, top=args.top, new=new) if report.sections else "Nothing to scan.\n")
    failing = len(report.findings) if new is None else len(new)
    return 1 if args.ci and failing else 0
