"""Read records from folders, CSV, JSONL and databases. Nothing here writes to a source."""

from __future__ import annotations

import codecs
import csv
import io
import json
import os
import re
import sqlite3
from collections.abc import Iterable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any

from .records import Record

TEXT_SUFFIXES = {".txt", ".md", ".markdown", ".mdx", ".rst", ".text"}
_MARKDOWN = {".md", ".markdown", ".mdx"}
_ID_NAMES = ("id", "sku", "slug", "key", "uuid", "name")
_SKIPPED_FOLDERS = {"node_modules", "venv", "__pycache__", "dist", "build", "site-packages"}


class SourceError(ValueError):
    """The input could not be read. The message is safe to print."""


def read_path(path: Path, fields: Sequence[str] = (), id_field: str | None = None) -> list[Record]:
    if path.is_dir():
        return list(_read_folder(path))
    if not path.exists():
        raise SourceError(f"no such file or folder: {path}")
    suffix = path.suffix.lower()
    if suffix in {".csv", ".tsv"}:
        return _from_rows(_csv_rows(path, "\t" if suffix == ".tsv" else ","), fields, id_field, "row")
    if suffix in {".jsonl", ".ndjson"}:
        return _from_rows(_jsonl_rows(path), fields, id_field, "line")
    if suffix in TEXT_SUFFIXES:
        return [_read_file(path)]
    raise SourceError(
        f"{path}: cannot read {suffix or 'files with no extension'}. Use text, Markdown, CSV, TSV or JSONL"
    )


def _read_folder(folder: Path) -> Iterator[Record]:
    found = False
    for root, folders, names in os.walk(folder):
        folders[:] = sorted(f for f in folders if not f.startswith(".") and f not in _SKIPPED_FOLDERS)
        for name in sorted(names):
            path = Path(root, name)
            if path.suffix.lower() in TEXT_SUFFIXES and not name.startswith("."):
                found = True
                yield _read_file(path)
    if not found:
        raise SourceError(f"{folder}: no text or Markdown files found. For CSV or JSONL, name the file itself")


def _read_file(path: Path) -> Record:
    """Name the file by its path from here, which many terminals and editors turn into a link."""
    shown = Path(os.path.normpath(path))
    if shown.is_absolute() and shown.is_relative_to(Path.cwd()):
        shown = shown.relative_to(Path.cwd())
    name = shown.as_posix()
    return Record(id=name, text=_read_text(path), path=name, markdown=path.suffix.lower() in _MARKDOWN)


def _read_text(path: Path) -> str:
    try:
        data = path.read_bytes()
    except OSError as error:
        raise SourceError(f"{path}: {error.strerror}") from None
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        text = data.decode("utf-16", errors="replace")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1252", errors="replace")  # what older Windows and Excel exports use
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _csv_rows(path: Path, delimiter: str) -> Iterator[tuple[int, dict[str, Any]]]:
    csv.field_size_limit(16 * 1024 * 1024)
    lines = io.StringIO(_read_text(path), newline="")
    try:
        for number, row in enumerate(csv.DictReader(lines, delimiter=delimiter), 1):
            yield number, {k: v for k, v in row.items() if k is not None}
    except csv.Error as error:
        raise SourceError(f"{path}: {error}") from None


