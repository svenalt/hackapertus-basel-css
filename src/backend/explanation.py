"""The calculation steps of one bill as text, written by code from the calculator's result.

Apertus got the amounts from calculator.py and wrote the explanation around them
itself. The amounts were right, the reasoning often was not: "Da die Franchise
bereits erreicht ist, fällt kein Selbstbehalt an" for a bill that lies within
the deductible, the paid deductible subtracted a second time ("von den
verbleibenden 700 Franken zahlen Sie 10 Prozent" for a bill of 1000 after a
paid deductible of 300), or a correction in the middle of the text ("soit 200
francs ? Non, ..."). So steps() puts the text together from fixed sentences in
the four languages, and the model no longer explains a calculation.

The text has up to four parts, each chosen from the CostShare alone:

1. the deductible: none, used up before this bill, the bill within what is
   open, or the open part paid first;
2. the co-payment on what lies beyond the deductible: 10 percent, limited by
   the annual cap, or none because the cap was reached before;
3. the total for the person and for the insurer;
4. what is open for the next bills of the year: the rest of the deductible, or
   how far it is to the cap of the co-payment.

assumptions() is the sentence on what the calculation leaves out and assumes;
it goes into Answer.uncertainty.
"""

from __future__ import annotations

from decimal import Decimal

from calculator import CostShare

# What the model writes as its text to have the steps read out (prompts.ANSWER_SYSTEM, rule 2).
MARKER = "RECHENWEG"

# The knowledge base entries the sentences rest on, by id.
SOURCES = ("franchise", "selbstbehalt", "selbstbehalt-hoechstbetrag")

CURRENCY = {"de": "Franken", "fr": "francs", "it": "franchi", "en": "francs"}

