"""Writes synthetic statements of benefits for the mock users (users.py).

Each mock user gets 2 to 5 statements in the layout of data/synthetic_leistungsabrechnung.pdf,
the layout statement.py reads, over one calendar year: each statement uses up what is
left of the user's deductible and of the 700 francs of co-payment. The split is the
calculator's (calculator.cost_share), so the voicebot arrives at the printed amounts.
A fixed random seed makes the files the same at every run. Every page says that the
document is synthetic.

Writes invoices/<insurance number>/<date>.pdf and invoices.json next to this file,
which __init__.py reads (file, date, question of the chat).

Run from src/backend (fpdf2 is needed only here, not by the API):
    uv run --with fpdf2 python -m mock.make_invoices
    uv run --with fpdf2 python -m mock.make_invoices --seed 7
"""

from __future__ import annotations

import argparse
import json
import random
import shutil
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from calculator import COPAY_CAP_ADULT, COPAY_RATE, cost_share
from mock.users import USERS, MockUser

OUT = Path(__file__).parent
YEAR = 2026
LAST_DAY = date(YEAR, 12, 3)  # statements are dated before the hackathon

# Who bills, and what: service and the range of its amount in francs (all fictional).
PROVIDERS = [
    ("Hausarztpraxis am Park (fiktiv), Dr. med. L. Brunner", [
        ("Konsultation, erste 5 Min.", 18, 25), ("Konsultation, jede weiteren 5 Min.", 30, 60),
        ("Laboruntersuchung", 40, 160), ("Blutentnahme", 12, 20), ("Medikamente aus der Praxis", 25, 90),
    ]),
    ("Gruppenpraxis Seefeld (fiktiv), Dr. med. M. Rossi", [
        ("Konsultation", 80, 180), ("Elektrokardiogramm (EKG)", 50, 90), ("Laboruntersuchung", 60, 220),
        ("Impfung", 30, 70),
    ]),
    ("Physiotherapie Zentrum (fiktiv)", [
        ("Physiotherapie, Sitzung 1-3", 140, 160), ("Physiotherapie, Sitzung 4-6", 140, 160),
        ("Physiotherapie, Sitzung 7-9", 140, 160),
    ]),
    ("Dermatologie am Platz (fiktiv), Dr. med. S. Meier", [
        ("Dermatologische Konsultation", 120, 220), ("Entfernung einer Hautveränderung", 180, 420),
        ("Histologische Untersuchung", 90, 180),
    ]),
    ("Radiologie Mitte (fiktiv)", [
        ("Röntgenaufnahme", 120, 380), ("Ultraschalluntersuchung", 180, 320), ("Befundbericht", 40, 80),
    ]),
    ("Spital Beispiel, Notfallstation ambulant (fiktiv)", [
        ("Notfallkonsultation", 180, 320), ("Wundversorgung", 90, 260), ("Röntgenaufnahme", 140, 300),
        ("Gipsverband", 120, 240),
    ]),
]

QUESTIONS = [
    "Was muss ich von dieser Abrechnung selbst bezahlen?",
    "Können Sie mir diese Abrechnung erklären?",
    "Wie viel übernimmt die Krankenkasse bei dieser Rechnung?",
    "Warum muss ich hier etwas selbst bezahlen?",
    "Wie setzt sich mein Anteil auf dieser Abrechnung zusammen?",
]

FIVE_CENTS = Decimal("0.05")


@dataclass
class Line:
    service: str
    amount: Decimal
    deductible: Decimal = Decimal(0)
    copay: Decimal = Decimal(0)

    @property
    def reimbursed(self) -> Decimal:
        return self.amount - self.deductible - self.copay


def money(amount: Decimal) -> str:
    """1'234.50, as on the sample statement."""
    return f"{amount:,.2f}".replace(",", "'")


def _amount(rng: random.Random, low: int, high: int) -> Decimal:
    """An amount between low and high francs, in steps of 5 centimes like a real bill."""
    return Decimal(rng.randint(low * 20, high * 20)) * FIVE_CENTS


