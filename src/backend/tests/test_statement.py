"""Reading the amounts of a statement of benefits in code. Run from src/backend: uv run pytest"""

from __future__ import annotations

import asyncio
from datetime import date
from pathlib import Path

import pytest

import documents
import statement

DATA = Path(__file__).parents[3] / "data"

# What Apertus wrote for a photo of data/synthetic_leistungsabrechnung.pdf: the table as Markdown.
PHOTO = """\
Leistungsabrechnung Grundversicherung (ambulant)

| Leistung          | Betrag CHF | Franchise CHF | Selbstbehalt CHF | Vergütung CHF |
|------------------|------------|---------------|------------------|---------------|
| Konsultation     | 180.00     | 180.00        | 0.00             | 0.00          |
| Laboruntersuchung| 420.00     | 320.00        | 10.00            | 90.00         |
| Röntgenaufnahme  | 600.00     | 0.00          | 60.00            | 540.00        |
| **Total**        | **1'200.00** | **500.00**    | **70.00**        | **630.00**    |

Ihr Anteil in dieser Abrechnung: CHF 570.00 (Franchise CHF 500.00 + Selbstbehalt CHF 70.00)

Vergütung durch Ihre Krankenversicherung: CHF 630.00

Franchise im Kalenderjahr 2026: CHF 500.00 von CHF 500.00 ausgeschöpft
Selbstbehalt im Kalenderjahr 2026: CHF 70.00 von max. CHF 700.00
"""


def lines(total, deductible_part, copay_part, reimbursed, deductible_year, copay_year, own_share=None):
    """A statement in the layout of the sample bills, as the text layer of the PDF gives it."""
    own_share = deductible_part + copay_part if own_share is None else own_share
    return (
        f"Total {total:.2f} {deductible_part:.2f} {copay_part:.2f} {reimbursed:.2f}\n"
        f"Ihr Anteil in dieser Abrechnung: CHF {own_share:.2f}\n"
        f"Vergütung durch Ihre Krankenversicherung: CHF {reimbursed:.2f}\n"
        f"Franchise im Kalenderjahr 2026: CHF {deductible_year[0]:.2f} von CHF {deductible_year[1]:.2f} ausgeschöpft\n"
        f"Selbstbehalt im Kalenderjahr 2026: CHF {copay_year[0]:.2f} von max. CHF {copay_year[1]:.2f}\n"
    )


def pdf_text(name: str) -> str:
    return asyncio.run(documents.read((DATA / name).read_bytes(), name)).text


def test_sample_bill_anna_as_pdf():
    read = statement.read(pdf_text("synthetic_leistungsabrechnung.pdf"))
    assert (read.total, read.deductible_part, read.copay_part, read.reimbursed) == (1200, 500, 70, 630)
    assert (read.deductible, read.deductible_used, read.copay_used, read.copay_cap) == (500, 500, 70, 700)
    share = statement.split(read)
    # "500 von 500 ausgeschöpft" includes this statement: nothing had counted before it.
    assert share.deductible_paid_before == 0
    assert (share.insured_pays, share.insurer_pays) == (570, 630)


def test_sample_bill_lea_as_pdf():
    read = statement.read(pdf_text("synthetic_leistungsabrechnung_v2.pdf"))
    assert (read.total, read.own_share, read.reimbursed) == (1200, 1200, 0)
    assert (read.deductible, read.deductible_used) == (2500, 1200)
    share = statement.split(read)
    assert share.deductible_paid_before == 0
    assert (share.deductible_part, share.copay_part, share.insurer_pays) == (1200, 0, 0)


def test_photo_of_the_sample_bill_reads_like_the_pdf():
    assert statement.read(PHOTO) == statement.read(pdf_text("synthetic_leistungsabrechnung.pdf"))


def test_what_counted_before_is_the_years_amount_minus_this_statement():
    # CHF 300 of the deductible and CHF 40 co-payment had counted before this statement.
    read = statement.read(lines(1200, 200, 100, 900, (500, 500), (140, 700)))
    share = statement.split(read)
    assert (share.deductible_paid_before, share.copay_paid_before) == (300, 40)
    assert (share.insured_pays, share.insurer_pays) == (300, 900)


