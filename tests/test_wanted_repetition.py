"""Text that should come back clean, or nearly so."""

from pathlib import Path

from helpers import contracts, records, varied

from echolint import Record, scan, settings_for

DATA = Path(__file__).parent / "data"


def test_published_prose_by_people_comes_back_clean():
    """Openings of well-known public domain books and speeches, some of which repeat themselves on purpose."""
    passages = (DATA / "public_domain.txt").read_text("utf-8").split("\n\n")
    assert len(passages) > 20
    assert scan(records(passages)).findings == []


def test_varied_short_texts_come_back_clean():
    assert [f.text for f in scan(records(varied(60))).findings] == []


def test_legal_profile_reports_only_the_clause_that_differs():
    found = scan(contracts(), settings_for("legal")).findings
    assert [f.kind for f in found] == ["clause"]
    assert '"thirty (30)" became "sixty (60)"' in found[0].why
    assert "7 times elsewhere" in found[0].why
    assert [e.record_id for e in found[0].examples] == ["contract-1", "contract-5"]


def test_contracts_that_agree_come_back_clean():
    assert scan(contracts(odd_one=None), settings_for("legal")).findings == []


def test_a_different_party_name_is_not_a_difference():
    texts = [
        f"The Supplier shall send {name} a written copy of every safety report within ten working days of the visit."
        for name in ("Harlow Ferries", "Harlow Ferries", "Brightwater Mills")
    ]
    assert scan(records(texts), settings_for("legal")).findings == []


def test_a_swapped_defined_term_is_a_difference():
    base = "The {} shall send the other party a written copy of every safety report within ten days of the visit."
    terms = '(the "Supplier") and (the "Customer") agree the terms below.'
    texts = [terms, base.format("Supplier"), base.format("Supplier"), base.format("Customer")]
    found = scan(records(texts), settings_for("legal")).findings
    assert len(found) == 1
    assert '"Supplier" became "Customer"' in found[0].why


def test_defined_terms_are_set_aside():
    section = scan(contracts(), settings_for("legal")).sections[0]
    assert ("confidential information", "a defined term") in {(s.text, s.reason) for s in section.set_aside}


def test_support_profile_allows_courtesies():
    texts = [f"Thank you for contacting us. {t} Please let us know how it goes." for t in varied(60)]
    replies = [Record(id=str(i), text=t) for i, t in enumerate(texts)]
    assert scan(replies, settings_for("support")).findings == []


def test_copied_documents_are_one_finding_not_dozens():
    page = varied(12, seed=20)
    copies = [Record(id=f"copy-{n}", text=" ".join([*page, extra])) for n, extra in enumerate(varied(4, seed=30))]
    others = [Record(id=f"page-{n}", text=" ".join(varied(12, seed=40 + n))) for n in range(20)]
    found = [f for f in scan([*copies, *others]).findings if f.kind == "sentence"]
    assert len(found) == 1
    assert "share 12 whole sentences" in found[0].why