def split_lines(lines: list[Line], deductible_part: Decimal, copay_part: Decimal) -> None:
    """Spreads the statement's deductible and co-payment over its lines, in order, as the sample does."""
    rest = deductible_part
    for line in lines:
        line.deductible = min(line.amount, rest)
        rest -= line.deductible
    copay_rest = copay_part
    for line in lines:
        share = min(((line.amount - line.deductible) * COPAY_RATE).quantize(Decimal("0.01")), copay_rest)
        line.copay, copay_rest = share, copay_rest - share
    if copay_rest:  # rounding: the last line with a co-payment takes the remainder
        last = next(line for line in reversed(lines) if line.amount > line.deductible)
        last.copay += copay_rest


def statements_for(user: MockUser, rng: random.Random) -> list[dict]:
    number, name, street, town, deductible = user.insurance_number, user.name, user.street, user.town, user.deductible
    count = rng.randint(2, 5)
    days = sorted(rng.sample(range(10, (LAST_DAY - date(YEAR, 1, 1)).days - 20), count))
    deductible_used = copay_used = Decimal(0)
    made = []
    for n, day in enumerate(days, start=1):
        provider, services = rng.choice(PROVIDERS)
        chosen = rng.sample(services, rng.randint(2, min(4, len(services))))
        lines = [Line(service, _amount(rng, low, high)) for service, low, high in chosen]
        total = sum((line.amount for line in lines), Decimal(0))
        share = cost_share(total, deductible, deductible_used, copay_used)
        split_lines(lines, share.deductible_part, share.copay_part)
        deductible_used += share.deductible_part
        copay_used += share.copay_part
        treated = date(YEAR, 1, 1) + timedelta(days=day)
        issued = treated + timedelta(days=rng.randint(5, 18))
        made.append({
            "number": number, "name": name, "street": street, "town": town,
            "statement_no": f"{rng.randint(1000, 9999)} {rng.randint(1000, 9999)}",
            "issued": issued, "treated": treated, "provider": provider, "lines": lines,
            "share": share, "deductible": deductible,
            "deductible_used": deductible_used, "copay_used": copay_used,
            "question": QUESTIONS[(n + int(number[0])) % len(QUESTIONS)],
        })
    return made


def _explanation(s: dict) -> str:
    share, first = s["share"], s["name"].split()[0]
    if share.deductible_part and not share.copay_part:
        what = (f"Alle Leistungen liegen innerhalb der Franchise von CHF {money(s['deductible'])}. "
                f"Deshalb trägt {first} diese Abrechnung selbst.")
    elif share.deductible_part:
        what = (f"Mit dieser Abrechnung ist die Franchise von CHF {money(s['deductible'])} aufgebraucht; "
                "von den Kosten darüber trägt die versicherte Person 10 %.")
    elif share.copay_part:
        what = "Die Franchise war schon aufgebraucht; von diesen Kosten trägt die versicherte Person 10 % Selbstbehalt."
    else:
        what = "Franchise und Selbstbehalt sind in diesem Jahr schon erreicht; die Versicherung übernimmt alles."
    return ("Erklärung: Die Franchise ist der Betrag, den Sie im Kalenderjahr selbst tragen, bevor die Versicherung "
            "zahlt. Danach beteiligen Sie sich mit dem Selbstbehalt von 10 % der übersteigenden Kosten, höchstens "
            f"CHF 700 pro Kalenderjahr (Erwachsene). {what} Beträge und Zeilen sind frei erfunden.")