def test_cap_for_a_child():
    read = statement.read(lines(5000, 0, 350, 4650, (0, 0), (350, 350)))
    share = statement.split(read)
    assert share.copay_cap == 350
    assert share.insured_pays == 350


@pytest.mark.parametrize(
    "text",
    [
        "Arztrechnung\nKonsultation 120.00\nLabor 80.00\nTotal CHF 200.00",
        "Leistungsabrechnung\nRechnungsbetrag 500.00\nFranchise -150.00\nSelbstbehalt -35.00\nVergütung an Sie 315.00",
        PHOTO.replace("Ihr Anteil in dieser Abrechnung: CHF 570.00", "Ihr Anteil in dieser Abrechnung: CHF 510.00"),
        PHOTO.replace("**630.00**", "**680.00**"),
        PHOTO.replace("CHF 500.00 von CHF 500.00", "CHF 300.00 von CHF 500.00"),
        PHOTO + PHOTO.replace("1'200.00", "1'300.00"),
    ],
    ids=[
        "a doctor's bill",
        "a statement in another layout",
        "own share misread",
        "reimbursement misread in the table",
        "less of the deductible used this year than on this statement",
        "two statements",
    ],
)
def test_not_a_statement_whose_amounts_add_up(text):
    assert statement.read(text) is None


def test_statement_with_rules_the_calculator_does_not_model():
    # 20 % co-payment on an original drug: the printed amounts add up, but 10 % does not give them.
    read = statement.read(lines(1000, 500, 100, 400, (500, 500), (100, 700)))
    assert read.own_share == 600
    assert statement.split(read) is None


def test_who_and_when_are_read_too():
    anna = statement.read(pdf_text("synthetic_leistungsabrechnung.pdf"))
    lea = statement.read(pdf_text("synthetic_leistungsabrechnung_v2.pdf"))
    assert (anna.person, anna.treated, anna.year) == ("Anna Beispiel", date(2026, 11, 10), 2026)
    assert lea.person == "Lea Beispiel"
    # A photo's table without the header: the amounts are read, who and when are not.
    assert (statement.read(PHOTO).person, statement.read(PHOTO).treated) == (None, None)


# The Italian labels of a mock statement (mock/make_invoices.py), with the amounts of the sample bill.
ITALIAN = """\
Persona assicurata: Daniele Daniele
Trattamento: 30.08.2026
Prestazione Importo CHF Franchigia CHF Aliquota CHF Rimborso CHF
Totale 1'200.00 500.00 70.00 630.00
La sua partecipazione in questo conteggio: CHF 570.00 (franchigia CHF 500.00 + aliquota percentuale CHF 70.00)
Rimborso da parte della sua cassa malati: CHF 630.00
Franchigia nell'anno civile 2026: CHF 500.00 di CHF 500.00 utilizzati
Aliquota percentuale nell'anno civile 2026: CHF 70.00 di max. CHF 700.00
"""


def test_a_statement_in_italian_reads_like_one_in_german():
    read = statement.read(ITALIAN)
    assert read == statement.read(pdf_text("synthetic_leistungsabrechnung.pdf"))
    assert (read.person, read.treated, read.year) == ("Daniele Daniele", date(2026, 8, 30), 2026)


# The French labels of a mock statement, with the amounts of the sample bill; the explanation
# below names "la personne assurée" too, which is not who the statement is for.
FRENCH = """\
Personne assurée: Alba Alba
Traitement: 08.09.2026
Prestation Montant CHF Franchise CHF Quote-part CHF Remboursement CHF
Total 1'200.00 500.00 70.00 630.00
Votre participation dans ce décompte: CHF 570.00 (franchise CHF 500.00 + quote-part CHF 70.00)
Remboursement par votre assurance-maladie: CHF 630.00
Franchise pour l'année civile 2026: CHF 500.00 sur CHF 500.00 utilisés
Quote-part pour l'année civile 2026: CHF 70.00 sur max. CHF 700.00
Explication: sur ces coûts, la personne assurée paie 10 % de quote-part.
"""


def test_a_statement_in_french_reads_like_one_in_german():
    read = statement.read(FRENCH)
    assert read == statement.read(pdf_text("synthetic_leistungsabrechnung.pdf"))
    assert (read.person, read.treated, read.year) == ("Alba Alba", date(2026, 9, 8), 2026)
