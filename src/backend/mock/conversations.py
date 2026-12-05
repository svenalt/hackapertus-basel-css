"""The past chats of the mock users: questions and answers written by hand from kb/, by language."""

from __future__ import annotations

# Conversations: each turn is (question, answer text, knowledge base entries cited).
GERMAN: list[list[tuple[str, str, list[str]]]] = [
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

# The same conversations in Italian, in the same order, for users who chose Italian.
ITALIAN: list[list[tuple[str, str, list[str]]]] = [
    [
        (
            "Qual è la differenza tra franchigia e aliquota percentuale?",
            "La franchigia è un importo annuo fisso che paga lei stesso prima che l'assicurazione "
            "malattie partecipi ai costi; per gli adulti è di almeno 300 franchi. Dei costi che la "
            "superano paga il 10 per cento di aliquota percentuale, al massimo 700 franchi all'anno. "
            "Il resto lo paga l'assicurazione malattie.",
            ["franchise", "selbstbehalt", "selbstbehalt-hoechstbetrag"],
        ),
        (
            "E se ho già raggiunto la franchigia?",
            "Allora paga solo l'aliquota percentuale: il 10 per cento degli altri costi, finché "
            "nello stesso anno civile si raggiungono 700 franchi. Dopo, l'assicurazione malattie "
            "paga interamente i costi dell'assicurazione di base fino alla fine dell'anno.",
            ["selbstbehalt-hoechstbetrag"],
        ),
    ],
    [
        (
            "Quali franchigie posso scegliere?",
            "Come persona adulta, invece della franchigia ordinaria di 300 franchi può sceglierne "
            "una più alta: 500, 1000, 1500, 2000 o 2500 franchi. Con una franchigia più alta paga "
            "di più di tasca propria, ma il premio è più basso. L'importo massimo dell'aliquota "
            "percentuale resta di 700 franchi.",
            ["wahlfranchisen"],
        ),
        (
            "Entro quando devo comunicarlo?",
            "Un cambiamento vale sempre dal 1° gennaio. Alla CSS comunica una franchigia più bassa "
            "entro l'ultimo giorno lavorativo di novembre, una più alta entro l'ultimo giorno "
            "lavorativo di dicembre. Per il 2027 significa: riduzione entro il 30 novembre 2026, "
            "aumento entro il 31 dicembre 2026.",
            ["franchise-wechsel"],
        ),
    ],
    [
        (
            "Quanto mi costa una degenza in ospedale?",
            "Oltre a franchigia e aliquota percentuale paga un contributo di 15 franchi per ogni "
            "giorno in ospedale; il giorno di uscita non conta. Questo contributo non ha un limite "
            "massimo e non viene computato nella franchigia. Bambini, giovani adulti in formazione "
            "e donne in caso di maternità non lo pagano.",
            ["spitalbeitrag"],
        ),
    ],
    [
        (
            "Chi paga per primo la fattura del medico?",
            "Di solito la fattura di uno studio medico arriva a lei (terzo garante). La paga e la "
            "inoltra all'assicurazione malattie, che le rimborsa l'importo dopo aver dedotto "
            "franchigia e aliquota percentuale. Per ospedali e farmacie la fattura va di solito "
            "direttamente all'assicurazione (terzo pagante), e lei riceve poi la fattura per la sua "
            "partecipazione ai costi. Alla CSS inoltra le fatture in myCSS o per posta.",
            ["rechnung-bezahlen-tiers-garant"],
        ),
    ],
    [
        (
            "Sono assicurato durante le vacanze in Italia?",
            "Sì, per le cure mediche necessarie durante un soggiorno temporaneo. Con la tessera "
            "europea d'assicurazione malattia viene curato in Italia come le persone assicurate "
            "sul posto. La partecipazione ai costi segue le regole italiane e di solito si paga sul "
            "posto; in Svizzera per queste cure non è dovuta alcuna partecipazione.",
            ["leistungen-im-ausland"],
        ),
    ],
]

# The chats of a user, in their language; German where none is written.
BY_LANGUAGE = {"de": GERMAN, "it": ITALIAN}


def conversations(language: str) -> list[list[tuple[str, str, list[str]]]]:
    return BY_LANGUAGE.get(language, GERMAN)
