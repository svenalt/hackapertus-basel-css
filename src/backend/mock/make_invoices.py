"""Writes synthetic statements of benefits for the mock users (users.py).

Each mock user gets 2 to 5 statements in the layout of data/synthetic_leistungsabrechnung.pdf,
the layout statement.py reads, in the user's language (German, French or Italian: the
labels statement.py knows; English gets German), over one calendar year: each statement uses up what is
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

# The services and providers above in Italian, for users who chose Italian.
ITALIAN = {
    "Hausarztpraxis am Park (fiktiv), Dr. med. L. Brunner": "Studio medico al Parco (fittizio), Dr. med. L. Brunner",
    "Gruppenpraxis Seefeld (fiktiv), Dr. med. M. Rossi": "Studio medico associato Seefeld (fittizio), Dr. med. M. Rossi",
    "Physiotherapie Zentrum (fiktiv)": "Centro di fisioterapia (fittizio)",
    "Dermatologie am Platz (fiktiv), Dr. med. S. Meier": "Dermatologia in Piazza (fittizio), Dr. med. S. Meier",
    "Radiologie Mitte (fiktiv)": "Radiologia Centro (fittizio)",
    "Spital Beispiel, Notfallstation ambulant (fiktiv)": "Ospedale Esempio, pronto soccorso ambulatoriale (fittizio)",
    "Konsultation, erste 5 Min.": "Consultazione, primi 5 min.",
    "Konsultation, jede weiteren 5 Min.": "Consultazione, ogni 5 min. successivi",
    "Laboruntersuchung": "Analisi di laboratorio",
    "Blutentnahme": "Prelievo di sangue",
    "Medikamente aus der Praxis": "Medicamenti dello studio medico",
    "Konsultation": "Consultazione",
    "Elektrokardiogramm (EKG)": "Elettrocardiogramma (ECG)",
    "Impfung": "Vaccinazione",
    "Physiotherapie, Sitzung 1-3": "Fisioterapia, seduta 1-3",
    "Physiotherapie, Sitzung 4-6": "Fisioterapia, seduta 4-6",
    "Physiotherapie, Sitzung 7-9": "Fisioterapia, seduta 7-9",
    "Dermatologische Konsultation": "Consultazione dermatologica",
    "Entfernung einer Hautveränderung": "Asportazione di una lesione cutanea",
    "Histologische Untersuchung": "Esame istologico",
    "Röntgenaufnahme": "Radiografia",
    "Ultraschalluntersuchung": "Ecografia",
    "Befundbericht": "Referto",
    "Notfallkonsultation": "Consultazione di pronto soccorso",
    "Wundversorgung": "Medicazione di una ferita",
    "Gipsverband": "Ingessatura",
}

# The services and providers above in French, for users who chose French.
FRENCH = {
    "Hausarztpraxis am Park (fiktiv), Dr. med. L. Brunner": "Cabinet médical du Parc (fictif), Dr méd. L. Brunner",
    "Gruppenpraxis Seefeld (fiktiv), Dr. med. M. Rossi": "Cabinet de groupe Seefeld (fictif), Dr méd. M. Rossi",
    "Physiotherapie Zentrum (fiktiv)": "Centre de physiothérapie (fictif)",
    "Dermatologie am Platz (fiktiv), Dr. med. S. Meier": "Dermatologie de la Place (fictif), Dr méd. S. Meier",
    "Radiologie Mitte (fiktiv)": "Radiologie Centre (fictif)",
    "Spital Beispiel, Notfallstation ambulant (fiktiv)": "Hôpital Exemple, urgences ambulatoires (fictif)",
    "Konsultation, erste 5 Min.": "Consultation, 5 premières min.",
    "Konsultation, jede weiteren 5 Min.": "Consultation, chaque 5 min. supplémentaires",
    "Laboruntersuchung": "Analyse de laboratoire",
    "Blutentnahme": "Prise de sang",
    "Medikamente aus der Praxis": "Médicaments du cabinet",
    "Konsultation": "Consultation",
    "Elektrokardiogramm (EKG)": "Électrocardiogramme (ECG)",
    "Impfung": "Vaccination",
    "Physiotherapie, Sitzung 1-3": "Physiothérapie, séance 1-3",
    "Physiotherapie, Sitzung 4-6": "Physiothérapie, séance 4-6",
    "Physiotherapie, Sitzung 7-9": "Physiothérapie, séance 7-9",
    "Dermatologische Konsultation": "Consultation dermatologique",
    "Entfernung einer Hautveränderung": "Ablation d'une lésion cutanée",
    "Histologische Untersuchung": "Examen histologique",
    "Röntgenaufnahme": "Radiographie",
    "Ultraschalluntersuchung": "Échographie",
    "Befundbericht": "Rapport médical",
    "Notfallkonsultation": "Consultation d'urgence",
    "Wundversorgung": "Soins d'une plaie",
    "Gipsverband": "Plâtre",
}

# The printed words of a statement, by language.
LABELS = {
    "de": {
        "file": "leistungsabrechnung", "pdf_title": "SYNTHETISCHES BEISPIEL - Leistungsabrechnung (nicht echt)",
        "banner": "SYNTHETISCHES BEISPIEL FÜR DIE HACKATHON-CHALLENGE - KEIN ECHTES DOKUMENT",
        "person": "Versicherte Person", "number": "Versicherten-Nr.", "statement_no": "Leistungsabrechnung Nr.",
        "date": "Datum", "treated": "Behandlung", "title": "Leistungsabrechnung Grundversicherung (ambulant)",
        "provider": "Rechnungssteller",
        "columns": ("Leistung", "Betrag CHF", "Franchise CHF", "Selbstbehalt CHF", "Vergütung CHF"), "total": "Total",
        "both": " (Franchise CHF {d} + Selbstbehalt CHF {c})", "all_deductible": " (vollständig Franchise)",
        "all_copay": " (vollständig Selbstbehalt)", "own": "Ihr Anteil in dieser Abrechnung: CHF {amount}{detail}",
        "reimbursed": "Vergütung durch Ihre Krankenversicherung: CHF {amount}",
        "deductible_year": "Franchise im Kalenderjahr {year}: CHF {used} von CHF {level} ausgeschöpft",
        "open": ", CHF {amount} offen",
        "copay_year": "Selbstbehalt im Kalenderjahr {year}: CHF {used} von max. CHF {cap}",
        "footer_title": "SYNTHETISCHES BEISPIEL",
        "footer": "Synthetisches Beispieldokument, erstellt für die Hack-Apertus-Challenge (Basel, 04.-05.12.2026). "
                  "Keine Personen, Nummern, Praxen oder Adressen sind real.",
        "within": "Alle Leistungen liegen innerhalb der Franchise von CHF {level}. Deshalb trägt {first} diese "
                  "Abrechnung selbst.",
        "used_up": "Mit dieser Abrechnung ist die Franchise von CHF {level} aufgebraucht; von den Kosten darüber "
                   "trägt die versicherte Person 10 %.",
        "copay_only": "Die Franchise war schon aufgebraucht; von diesen Kosten trägt die versicherte Person 10 % "
                      "Selbstbehalt.",
        "nothing": "Franchise und Selbstbehalt sind in diesem Jahr schon erreicht; die Versicherung übernimmt alles.",
        "explanation": "Erklärung: Die Franchise ist der Betrag, den Sie im Kalenderjahr selbst tragen, bevor die "
                       "Versicherung zahlt. Danach beteiligen Sie sich mit dem Selbstbehalt von 10 % der "
                       "übersteigenden Kosten, höchstens CHF 700 pro Kalenderjahr (Erwachsene). {what} Beträge und "
                       "Zeilen sind frei erfunden.",
    },
    "fr": {
        "file": "decompte_prestations",
        "pdf_title": "EXEMPLE SYNTHÉTIQUE - Décompte de prestations (non authentique)",
        "banner": "EXEMPLE SYNTHÉTIQUE POUR LE HACKATHON-CHALLENGE - PAS UN DOCUMENT AUTHENTIQUE",
        "person": "Personne assurée", "number": "N° d'assuré", "statement_no": "Décompte de prestations n°",
        "date": "Date", "treated": "Traitement",
        "title": "Décompte de prestations assurance de base (ambulatoire)",
        "provider": "Fournisseur de prestations",
        "columns": ("Prestation", "Montant CHF", "Franchise CHF", "Quote-part CHF", "Remboursement CHF"),
        "widths": (52, 24, 28, 30, 40),  # "Remboursement CHF" is longer than "Vergütung CHF"
        "total": "Total",
        "both": " (franchise CHF {d} + quote-part CHF {c})", "all_deductible": " (entièrement franchise)",
        "all_copay": " (entièrement quote-part)",
        "own": "Votre participation dans ce décompte: CHF {amount}{detail}",
        "reimbursed": "Remboursement par votre assurance-maladie: CHF {amount}",
        "deductible_year": "Franchise pour l'année civile {year}: CHF {used} sur CHF {level} utilisés",
        "open": ", CHF {amount} encore ouverts",
        "copay_year": "Quote-part pour l'année civile {year}: CHF {used} sur max. CHF {cap}",
        "footer_title": "EXEMPLE SYNTHÉTIQUE",
        "footer": "Document d'exemple synthétique, créé pour le Hack-Apertus-Challenge (Bâle, 04-05.12.2026). "
                  "Aucune personne, aucun numéro, cabinet ou adresse n'est réel.",
        "within": "Toutes les prestations sont comprises dans la franchise de CHF {level}. C'est pourquoi {first} "
                  "paie ce décompte entièrement.",
        "used_up": "Avec ce décompte, la franchise de CHF {level} est épuisée; sur les coûts qui la dépassent, la "
                   "personne assurée paie 10 %.",
        "copay_only": "La franchise était déjà épuisée; sur ces coûts, la personne assurée paie 10 % de quote-part.",
        "nothing": "La franchise et la quote-part sont déjà atteintes cette année; l'assurance prend tout en charge.",
        "explanation": "Explication: la franchise est le montant que vous payez vous-même pendant l'année civile "
                       "avant que l'assurance ne paie. Ensuite, vous participez avec une quote-part de 10 % des "
                       "coûts qui la dépassent, au maximum CHF 700 par année civile (adultes). {what} Les montants "
                       "et les lignes sont inventés.",
    },
    "it": {
        "file": "conteggio_prestazioni",
        "pdf_title": "ESEMPIO SINTETICO - Conteggio delle prestazioni (non autentico)",
        "banner": "ESEMPIO SINTETICO PER LA HACKATHON-CHALLENGE - NON È UN DOCUMENTO AUTENTICO",
        "person": "Persona assicurata", "number": "N. assicurato", "statement_no": "Conteggio delle prestazioni n.",
        "date": "Data", "treated": "Trattamento",
        "title": "Conteggio delle prestazioni assicurazione di base (ambulatoriale)",
        "provider": "Fornitore di prestazioni",
        "columns": ("Prestazione", "Importo CHF", "Franchigia CHF", "Aliquota CHF", "Rimborso CHF"),
        "total": "Totale",
        "both": " (franchigia CHF {d} + aliquota percentuale CHF {c})", "all_deductible": " (interamente franchigia)",
        "all_copay": " (interamente aliquota percentuale)",
        "own": "La sua partecipazione in questo conteggio: CHF {amount}{detail}",
        "reimbursed": "Rimborso da parte della sua cassa malati: CHF {amount}",
        "deductible_year": "Franchigia nell'anno civile {year}: CHF {used} di CHF {level} utilizzati",
        "open": ", CHF {amount} ancora aperti",
        "copay_year": "Aliquota percentuale nell'anno civile {year}: CHF {used} di max. CHF {cap}",
        "footer_title": "ESEMPIO SINTETICO",
        "footer": "Documento di esempio sintetico, creato per la Hack-Apertus-Challenge (Basilea, 04.-05.12.2026). "
                  "Nessuna persona, numero, studio medico o indirizzo è reale.",
        "within": "Tutte le prestazioni rientrano nella franchigia di CHF {level}. Per questo {first} paga questo "
                  "conteggio interamente.",
        "used_up": "Con questo conteggio la franchigia di CHF {level} è esaurita; dei costi che la superano la "
                   "persona assicurata paga il 10 %.",
        "copay_only": "La franchigia era già esaurita; di questi costi la persona assicurata paga il 10 % di "
                      "aliquota percentuale.",
        "nothing": "Franchigia e aliquota percentuale sono già raggiunte quest'anno; l'assicurazione paga tutto.",
        "explanation": "Spiegazione: la franchigia è l'importo che paga da sé nell'anno civile prima che "
                       "l'assicurazione paghi. Poi partecipa con l'aliquota percentuale del 10 % dei costi che la "
                       "superano, al massimo CHF 700 per anno civile (adulti). {what} Importi e righe sono "
                       "inventati.",
    },
}

QUESTIONS = [
    "Was muss ich von dieser Abrechnung selbst bezahlen?",
    "Können Sie mir diese Abrechnung erklären?",
    "Wie viel übernimmt die Krankenkasse bei dieser Rechnung?",
    "Warum muss ich hier etwas selbst bezahlen?",
    "Wie setzt sich mein Anteil auf dieser Abrechnung zusammen?",
]
QUESTIONS_FR = [
    "Combien dois-je payer moi-même sur ce décompte?",
    "Pouvez-vous m'expliquer ce décompte?",
    "Combien la caisse-maladie prend-elle en charge sur cette facture?",
    "Pourquoi dois-je payer quelque chose moi-même ici?",
    "Comment se compose ma part sur ce décompte?",
]
QUESTIONS_IT = [
    "Quanto devo pagare io di questo conteggio?",
    "Mi può spiegare questo conteggio?",
    "Quanto paga la cassa malati per questa fattura?",
    "Perché qui devo pagare qualcosa io?",
    "Come si compone la mia parte in questo conteggio?",
]


def language_of(user: MockUser) -> str:
    """The language of the user's statements: theirs, if a statement can be written in it; else German."""
    return user.language if user.language in LABELS else "de"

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
        language = language_of(user)
        names = {"it": ITALIAN, "fr": FRENCH}.get(language)
        translate = (lambda text: names[text]) if names else (lambda text: text)
        for line in lines:
            line.service = translate(line.service)
        made.append({
            "language": language,
            "number": number, "name": name, "street": street, "town": town,
            "statement_no": f"{rng.randint(1000, 9999)} {rng.randint(1000, 9999)}",
            "issued": issued, "treated": treated, "provider": translate(provider), "lines": lines,
            "share": share, "deductible": deductible,
            "deductible_used": deductible_used, "copay_used": copay_used,
            "question": {"it": QUESTIONS_IT, "fr": QUESTIONS_FR}.get(language, QUESTIONS)[(n + int(number[0])) % len(QUESTIONS)],
        })
    return made