# {rest} and {bill} open a sentence on the co-payment: what it is taken from.
TEXTS = {
    "de": {
        "what": "Die Franchise ist der Betrag, den Sie pro Kalenderjahr zuerst selbst zahlen.",
        "within": "Die Rechnung von {invoice} liegt ganz innerhalb Ihrer Franchise von {deductible}. Sie zahlen "
        "deshalb den ganzen Betrag selbst, und die Versicherung übernimmt nichts.",
        "within_rest": "Von Ihrer Franchise von {deductible} waren noch {open_before} offen. Die Rechnung von "
        "{invoice} liegt ganz innerhalb dieses Betrags. Sie zahlen sie deshalb ganz selbst, und die Versicherung "
        "übernimmt nichts.",
        "deductible_first": "Zuerst zahlen Sie Ihre Franchise von {deductible} selbst.",
        "deductible_rest_first": "Von Ihrer Franchise von {deductible} sind noch {open_before} offen. Diesen "
        "Betrag zahlen Sie zuerst selbst.",
        "deductible_used_up": "Ihre Franchise von {deductible} ist für dieses Jahr schon aufgebraucht.",
        "no_deductible": "Für diese Rechnung gilt keine Franchise.",
        "rest": "Auf die restlichen {above}",
        "bill": "Auf die Rechnung von {invoice}",
        "copay": "{base} zahlen Sie 10 Prozent Selbstbehalt, das sind {copay}.",
        "copay_capped": "{base} wären 10 Prozent Selbstbehalt {uncapped}. Der Selbstbehalt ist aber auf {cap} pro "
        "Jahr begrenzt{paid}. Sie zahlen deshalb nur noch {copay} Selbstbehalt.",
        "copay_paid": ", und davon haben Sie schon {copay_paid} bezahlt",
        "cap_reached_before": "Den Höchstbetrag des Selbstbehalts von {cap} pro Jahr haben Sie schon erreicht. "
        "{base} zahlen Sie deshalb keinen Selbstbehalt mehr.",
        "total_both": "Zusammen zahlen Sie {insured}: {deductible_part} Franchise und {copay} Selbstbehalt. Die "
        "Versicherung übernimmt {insurer}.",
        "total": "Sie zahlen von dieser Rechnung also {insured}, die Versicherung übernimmt {insurer}.",
        "total_nothing": "Sie zahlen von dieser Rechnung nichts, die Versicherung übernimmt die ganzen {insurer}.",
        "deductible_open": "Von Ihrer Franchise sind danach noch {deductible_open} offen. Erst wenn sie "
        "aufgebraucht ist, übernimmt die Versicherung weitere Kosten, und Sie zahlen davon noch 10 Prozent "
        "Selbstbehalt, höchstens {cap} pro Jahr.",
        "used_up_now": "Ihre Franchise ist damit für dieses Jahr aufgebraucht.",
        "cap_open": "Von weiteren Rechnungen dieses Jahres zahlen Sie 10 Prozent Selbstbehalt, bis der "
        "Höchstbetrag von {cap} pro Jahr erreicht ist. Bis dahin fehlen noch {cap_open}.",
        "cap_now_reached": "Damit ist der Höchstbetrag des Selbstbehalts von {cap} pro Jahr erreicht.",
        "nothing_more": "Für weitere Behandlungen in diesem Kalenderjahr zahlen Sie keine Franchise und keinen "
        "Selbstbehalt mehr.",
        "assumed": "Die Berechnung gilt für eine ambulante Behandlung, die ganz von der Grundversicherung gedeckt "
        "ist, mit 10 Prozent Selbstbehalt und allen Beträgen im gleichen Kalenderjahr.",
        "nothing_paid_before": "Angenommen ist, dass dieses Jahr vorher noch nichts an Franchise und Selbstbehalt "
        "angerechnet wurde.",
        "adult": "Der Höchstbetrag von {cap} gilt für Erwachsene.",
        "as_of": "Beträge Stand {year}. Massgebend ist die Abrechnung Ihrer Versicherung.",
    },
    "fr": {
        "what": "La franchise est le montant que vous payez d'abord vous-même chaque année civile.",
        "within": "La facture de {invoice} reste entièrement dans votre franchise de {deductible}. Vous payez donc "
        "tout le montant vous-même, et l'assurance ne prend rien en charge.",
        "within_rest": "Sur votre franchise de {deductible}, il restait {open_before} à payer. La facture de "
        "{invoice} reste entièrement dans ce montant. Vous la payez donc entièrement vous-même, et l'assurance ne "
        "prend rien en charge.",
        "deductible_first": "Vous payez d'abord vous-même votre franchise de {deductible}.",
        "deductible_rest_first": "Sur votre franchise de {deductible}, il reste {open_before} à payer. Vous payez "
        "d'abord ce montant vous-même.",
        "deductible_used_up": "Votre franchise de {deductible} est déjà épuisée pour cette année.",
        "no_deductible": "Aucune franchise ne s'applique à cette facture.",
        "rest": "Sur les {above} restants",
        "bill": "Sur la facture de {invoice}",
        "copay": "{base}, vous payez 10 pour cent de quote-part, soit {copay}.",
        "copay_capped": "{base}, 10 pour cent de quote-part feraient {uncapped}. La quote-part est toutefois "
        "limitée à {cap} par an{paid}. Vous ne payez donc plus que {copay} de quote-part.",
        "copay_paid": ", et vous en avez déjà payé {copay_paid}",
        "cap_reached_before": "Vous avez déjà atteint le montant maximal de la quote-part de {cap} par an. "
        "{base}, vous ne payez donc plus de quote-part.",
        "total_both": "Au total, vous payez {insured} : {deductible_part} de franchise et {copay} de quote-part. "
        "L'assurance prend en charge {insurer}.",
        "total": "Vous payez donc {insured} de cette facture, et l'assurance prend en charge {insurer}.",
        "total_nothing": "Vous ne payez rien de cette facture, et l'assurance prend en charge la totalité, soit "
        "{insurer}.",
        "deductible_open": "Il reste ensuite {deductible_open} de votre franchise à payer. Ce n'est qu'une fois la "
        "franchise épuisée que l'assurance prend en charge les autres frais ; vous en payez alors encore 10 pour "
        "cent de quote-part, au maximum {cap} par an.",
        "used_up_now": "Votre franchise est ainsi épuisée pour cette année.",
        "cap_open": "Sur les prochaines factures de cette année, vous payez 10 pour cent de quote-part, jusqu'à ce "
        "que le montant maximal de {cap} par an soit atteint. Il manque encore {cap_open} pour y arriver.",
        "cap_now_reached": "Le montant maximal de la quote-part de {cap} par an est ainsi atteint.",
        "nothing_more": "Pour les autres traitements de cette année civile, vous ne payez plus ni franchise ni "
        "quote-part.",
        "assumed": "Le calcul vaut pour un traitement ambulatoire entièrement couvert par l'assurance de base, avec "
        "une quote-part de 10 pour cent et tous les montants dans la même année civile.",
        "nothing_paid_before": "Il suppose que rien n'a encore été pris en compte cette année pour la franchise et "
        "la quote-part.",
        "adult": "Le montant maximal de {cap} vaut pour les adultes.",
        "as_of": "Montants : état {year}. Seul le décompte de votre assurance fait foi.",
    },
    "it": {
        "what": "La franchigia è l'importo che lei paga per primo di tasca propria in ogni anno civile.",
        "within": "La fattura di {invoice} rientra interamente nella sua franchigia di {deductible}. Lei paga "
        "quindi tutto l'importo di tasca propria, e l'assicurazione non copre nulla.",
        "within_rest": "Della sua franchigia di {deductible} restavano ancora {open_before} da pagare. La fattura "
        "di {invoice} rientra interamente in questo importo. Lei la paga quindi interamente di tasca propria, e "
        "l'assicurazione non copre nulla.",
        "deductible_first": "Per prima cosa lei paga di tasca propria la sua franchigia di {deductible}.",
        "deductible_rest_first": "Della sua franchigia di {deductible} restano ancora {open_before} da pagare. Lei "
        "paga prima questo importo di tasca propria.",
        "deductible_used_up": "La sua franchigia di {deductible} è già esaurita per quest'anno.",
        "no_deductible": "Per questa fattura non si applica alcuna franchigia.",
        "rest": "Sui restanti {above}",
        "bill": "Sulla fattura di {invoice}",
        "copay": "{base} lei paga il 10 per cento di aliquota percentuale, cioè {copay}.",
        "copay_capped": "{base} il 10 per cento di aliquota percentuale sarebbe {uncapped}. L'aliquota percentuale "
        "è però limitata a {cap} all'anno{paid}. Lei paga quindi soltanto ancora {copay} di aliquota percentuale.",
        "copay_paid": ", e lei ne ha già pagati {copay_paid}",
        "cap_reached_before": "Lei ha già raggiunto l'importo massimo dell'aliquota percentuale di {cap} all'anno. "
        "{base} non paga quindi più alcuna aliquota percentuale.",
        "total_both": "In totale lei paga {insured}: {deductible_part} di franchigia e {copay} di aliquota "
        "percentuale. L'assicurazione copre {insurer}.",
        "total": "Di questa fattura lei paga quindi {insured}, e l'assicurazione copre {insurer}.",
        "total_nothing": "Di questa fattura lei non paga nulla, e l'assicurazione copre l'intero importo di "
        "{insurer}.",
        "deductible_open": "Della sua franchigia restano poi ancora {deductible_open} da pagare. Solo quando la "
        "franchigia è esaurita l'assicurazione copre gli altri costi; lei ne paga allora ancora il 10 per cento di "
        "aliquota percentuale, al massimo {cap} all'anno.",
        "used_up_now": "La sua franchigia è così esaurita per quest'anno.",
        "cap_open": "Sulle prossime fatture di quest'anno lei paga il 10 per cento di aliquota percentuale, finché "
        "è raggiunto l'importo massimo di {cap} all'anno. Mancano ancora {cap_open}.",
        "cap_now_reached": "L'importo massimo dell'aliquota percentuale di {cap} all'anno è così raggiunto.",
        "nothing_more": "Per gli altri trattamenti di quest'anno civile lei non paga più né franchigia né aliquota "
        "percentuale.",
        "assumed": "Il calcolo vale per un trattamento ambulatoriale interamente coperto dall'assicurazione di "
        "base, con un'aliquota percentuale del 10 per cento e tutti gli importi nello stesso anno civile.",
        "nothing_paid_before": "Presuppone che quest'anno non sia ancora stato computato nulla per franchigia e "
        "aliquota percentuale.",
        "adult": "L'importo massimo di {cap} vale per gli adulti.",
        "as_of": "Importi: stato {year}. Fa stato il conteggio della sua assicurazione.",
    },
    "en": {
        "what": "The deductible is the amount you pay yourself first in each calendar year.",
        "within": "The bill of {invoice} lies entirely within your deductible of {deductible}. So you pay the "
        "whole amount yourself, and the insurer pays nothing.",
        "within_rest": "Of your deductible of {deductible}, {open_before} were still open. The bill of {invoice} "
        "lies entirely within that amount. So you pay all of it yourself, and the insurer pays nothing.",
        "deductible_first": "First you pay your deductible of {deductible} yourself.",
        "deductible_rest_first": "Of your deductible of {deductible}, {open_before} are still open. You pay that "
        "amount yourself first.",
        "deductible_used_up": "Your deductible of {deductible} is already used up for this year.",
        "no_deductible": "No deductible applies to this bill.",
        "rest": "On the remaining {above}",
        "bill": "On the bill of {invoice}",
        "copay": "{base}, you pay a co-payment of 10 percent, which is {copay}.",
        "copay_capped": "{base}, a co-payment of 10 percent would be {uncapped}. But the co-payment is limited to "
        "{cap} per year{paid}. So you only pay another {copay} of co-payment.",
        "copay_paid": ", and you have already paid {copay_paid} of that",
        "cap_reached_before": "You have already reached the co-payment cap of {cap} per year. {base}, you "
        "therefore pay no more co-payment.",
        "total_both": "Together you pay {insured}: {deductible_part} deductible and {copay} co-payment. The "
        "insurer covers {insurer}.",
        "total": "So you pay {insured} of this bill, and the insurer covers {insurer}.",
        "total_nothing": "You pay nothing of this bill, and the insurer covers all of it, {insurer}.",
        "deductible_open": "After that, {deductible_open} of your deductible are still open. Only once it is used "
        "up does the insurer cover further costs; you then still pay a co-payment of 10 percent of them, at most "
        "{cap} per year.",
        "used_up_now": "Your deductible is now used up for this year.",
        "cap_open": "On further bills this year you pay a co-payment of 10 percent, until the cap of {cap} per "
        "year is reached. You are {cap_open} away from it.",
        "cap_now_reached": "The co-payment cap of {cap} per year is now reached.",
        "nothing_more": "For further treatment in this calendar year you pay no more deductible and no more "
        "co-payment.",
        "assumed": "The calculation is for outpatient treatment that basic insurance covers in full, with a "
        "co-payment of 10 percent and all amounts in the same calendar year.",
        "nothing_paid_before": "It assumes that nothing has counted towards the deductible and the co-payment "
        "earlier this year.",
        "adult": "The cap of {cap} applies to adults.",
        "as_of": "Amounts as of {year}. Your insurer's statement is what counts.",
    },
}


