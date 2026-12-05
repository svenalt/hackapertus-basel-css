"""The past chats of the mock users: questions and answers written by hand from kb/."""

from __future__ import annotations

# Conversations: each turn is (question, answer text, knowledge base entries cited).
CONVERSATIONS: list[list[tuple[str, str, list[str]]]] = [
    [
        (
            "Was ist der Unterschied zwischen Franchise und Selbstbehalt?",
            "Die Franchise ist ein fester Jahresbetrag, den Sie selbst bezahlen, bevor sich die "
            "Krankenversicherung beteiligt; für Erwachsene sind es mindestens 300 Franken. Von den "
            "Kosten darüber bezahlen Sie 10 Prozent Selbstbehalt, höchstens 700 Franken im Jahr. "
            "Den Rest übernimmt die Krankenversicherung.",
            ["franchise", "selbstbehalt", "selbstbehalt-hoechstbetrag"],
        ),
        (
            "Und wenn ich die Franchise schon erreicht habe?",
            "Dann bezahlen Sie nur noch den Selbstbehalt: 10 Prozent der weiteren Kosten, bis im "
            "selben Kalenderjahr 700 Franken erreicht sind. Danach übernimmt die Krankenversicherung "
            "die Kosten der Grundversicherung bis Ende Jahr ganz.",
            ["selbstbehalt-hoechstbetrag"],
        ),
    ],
    [
        (
            "Welche Franchisen kann ich wählen?",
            "Als erwachsene Person können Sie statt der ordentlichen Franchise von 300 Franken eine "
            "höhere wählen: 500, 1000, 1500, 2000 oder 2500 Franken. Mit einer höheren Franchise "
            "bezahlen Sie mehr selbst, dafür ist die Prämie tiefer. Der Höchstbetrag des "
            "Selbstbehalts bleibt bei 700 Franken.",
            ["wahlfranchisen"],
        ),
        (
            "Bis wann muss ich das melden?",
            "Eine Änderung gilt jeweils ab dem 1. Januar. Bei der CSS melden Sie eine tiefere "
            "Franchise bis zum letzten Arbeitstag im November, eine höhere bis zum letzten "
            "Arbeitstag im Dezember. Für 2027 heisst das: Senkung bis 30. November 2026, Erhöhung "
            "bis 31. Dezember 2026.",
            ["franchise-wechsel"],
        ),
    ],
    [
        (
            "Was kostet mich ein Spitalaufenthalt?",
            "Zusätzlich zu Franchise und Selbstbehalt bezahlen Sie einen Beitrag von 15 Franken pro "
            "Tag im Spital; der Austrittstag zählt nicht. Dieser Beitrag hat keine Obergrenze und "
            "wird nicht an die Franchise angerechnet. Kinder, junge Erwachsene in Ausbildung und "
            "Frauen bei Mutterschaft bezahlen ihn nicht.",
            ["spitalbeitrag"],
        ),
    ],
    [
        (
            "Wer bezahlt die Rechnung vom Arzt zuerst?",
            "Meistens geht die Rechnung einer Arztpraxis an Sie (Tiers garant). Sie bezahlen sie und "
            "reichen sie bei der Krankenversicherung ein, die den Betrag nach Abzug von Franchise und "
            "Selbstbehalt zurückerstattet. Bei Spitälern und Apotheken geht die Rechnung meist direkt "
            "an die Versicherung (Tiers payant), und Sie erhalten danach die Rechnung für Ihre "
            "Kostenbeteiligung. Bei der CSS reichen Sie Rechnungen in myCSS oder per Post ein.",
            ["rechnung-bezahlen-tiers-garant"],
        ),
    ],
    [
        (
            "Bin ich in den Ferien in Italien versichert?",
            "Ja, für medizinisch notwendige Behandlungen während eines vorübergehenden Aufenthalts. "
            "Mit der Europäischen Krankenversicherungskarte werden Sie in Italien behandelt wie die "
            "dort Versicherten. Die Kostenbeteiligung richtet sich nach den Regeln in Italien und wird "
            "meist vor Ort bezahlt; in der Schweiz fällt für diese Behandlung keine an.",
            ["leistungen-im-ausland"],
        ),
    ],
]