def write_pdf(s: dict, path: Path) -> None:
    from fpdf import FPDF  # only for this script

    share = s["share"]
    pdf = FPDF(format="A4")
    pdf.set_title("SYNTHETISCHES BEISPIEL - Leistungsabrechnung (nicht echt)")
    pdf.set_auto_page_break(False)
    pdf.add_page()
    pdf.set_margins(18, 16, 18)
    pdf.set_y(14)
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_text_color(190, 30, 45)
    pdf.cell(0, 5, "SYNTHETISCHES BEISPIEL FÜR DIE HACKATHON-CHALLENGE - KEIN ECHTES DOKUMENT", new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 50, 125)
    pdf.ln(6)
    pdf.set_font("Helvetica", "", 10)
    for text in (s["name"], s["street"], s["town"]):
        pdf.cell(0, 5, text, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(6)
    for label, value in (
        ("Versicherte Person", s["name"]),
        ("Versicherten-Nr.", s["number"]),
        ("Leistungsabrechnung Nr.", s["statement_no"]),
        ("Datum", s["issued"].strftime("%d.%m.%Y")),
        ("Behandlung", s["treated"].strftime("%d.%m.%Y")),
    ):
        pdf.cell(0, 5, f"{label}: {value}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(5)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 7, "Leistungsabrechnung Grundversicherung (ambulant)", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, f"Rechnungssteller: {s['provider']}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    widths = (62, 24, 28, 32, 28)
    rows = [("Leistung", "Betrag CHF", "Franchise CHF", "Selbstbehalt CHF", "Vergütung CHF")]
    rows += [(l.service, money(l.amount), money(l.deductible), money(l.copay), money(l.reimbursed)) for l in s["lines"]]
    rows.append(("Total", money(share.invoice), money(share.deductible_part), money(share.copay_part),
                 money(share.insurer_pays)))
    for i, row in enumerate(rows):
        bold = i in (0, len(rows) - 1)
        pdf.set_font("Helvetica", "B" if bold else "", 9)
        pdf.set_fill_color(236, 240, 247)
        for j, (text, width) in enumerate(zip(row, widths)):
            pdf.cell(width, 7, text, border="B", align="L" if j == 0 else "R", fill=bold)
        pdf.ln(7)
    pdf.ln(5)

    own = share.insured_pays
    if share.deductible_part and share.copay_part:
        detail = f" (Franchise CHF {money(share.deductible_part)} + Selbstbehalt CHF {money(share.copay_part)})"
    elif share.deductible_part:
        detail = " (vollständig Franchise)"
    elif share.copay_part:
        detail = " (vollständig Selbstbehalt)"
    else:
        detail = ""
    open_deductible = s["deductible"] - s["deductible_used"]
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 6, f"Ihr Anteil in dieser Abrechnung: CHF {money(own)}{detail}", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    lines_after = [
        f"Vergütung durch Ihre Krankenversicherung: CHF {money(share.insurer_pays)}",
        f"Franchise im Kalenderjahr {YEAR}: CHF {money(s['deductible_used'])} von CHF {money(s['deductible'])} "
        f"ausgeschöpft" + (f", CHF {money(open_deductible)} offen" if open_deductible else ""),
        f"Selbstbehalt im Kalenderjahr {YEAR}: CHF {money(s['copay_used'])} von max. CHF {money(COPAY_CAP_ADULT)}",
    ]
    for text in lines_after:
        pdf.cell(0, 6, text, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    pdf.set_font("Helvetica", "", 8)
    pdf.multi_cell(0, 4, _explanation(s), new_x="LMARGIN", new_y="NEXT")
    pdf.set_y(-26)
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_text_color(190, 30, 45)
    pdf.cell(0, 5, "SYNTHETISCHES BEISPIEL", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 7)
    pdf.set_text_color(90, 90, 90)
    pdf.multi_cell(0, 3.5, "Synthetisches Beispieldokument, erstellt für die Hack-Apertus-Challenge (Basel, "
                   "04.-05.12.2026). Keine Personen, Nummern, Praxen oder Adressen sind real.")
    path.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(path))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seed", type=int, default=2026, help="random seed (default: 2026)")
    args = parser.parse_args()
    rng = random.Random(args.seed)

    folder = OUT / "invoices"
    shutil.rmtree(folder, ignore_errors=True)
    manifest = []
    for user in USERS:
        number = user.insurance_number
        for s in statements_for(user, rng):
            relative = Path("invoices") / number / f"leistungsabrechnung_{s['treated']:%Y-%m-%d}.pdf"
            write_pdf(s, OUT / relative)
            manifest.append({
                "user": number, "file": relative.as_posix(), "issued": s["issued"].isoformat(),
                "question": s["question"],
            })
    (OUT / "invoices.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    print(f"Wrote {len(manifest)} statements for {len(USERS)} users to {folder}.")


if __name__ == "__main__":
    main()
