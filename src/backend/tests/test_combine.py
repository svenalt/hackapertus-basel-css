"""Several documents of one question in one calculation. Run from src/backend: uv run pytest"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import combine
from combine import Item, Person
from statement import Statement


def statement(
    total,
    deductible_part,
    copay_part,
    deductible=300,
    deductible_used=None,
    copay_used=None,
    person="Sven Sven",
    treated=date(2026, 6, 23),
    year=2026,
    cap=700,
):
    """A statement as statement.read gives it; the year's amounts default to this statement alone."""
    total, deductible_part, copay_part = (Decimal(str(value)) for value in (total, deductible_part, copay_part))
    deductible_used = deductible_part if deductible_used is None else Decimal(str(deductible_used))
    copay_used = copay_part if copay_used is None else Decimal(str(copay_used))
    return Statement(
        total=total,
        deductible_part=deductible_part,
        copay_part=copay_part,
        reimbursed=total - deductible_part - copay_part,
        deductible=Decimal(deductible),
        deductible_used=deductible_used,
        copay_used=copay_used,
        copay_cap=Decimal(cap),
        person=person,
        treated=treated,
        year=year,
    )


def bill(amount) -> Item:
    return Item(invoice=Decimal(str(amount)))


def test_two_bills_carry_the_deductible_over():
    combined = combine.combine([bill(200), bill(200)], Person(deductible=Decimal(300)))
    first, second = combined.lines
    assert (first.share.deductible_part, first.share.copay_part) == (200, 0)
    # The second bill starts where the first left off: 100 of deductible, 10 % of the other 100.
    assert (second.share.deductible_part, second.share.copay_part) == (100, 10)
    assert combined.insured_pays == 310  # not 400, as two bills calculated apart would give
    assert combined.insurer_pays == 90
    assert combined.assumptions == ["nothing_paid_before", "adult", "bills_in_order_sent"]


def test_what_the_person_paid_before_counts_once():
    person = Person(deductible=Decimal(300), deductible_paid=Decimal(250), copay_paid=Decimal(0), child=False)
    combined = combine.combine([bill(100), bill(100)], person)
    assert [line.insured_pays for line in combined.lines] == [55, 10]
    assert combined.assumptions == ["bills_in_order_sent"]


def test_statements_count_as_printed():
    first = statement(646.65, 300, 34.67, deductible_used=300, copay_used=34.67)
    second = statement(500, 0, 50, deductible_used=300, copay_used=84.67, treated=date(2026, 9, 25))
    combined = combine.combine([Item(printed=first), Item(printed=second)])
    assert [line.kind for line in combined.lines] == ["statement", "statement"]
    assert combined.insured_pays == Decimal("384.67")
    assert combined.insurer_pays == Decimal("311.98") + 450
    # The state of the year is the newest statement's, whatever order they came in.
    reversed_ = combine.combine([Item(printed=second), Item(printed=first)])
    assert (reversed_.deductible_used, reversed_.copay_used) == (300, Decimal("84.67"))
    assert reversed_.assumptions == []


def test_a_bill_after_a_statement_starts_from_its_state():
    printed = statement(646.65, 300, 34.67, deductible_used=300, copay_used=34.67)
    combined = combine.combine([Item(printed=printed), bill(400)])
    calculated = combined.lines[1].share
    assert calculated.deductible_paid_before == 300
    assert calculated.copay_paid_before == Decimal("34.67")
    assert (calculated.deductible_part, calculated.copay_part) == (0, 40)
    assert combined.insured_pays == Decimal("374.67")
    assert combined.assumptions == ["bills_after_statements"]


def test_what_the_person_says_about_the_deductible_wins():
    printed = statement(646.65, 300, 34.67, deductible_used=300, copay_used=34.67)
    combined = combine.combine([Item(printed=printed), bill(400)], Person(deductible=Decimal(500)))
    assert combined.deductible == 500
    assert combined.lines[1].share.deductible_part == 200


