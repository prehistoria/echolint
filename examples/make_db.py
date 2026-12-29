"""Build a small SQLite database from shop.csv, to try echolint on: python examples/make_db.py shop.db"""

import csv
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

target = Path(sys.argv[1] if len(sys.argv) > 1 else "shop.db")
if target.exists():
    sys.exit(f"{target} already exists")
with open(Path(__file__).with_name("shop.csv"), newline="", encoding="utf-8") as source:
    rows = [(r["sku"], r["name"], r["description"]) for r in csv.DictReader(source)]
with closing(sqlite3.connect(target)) as database, database:
    database.execute("CREATE TABLE products (sku TEXT PRIMARY KEY, name TEXT, description TEXT)")
    database.executemany("INSERT INTO products VALUES (?, ?, ?)", rows)
print(f"Wrote {len(rows)} products to {target}")