def _jsonl_rows(path: Path) -> Iterator[tuple[int, dict[str, Any]]]:
    for number, line in enumerate(_read_text(path).split("\n"), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as error:
            raise SourceError(f"{path}, line {number}: not valid JSON ({error.msg})") from None
        if not isinstance(row, dict):
            raise SourceError(f"{path}, line {number}: each line must be a JSON object")
        yield number, _flatten(row)


def _flatten(row: Mapping[str, Any], prefix: str = "") -> dict[str, Any]:
    """Nested objects become dotted names. A list of texts becomes one text with a paragraph for each item."""
    out: dict[str, Any] = {}
    for key, value in row.items():
        name = f"{prefix}{key}"
        if isinstance(value, dict):
            out.update(_flatten(value, f"{name}."))
        elif isinstance(value, list):
            if value and all(isinstance(item, str) for item in value):
                out[name] = "\n\n".join(value)
        else:
            out[name] = value
    return out


def _from_rows(
    rows: Iterable[tuple[int, Mapping[str, Any]]], fields: Sequence[str], id_field: str | None, unit: str
) -> list[Record]:
    numbered = list(rows)
    columns = list(dict.fromkeys(name for _, row in numbered for name in row))
    if not numbered:
        return []
    for wanted in (*fields, *([id_field] if id_field else [])):
        if wanted not in columns:
            raise SourceError(f'no field called "{wanted}". Found: {", ".join(columns)}')
    if id_field is None:
        id_field = next((c for name in _ID_NAMES for c in columns if c.lower() == name and c not in fields), None)
    chosen = list(fields) or [
        c for c in columns if c != id_field and _looks_like_prose(row.get(c) for _, row in numbered)
    ]
    if not chosen:
        raise SourceError("no text columns found. Name one with --field")
    out: list[Record] = []
    for number, row in numbered:
        identity = str(row.get(id_field) or "") if id_field else ""
        for name in chosen:
            value = row.get(name)
            if isinstance(value, str) and value.strip():
                out.append(Record(id=identity or f"{unit} {number}", text=value, field=name))
    return out


def _looks_like_prose(values: Iterable[Any]) -> bool:
    texts = [v for v in values if isinstance(v, str) and v.strip()]
    return bool(texts) and sum(len(t.split()) for t in texts) >= 3 * len(texts)


# Databases


def check_query(query: str) -> str:
    """Accept one SELECT and nothing else. This is a first gate; the connection itself is read-only too."""
    bare = re.sub(r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"|--[^\n]*|/\*.*?\*/", " ", query, flags=re.S).strip()
    bare = bare.rstrip("; \n\t")
    if ";" in bare:
        raise SourceError("the query must be a single statement")
    if not re.match(r"\(?\s*(select|with|values)\b", bare, re.I):
        raise SourceError("the query must be a SELECT")
    return query.strip().rstrip("; \n\t")


_READS = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}


def read_sqlite(path: Path, query: str, fields: Sequence[str] = (), id_field: str | None = None) -> list[Record]:
    """Run a SELECT on a SQLite file opened read-only."""
    query = check_query(query)
    if not path.is_file():
        raise SourceError(f"no such database: {path}")
    connection = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        connection.execute("PRAGMA query_only = ON")
        connection.set_authorizer(lambda action, *_: sqlite3.SQLITE_OK if action in _READS else sqlite3.SQLITE_DENY)
        cursor = connection.execute(query)
        names = [column[0] for column in cursor.description]
        return _from_query(names, cursor, fields, id_field)
    except sqlite3.Error as error:
        raise SourceError(f"the query failed: {error}") from None
    finally:
        connection.close()


def read_postgres(variable: str, query: str, fields: Sequence[str] = (), id_field: str | None = None) -> list[Record]:
    """Run a SELECT in a read-only transaction. ``variable`` names the environment variable that holds the address."""
    query = check_query(query)
    if "://" in variable or "=" in variable:
        raise SourceError("give the NAME of an environment variable, not the database address itself")
    address = os.environ.get(variable)
    if not address:
        raise SourceError(f"the environment variable {variable} is not set")
    try:
        import psycopg
    except ImportError:
        raise SourceError('Postgres needs an extra package: pip install "echolint[postgres]"') from None
    # Addresses written for SQLAlchemy name a driver, which psycopg does not accept.
    address = re.sub(r"^(postgres(?:ql)?)\+\w+://", r"\1://", address)
    try:
        connection = psycopg.connect(address)
    except psycopg.Error as error:
        # The driver's own message can repeat parts of the address, so it is not shown.
        raise SourceError(f"could not connect using {variable} ({type(error).__name__})") from None
    try:
        connection.read_only = True
        # A server-side cursor only accepts a query that returns rows, and is never committed.
        with connection.cursor(name="echolint") as cursor:
            cursor.execute(query.encode())
            names = [column.name for column in cursor.description or ()]
            return _from_query(names, cursor, fields, id_field)
    except psycopg.Error as error:
        raise SourceError(f"the query failed: {error.diag.message_primary or type(error).__name__}") from None
    finally:
        connection.rollback()
        connection.close()


def _from_query(
    names: Sequence[str], rows: Iterable[Sequence[Any]], fields: Sequence[str], id_field: str | None
) -> list[Record]:
    return _from_rows(
        ((n, dict(zip(names, row, strict=True))) for n, row in enumerate(rows, 1)), fields, id_field, "row"
    )