def test_a_bill_settled_by_a_statement_counts_once():
    printed = statement(646.65, 300, 34.67)
    for items in ([bill(646.65), Item(printed=printed)], [Item(printed=printed), bill(646.65)]):
        combined = combine.combine(items, Person(deductible=Decimal(300)))
        assert sorted(line.kind for line in combined.lines) == ["settled", "statement"]
        assert combined.insured_pays == Decimal("334.67")


def test_the_same_statement_twice_counts_once():
    printed = statement(646.65, 300, 34.67)
    combined = combine.combine([Item(printed=printed), Item(printed=printed)])
    assert [line.kind for line in combined.lines] == ["statement", "settled"]
    assert combined.insured_pays == Decimal("334.67")


def test_statements_of_different_people_are_not_added_up():
    anna = statement(1200, 500, 70, deductible=500, person="Anna Beispiel", treated=date(2026, 11, 10))
    lea = statement(1200, 1200, 0, deductible=2500, person="Lea Beispiel", treated=date(2026, 11, 10))
    combined = combine.combine([Item(printed=anna), Item(printed=lea), bill(80)])
    assert combined.apart == "people"
    assert [line.kind for line in combined.lines] == ["statement", "statement", "apart"]
    text = combine.steps(combined, "de")
    assert text.startswith("Die Abrechnungen gehören zu verschiedenen versicherten Personen.")
    assert "Zusammen" not in text
    # Same treatment day on both: they are told apart by their number.
    assert "Dokument 1, Kosten von 1'200 Franken: davon 500 Franken Franchise und 70 Franken Selbstbehalt." in text
    assert "Dokument 2, Kosten von 1'200 Franken: davon 1'200 Franken Franchise" in text


def test_statements_of_different_years_are_not_added_up():
    combined = combine.combine([Item(printed=statement(100, 100, 0)), Item(printed=statement(100, 100, 0, year=2025))])
    assert combined.apart == "years"


def test_nothing_is_calculated_without_a_deductible():
    assert combine.combine([bill(200), bill(300)]) is None
    assert combine.combine([Item(), Item()]) is None


def test_a_document_without_an_amount_is_named():
    combined = combine.combine([bill(200), Item()], Person(deductible=Decimal(300)))
    assert [line.kind for line in combined.lines] == ["bill", "unread"]
    assert "Auf Dokument 2 finde ich keinen Betrag" in combine.steps(combined, "de")


def test_the_text_names_each_document_and_the_total():
    printed = statement(646.65, 300, 34.67, deductible_used=300, copay_used=34.67)
    combined = combine.combine([Item(printed=printed), bill(400)])
    assert combine.steps(combined, "de") == (
        "Abrechnung für die Behandlung vom 23.06.2026, Kosten von 646.65 Franken: davon 300 Franken Franchise und "
        "34.67 Franken Selbstbehalt. Sie zahlen 334.67 Franken, die Versicherung übernimmt 311.98 Franken. "
        "Dokument 2, Kosten von 400 Franken: davon 0 Franken Franchise und 40 Franken "
        "Selbstbehalt. Sie zahlen 40 Franken, die Versicherung übernimmt 360 Franken. Zusammen zahlen Sie "
        "374.67 Franken, die Versicherung übernimmt 671.98 Franken. Ihre Franchise von 300 Franken ist "
        "aufgebraucht. Bis zum Höchstbetrag des Selbstbehalts von 700 Franken pro Jahr fehlen noch 625.33 Franken."
    )
    assert combine.assumptions(combined, "de", 2026).startswith("Die Berechnung gilt für ambulante Behandlungen")


def test_the_text_exists_in_every_language():
    combined = combine.combine([bill(200), bill(200), Item()], Person(deductible=Decimal(300)))
    for language in combine.TEXTS:
        text = combine.steps(combined, language)
        assert "{" not in text and "310" in text
        assert "{" not in combine.assumptions(combined, language, 2026)
    assert set(combine.TEXTS["fr"]) == set(combine.TEXTS["de"]) == set(combine.TEXTS["it"]) == set(combine.TEXTS["en"])
