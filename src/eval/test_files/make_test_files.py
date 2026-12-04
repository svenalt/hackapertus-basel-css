"""Builds the document test files for the capabilities suite (test_cases_capabilities.json).

  bill_anna_photo.jpg   data/synthetic_leistungsabrechnung.pdf rendered as a picture
                        (macOS: qlmanage + sips), as if the customer sent a phone photo
  bill_lea.docx         the content of data/synthetic_leistungsabrechnung_v2.pdf as a
                        Word file (paragraphs plus a table), written without python-docx

Run from the repo root:  python3 src/eval/test_files/make_test_files.py
"""

from __future__ import annotations

import subprocess
import tempfile
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[2] / "data"


def photo() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        pdf = DATA / "synthetic_leistungsabrechnung.pdf"
        subprocess.run(["qlmanage", "-t", "-s", "1800", "-o", tmp, str(pdf)], check=True, capture_output=True)
        png = Path(tmp) / f"{pdf.name}.png"
        subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "80", str(png),
                        "--out", str(HERE / "bill_anna_photo.jpg")], check=True, capture_output=True)


PARAGRAPHS_BEFORE = [
    "SYNTHETISCHES BEISPIEL FÜR DIE HACKATHON-CHALLENGE – KEIN ECHTES DOKUMENT",
    "Lea Beispiel, Musterweg 12, 4000 Musterstadt",
    "Versicherte Person: Lea Beispiel",
    "Versicherten-Nr.: 000 000 001",
    "Leistungsabrechnung Nr.: 0000 0001",
    "Datum: 15.11.2026",
    "Behandlung: 10.11.2026",
    "Leistungsabrechnung Grundversicherung (ambulant)",
    "Rechnungssteller: Praxis Beispiel (fiktiv), Dr. med. Muster",
]
TABLE = [
    ["Leistung", "Betrag CHF", "Franchise CHF", "Selbstbehalt CHF", "Vergütung CHF"],
    ["Konsultation", "180.00", "180.00", "0.00", "0.00"],
    ["Laboruntersuchung", "420.00", "420.00", "0.00", "0.00"],
    ["Röntgenaufnahme", "600.00", "600.00", "0.00", "0.00"],
    ["Total", "1'200.00", "1'200.00", "0.00", "0.00"],
]
PARAGRAPHS_AFTER = [
    "Ihr Anteil in dieser Abrechnung: CHF 1'200.00 (vollständig Franchise)",
    "Vergütung durch Ihre Krankenversicherung: CHF 0.00",
    "Franchise im Kalenderjahr 2026: CHF 1'200.00 von CHF 2'500.00 ausgeschöpft, CHF 1'300.00 offen",
    "Selbstbehalt im Kalenderjahr 2026: CHF 0.00 von max. CHF 700.00",
    "Synthetisches Beispieldokument, erstellt für die Hack-Apertus-Challenge. Keine Personen, Nummern oder Adressen sind real.",
]


def _p(text: str) -> str:
    return f"<w:p><w:r><w:t xml:space=\"preserve\">{escape(text)}</w:t></w:r></w:p>"


def word() -> None:
    rows = "".join("<w:tr>" + "".join(f"<w:tc>{_p(cell)}</w:tc>" for cell in row) + "</w:tr>" for row in TABLE)
    body = "".join(map(_p, PARAGRAPHS_BEFORE)) + f"<w:tbl>{rows}</w:tbl>" + "".join(map(_p, PARAGRAPHS_AFTER))
    ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    document = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="{ns}"><w:body>{body}</w:body></w:document>'
    types = ('<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="xml" ContentType="application/xml"/>'
             '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
             "</Types>")
    rels = ('<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            "</Relationships>")
    with zipfile.ZipFile(HERE / "bill_lea.docx", "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", types)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", document)


if __name__ == "__main__":
    photo()
    word()
    print("wrote", ", ".join(p.name for p in sorted(HERE.glob("bill_*"))))