def francs(amount: Decimal, language: str) -> str:
    """1'300 Franken or 1'370.50 francs: as the answer is read out, not CHF 1'300."""
    whole = amount == amount.to_integral_value()
    number = f"{amount:,.0f}" if whole else f"{amount:,.2f}"
    return f"{number.replace(',', chr(39))} {CURRENCY[language]}"


def _amounts(share: CostShare, language: str) -> dict[str, str]:
    values = {
        "invoice": share.invoice,
        "deductible": share.deductible,
        "open_before": share.deductible_open_before,
        "deductible_part": share.deductible_part,
        "deductible_open": share.deductible_open,
        "above": share.above_deductible,
        "uncapped": share.copay_uncapped,
        "copay": share.copay_part,
        "copay_paid": share.copay_paid_before,
        "cap": share.copay_cap,
        "cap_open": share.copay_cap_open,
        "insured": share.insured_pays,
        "insurer": share.insurer_pays,
    }
    return {name: francs(value, language) for name, value in values.items()}


def parts(share: CostShare) -> list[str]:
    """The keys of the sentences in TEXTS that explain this cost share, in order."""
    beyond = share.above_deductible > 0  # the bill goes past the deductible
    cap_reached_before = share.copay_paid_before >= share.copay_cap

    if share.deductible == 0:
        keys = ["no_deductible"]
    elif share.deductible_open_before == 0:
        keys = ["deductible_used_up"]
    elif not beyond:
        keys = ["what", "within_rest" if share.deductible_paid_before else "within"]
    else:
        keys = ["deductible_rest_first" if share.deductible_paid_before else "deductible_first"]

    if beyond:
        if cap_reached_before:
            keys.append("cap_reached_before")
        elif share.copay_part < share.copay_uncapped:
            keys.append("copay_capped")
        else:
            keys.append("copay")
        if not share.insured_pays:
            keys.append("total_nothing")
        else:
            keys.append("total_both" if share.deductible_part and share.copay_part else "total")

    if share.deductible_open > 0:
        keys.append("deductible_open")
        return keys
    if share.deductible_part:
        keys.append("used_up_now")
    if share.copay_cap_open > 0:
        keys.append("cap_open")
    else:
        if not cap_reached_before:
            keys.append("cap_now_reached")
        keys.append("nothing_more")
    return keys


def steps(share: CostShare, language: str) -> str:
    """How the bill is split and what is open afterwards, as the text of the answer."""
    language = language if language in TEXTS else "de"
    texts, amounts = TEXTS[language], _amounts(share, language)
    base = texts["rest" if share.deductible_part else "bill"].format(**amounts)
    paid = texts["copay_paid"].format(**amounts) if share.copay_paid_before else ""
    return " ".join(texts[key].format(base=base, paid=paid, **amounts) for key in parts(share))


def assumptions(share: CostShare, assumed: list[str], language: str, year: object) -> str:
    """What the calculation leaves out and assumes, and the year its statutory amounts are from.

    assumed holds the codes of pipeline._split_bill: nothing_paid_before, adult.
    """
    language = language if language in TEXTS else "de"
    texts = TEXTS[language]
    keys = ["assumed", *(code for code in ("nothing_paid_before", "adult") if code in assumed), "as_of"]
    return " ".join(texts[key].format(cap=francs(share.copay_cap, language), year=year) for key in keys)