def _explanation(s: dict) -> str:
    share, first, words = s["share"], s["name"].split()[0], LABELS[s["language"]]
    level = money(s["deductible"])
    if share.deductible_part and not share.copay_part:
        what = words["within"].format(level=level, first=first)
    elif share.deductible_part:
        what = words["used_up"].format(level=level)
    elif share.copay_part:
        what = words["copay_only"]
    else:
        what = words["nothing"]
    return words["explanation"].format(what=what)


def write_pdf(s: dict, path: Path) -> None:
    from fpdf import FPDF  # only for this script

    share, words = s["share"], LABELS[s["language"]]
    pdf = FPDF(format="A4")
    pdf.set_title(words["pdf_title"])
    pdf.set_auto_page_break(False)
    pdf.add_page()
    pdf.set_margins(18, 16, 18)
    pdf.set_y(14)
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_text_color(190, 30, 45)
    pdf.cell(0, 5, words["banner"], new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 50, 125)
    pdf.ln(6)
    pdf.set_font("Helvetica", "", 10)
    for text in (s["name"], s["street"], s["town"]):
        pdf.cell(0, 5, text, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(6)
    for label, value in (
        (words["person"], s["name"]),
        (words["number"], s["number"]),
        (words["statement_no"], s["statement_no"]),
        (words["date"], s["issued"].strftime("%d.%m.%Y")),
        (words["treated"], s["treated"].strftime("%d.%m.%Y")),
    ):
        pdf.cell(0, 5, f"{label}: {value}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(5)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 7, words["title"], new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, f"{words['provider']}: {s['provider']}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    widths = words.get("widths", (62, 24, 28, 32, 28))
    rows = [words["columns"]]
    rows += [(l.service, money(l.amount), money(l.deductible), money(l.copay), money(l.reimbursed)) for l in s["lines"]]
    rows.append((words["total"], money(share.invoice), money(share.deductible_part), money(share.copay_part),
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
        detail = words["both"].format(d=money(share.deductible_part), c=money(share.copay_part))
    elif share.deductible_part:
        detail = words["all_deductible"]
    elif share.copay_part:
        detail = words["all_copay"]
    else:
        detail = ""
    open_deductible = s["deductible"] - s["deductible_used"]
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 6, words["own"].format(amount=money(own), detail=detail), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    lines_after = [
        words["reimbursed"].format(amount=money(share.insurer_pays)),
        words["deductible_year"].format(year=YEAR, used=money(s["deductible_used"]), level=money(s["deductible"]))
        + (words["open"].format(amount=money(open_deductible)) if open_deductible else ""),
        words["copay_year"].format(year=YEAR, used=money(s["copay_used"]), cap=money(COPAY_CAP_ADULT)),
    ]
    for text in lines_after:
        pdf.cell(0, 6, text, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    pdf.set_font("Helvetica", "", 8)
    pdf.multi_cell(0, 4, _explanation(s), new_x="LMARGIN", new_y="NEXT")
    pdf.set_y(-26)
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_text_color(190, 30, 45)
    pdf.cell(0, 5, words["footer_title"], new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 7)
    pdf.set_text_color(90, 90, 90)
    pdf.multi_cell(0, 3.5, words["footer"])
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
            relative = Path("invoices") / number / f"{LABELS[s['language']]['file']}_{s['treated']:%Y-%m-%d}.pdf"
            write_pdf(s, OUT / relative)
            manifest.append({
                "user": number, "file": relative.as_posix(), "issued": s["issued"].isoformat(),
                "question": s["question"],
            })
    (OUT / "invoices.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    print(f"Wrote {len(manifest)} statements for {len(USERS)} users to {folder}.")


if __name__ == "__main__":
    main()
