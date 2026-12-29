import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from echolint.sources import SourceError, check_query, read_path, read_postgres, read_sqlite


@pytest.fixture
def shop(tmp_path):
    path = tmp_path / "shop.db"
    with closing(sqlite3.connect(path)) as database, database:
        database.execute("CREATE TABLE items (sku TEXT, body TEXT, price REAL)")
        database.executemany(
            "INSERT INTO items VALUES (?, ?, ?)",
            [("a1", "A lamp for the hall.", 4.5), ("a2", "A lamp for the shed.", 5)],
        )
    return path


def test_a_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "docs").mkdir()
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "docs" / "a.md").write_text("# Title\n\nHello there.")
    (tmp_path / "b.txt").write_bytes("Caf\u00e9 notes.".encode("cp1252"))
    (tmp_path / "skip.py").write_text("x = 1")
    (tmp_path / "node_modules" / "c.md").write_text("No.")
    found = read_path(Path("."))
    assert [(r.id, r.markdown) for r in found] == [("b.txt", False), ("docs/a.md", True)]
    assert found[0].text == "Caf\u00e9 notes."


def test_files_are_named_by_their_path_from_here(tmp_path, monkeypatch):
    for folder in ("docs", "blog"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "index.md").write_text("Hello there.")
    monkeypatch.chdir(tmp_path)
    assert [r.id for f in ("docs", "./blog") for r in read_path(Path(f))] == ["docs/index.md", "blog/index.md"]
    assert read_path(Path.cwd() / "docs" / "index.md")[0].path == "docs/index.md"


def test_a_folder_with_nothing_to_read(tmp_path):
    with pytest.raises(SourceError, match="no text or Markdown files"):
        read_path(tmp_path)
    (tmp_path / "a.pdf").write_bytes(b"%PDF")
    with pytest.raises(SourceError, match=r"cannot read \.pdf"):
        read_path(tmp_path / "a.pdf")


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16", "cp1252"])
def test_common_encodings_and_line_endings(tmp_path, encoding):
    path = tmp_path / "items.csv"
    path.write_bytes('id,body\r\n1,"Caf\u00e9 on\r\nthe corner"\r\n'.encode(encoding))
    assert [r.text for r in read_path(path)] == ["Caf\u00e9 on\nthe corner"]


def test_unusual_line_separators_do_not_split_a_row(tmp_path):
    path = tmp_path / "items.csv"
    path.write_text("id,body\n1,one two\u2028three four\n", encoding="utf-8")
    assert [r.text for r in read_path(path)] == ["one two\u2028three four"]


def test_a_csv_without_prose(tmp_path):
    path = tmp_path / "items.csv"
    path.write_text("a,b\n1,2\n")
    with pytest.raises(SourceError, match="no text columns"):
        read_path(path)
    path.write_text("a,b\n")
    assert read_path(path) == []


def test_csv_finds_the_text_columns_and_the_id(tmp_path):
    path = tmp_path / "items.csv"
    path.write_text('sku,price,body\nA-1,4,"A long, quoted\ndescription here"\nA-2,5,Another short text here\n')
    assert [(r.id, r.field, r.text) for r in read_path(path)] == [
        ("A-1", "body", "A long, quoted\ndescription here"),
        ("A-2", "body", "Another short text here"),
    ]
    with pytest.raises(SourceError, match=r'no field called "bdoy"\. Found: sku, price, body'):
        read_path(path, ["bdoy"])


def test_jsonl_with_nested_fields_and_lists(tmp_path):
    path = tmp_path / "items.jsonl"
    rows = [{"key": "x", "copy": {"title": "A fine day out"}, "tips": ["Bring a hat.", "Leave by noon."]}]
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n\n")
    assert [(r.id, r.field, r.text) for r in read_path(path)] == [
        ("x", "copy.title", "A fine day out"),
        ("x", "tips", "Bring a hat.\n\nLeave by noon."),
    ]
    path.write_text('{"a": 1}\n{oops\n')
    with pytest.raises(SourceError, match="line 2"):
        read_path(path)


