"""Texts for the tests. The sentences are made up."""

from __future__ import annotations

import random

from echolint import Record

_WORDS = """
kettle lantern bucket ladder blanket whistle compass basket mirror pillow hammer teapot candle suitcase apples letters
boots tools towels seeds books plates coats ropes shells coins maps bottles garage hallway kitchen workshop garden attic
cellar cabin office tent boat porch shed pantry metal small winter spare heavy painted cotton old loose narrow wooden
round quiet tall holds carries covers fits protects warms cleans opens lifts folds dries sorts stores reaches river
bridge morning evening salt pepper bread cheese window curtain button thread needle paper pencil ink stamp parcel
bicycle wheel chain saddle helmet glove scarf jacket pocket zipper drawer shelf hinge screw plank brick tile gravel
fence gate path lawn hedge flower root leaf branch acorn squirrel pigeon heron otter trout pebble sand wave harbor
""".split()
_JOINERS = "the a of and to in on with for from at is or by over near under after".split()


def varied(count: int, seed: int = 1) -> list[str]:
    """Filler with no habits in it: random words, in a random order, at random lengths."""
    pick = random.Random(seed)
    out = []
    for _ in range(count):
        words = [pick.choice(_JOINERS if pick.random() < 0.4 else _WORDS) for _ in range(pick.randint(6, 16))]
        out.append(" ".join(words).capitalize() + ".")
    return out


def records(texts: list[str], field: str = "") -> list[Record]:
    return [Record(id=f"r{number}", text=text, field=field) for number, text in enumerate(texts, 1)]


def contracts(odd_one: int | None = 5) -> list[Record]:
    """Eight supply agreements that repeat each other on purpose. One may give sixty days where the rest give thirty."""
    buyers = "Harlow Penrose Whitby Ashdown Calder Morland Tilbury Selwyn".split()
    out = []
    for number, buyer in enumerate(buyers, 1):
        days = "sixty (60)" if number == odd_one else "thirty (30)"
        text = f"""
This agreement is between Northwind Boats Ltd (the "Supplier") and {buyer} Ferries (the "Customer").

"Confidential Information" means any information that one party gives the other and marks as confidential.

The Supplier shall deliver the Goods to the address given in the order within a reasonable time.

Each party shall keep the Confidential Information of the other party secret and shall not disclose it to anyone else.

Either party may end this agreement by giving the other party at least {days} days written notice.

The Customer shall pay each invoice in full and without deduction by the date shown on that invoice.

This agreement is governed by the laws of the place where the Supplier has its registered office.
"""
        out.append(Record(id=f"contract-{number}", text=text))
    return out