def test_sqlite(shop):
    found = read_sqlite(shop, "SELECT sku, body FROM items ORDER BY sku;")
    assert [(r.id, r.field, r.text) for r in found] == [
        ("a1", "body", "A lamp for the hall."),
        ("a2", "body", "A lamp for the shed."),
    ]


@pytest.mark.parametrize(
    "query",
    [
        "DELETE FROM items",
        "SELECT 1; DELETE FROM items",
        "WITH gone AS (SELECT 1) DELETE FROM items",
        "WITH x AS (SELECT 1) INSERT INTO items SELECT 'z', 'z', 1",
        "PRAGMA user_version = 3",
        "ATTACH DATABASE 'other.db' AS other",
        "/* SELECT */ DROP TABLE items",
    ],
)
def test_sqlite_is_never_changed(shop, query):
    before = shop.read_bytes()
    with pytest.raises(SourceError):
        read_sqlite(shop, query)
    assert shop.read_bytes() == before
    assert [p.name for p in shop.parent.iterdir()] == ["shop.db"]


def test_a_missing_database_is_not_created(tmp_path):
    with pytest.raises(SourceError, match="no such database"):
        read_sqlite(tmp_path / "none.db", "SELECT 1")
    assert list(tmp_path.iterdir()) == []


def test_semicolons_inside_text_are_fine():
    assert check_query("SELECT 'a;b' -- note; here\n;") == "SELECT 'a;b' -- note; here"


def test_postgres_never_shows_the_address(monkeypatch):
    pytest.importorskip("psycopg")
    secret = "hunter2-not-real"
    with pytest.raises(SourceError, match="NAME of an environment variable") as caught:
        read_postgres(f"postgresql://me:{secret}@localhost/db", "SELECT 1")
    assert secret not in str(caught.value)
    for address in (f"postgresql://me:{secret}@127.0.0.1:1/db", f"nonsense {secret}"):
        monkeypatch.setenv("SHOP_DB", address)
        with pytest.raises(SourceError) as caught:
            read_postgres("SHOP_DB", "SELECT 1")
        assert secret not in str(caught.value)
        assert "SHOP_DB" in str(caught.value)
        assert caught.value.__suppress_context__


def test_postgres_needs_the_variable(monkeypatch):
    monkeypatch.delenv("SHOP_DB", raising=False)
    with pytest.raises(SourceError, match="SHOP_DB is not set"):
        read_postgres("SHOP_DB", "SELECT 1")


@pytest.mark.skipif(
    "ECHOLINT_TEST_POSTGRES" not in os.environ, reason="set ECHOLINT_TEST_POSTGRES to a scratch database"
)
def test_postgres_reads_and_never_writes():
    import psycopg

    variable = "ECHOLINT_TEST_POSTGRES"
    with psycopg.connect(os.environ[variable], autocommit=True) as database:
        database.execute("DROP TABLE IF EXISTS echolint_items")
        database.execute("CREATE TABLE echolint_items (id int, body text)")
        database.execute(
            "INSERT INTO echolint_items VALUES (1, 'A lamp for the hall.'), (2, '100% wool for the shed.')"
        )
        database.execute(
            "CREATE OR REPLACE FUNCTION echolint_wipe() RETURNS int LANGUAGE sql AS "
            "'DELETE FROM echolint_items RETURNING id'"
        )
        found = read_postgres(variable, "SELECT id, body FROM echolint_items ORDER BY id")
        assert [(r.id, r.text) for r in found] == [("1", "A lamp for the hall."), ("2", "100% wool for the shed.")]
        for query in (
            "WITH gone AS (DELETE FROM echolint_items RETURNING id, body) SELECT * FROM gone",
            "SELECT echolint_wipe()",
            "SELECT nope FROM echolint_items",
            "SELECT $$'$$; COMMIT; DELETE FROM echolint_items; SELECT $$'$$",
            "SELECT set_config('transaction_read_only', 'off', false), echolint_wipe()",
        ):
            with pytest.raises(SourceError, match="the query failed"):
                read_postgres(variable, query)
        assert database.execute("SELECT count(*) FROM echolint_items").fetchone() == (2,)
        database.execute("DROP FUNCTION echolint_wipe")
        database.execute("DROP TABLE echolint_items")
