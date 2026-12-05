"""Several documents of one question: one calculation over all of them, and its text.

Each document is read on its own first (pipeline.py): a statement of benefits in
code (statement.py), another document by the number extraction, which gives its
bill amount. combine() then puts them together in code, so the total agrees with
the parts:

- A statement counts with the amounts it prints: the insurer has calculated it.
- A bill whose amount is the total of a statement is that statement's bill and
  counts once.
- The other bills are calculated in the order they were sent, starting from the
  state of the year on the newest statement (or from what the person said, or
  from nothing paid), and each passes on what it used of the deductible and the
  co-payment to the next. Calculated one by one from the same start, two bills of
  200 with a deductible of 300 would cost 400 instead of 310.
- Statements of different people or calendar years are not added up: the text
  says so, and gives each statement's amounts.

The level of the deductible comes from what the person said, else from the newest
statement. Without either, nothing is calculated (None), and the answer asks for it.

steps() writes the text of the answer from the result in the four languages, as
explanation.steps() does for one bill: the model does not explain a calculation.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from calculator import COPAY_CAP_ADULT, COPAY_CAP_CHILD, CostShare, cost_share
from explanation import francs
from statement import Statement


@dataclass(frozen=True)
class Item:
    """One document as read for the combination: a statement, a bill amount, or neither."""

    printed: Statement | None = None
    invoice: Decimal | None = None  # the bill amount of a document that is not a statement


@dataclass(frozen=True)
class Person:
    """What the person said about their year, each only if they said it."""

    deductible: Decimal | None = None
    deductible_paid: Decimal | None = None
    copay_paid: Decimal | None = None
    child: bool | None = None


@dataclass(frozen=True)
class Line:
    """One document in the combination, numbered from 1 in the order sent."""

    number: int
    kind: str  # statement, bill (calculated here), settled (by a statement), unread (no amount), apart (not calculated)
    printed: Statement | None = None
    share: CostShare | None = None
    invoice: Decimal | None = None
    settled_by: int | None = None  # the number of the statement that settles this bill

    @property
    def insured_pays(self) -> Decimal | None:
        if self.printed:
            return self.printed.own_share
        return self.share.insured_pays if self.share else None

    @property
    def insurer_pays(self) -> Decimal | None:
        if self.printed:
            return self.printed.reimbursed
        return self.share.insurer_pays if self.share else None


@dataclass(frozen=True)
class Combined:
    lines: list[Line]
    apart: str | None = None  # people or years: the documents are not added up
    deductible: Decimal | None = None
    deductible_used: Decimal | None = None  # of the year, after all documents
    copay_used: Decimal | None = None
    copay_cap: Decimal | None = None
    assumptions: list[str] = field(default_factory=list)

    @property
    def insured_pays(self) -> Decimal:
        return sum((line.insured_pays or Decimal(0) for line in self.lines if line.kind in COUNTED), Decimal(0))

    @property
    def insurer_pays(self) -> Decimal:
        return sum((line.insurer_pays or Decimal(0) for line in self.lines if line.kind in COUNTED), Decimal(0))


COUNTED = ("statement", "bill")


def amounts(combined: Combined) -> tuple[Decimal, ...]:
    """The amounts the text of the combination names: the totals, and each document's costs and their split."""
    found = [combined.insured_pays, combined.insurer_pays]
    for line in combined.lines:
        split = line.printed or line.share
        if line.kind in COUNTED and split:
            cost = split.total if line.printed else split.invoice
            found += [cost, split.deductible_part, split.copay_part, line.insured_pays, line.insurer_pays]
    return tuple(dict.fromkeys(found))


def _same(a: Statement, b: Statement) -> bool:
    """The same statement sent twice."""
    return (a.person, a.treated, a.year, a.total, a.own_share, a.deductible_used, a.copay_used) == (
        b.person,
        b.treated,
        b.year,
        b.total,
        b.own_share,
        b.deductible_used,
        b.copay_used,
    )


def combine(items: Sequence[Item], person: Person = Person()) -> Combined | None:
    """The documents together, or None when there is nothing to calculate or no deductible to calculate with."""
    statements: list[tuple[int, Statement]] = []
    lines: list[Line] = []
    for number, item in enumerate(items, start=1):
        if item.printed:
            twice = next((n for n, s in statements if _same(s, item.printed)), None)
            if twice is None:
                statements.append((number, item.printed))
                lines.append(Line(number, "statement", printed=item.printed))
            else:
                lines.append(Line(number, "settled", settled_by=twice))
        elif item.invoice:
            settled = next((n for n, s in statements if s.total == item.invoice), None)
            if settled is None:
                # A statement sent after the bill settles it too.
                later = [(n, it.printed) for n, it in enumerate(items, start=1) if it.printed and n > number]
                settled = next((n for n, s in later if s.total == item.invoice), None)
            kind = "settled" if settled is not None else "bill"
            lines.append(Line(number, kind, invoice=item.invoice, settled_by=settled))
        else:
            lines.append(Line(number, "unread"))

    bills = [line for line in lines if line.kind == "bill"]
    if not statements and not bills:
        return None

    people = {s.person for _, s in statements if s.person}
    years = {s.year for _, s in statements if s.year}
    apart = "people" if len(people) > 1 else "years" if len(years) > 1 else None
    if apart:
        # Each statement as printed; a bill cannot be placed in one person's year.
        lines = [Line(line.number, "apart", invoice=line.invoice) if line.kind == "bill" else line for line in lines]
        return Combined(lines=lines, apart=apart)

    newest = max((s for _, s in statements), key=lambda s: (s.deductible_used, s.copay_used, s.treated or date.min), default=None)
    deductible = person.deductible if person.deductible is not None else newest.deductible if newest else None
    if bills and deductible is None:
        return None  # the answer asks for the deductible
    child = person.child if person.child is not None else (newest.copay_cap == COPAY_CAP_CHILD if newest else False)
    assumptions = []
    if newest:
        deductible_used, copay_used = newest.deductible_used, newest.copay_used
        if bills:
            assumptions.append("bills_after_statements")
    else:
        deductible_used, copay_used = person.deductible_paid or Decimal(0), person.copay_paid or Decimal(0)
        if person.deductible_paid is None and person.copay_paid is None:
            assumptions.append("nothing_paid_before")
        if person.child is None:
            assumptions.append("adult")
    if len(bills) > 1:
        assumptions.append("bills_in_order_sent")

    cap = newest.copay_cap if newest else COPAY_CAP_CHILD if child else COPAY_CAP_ADULT
    calculated = []
    for line in lines:
        if line.kind != "bill":
            calculated.append(line)
            continue
        share = cost_share(line.invoice, deductible, deductible_used, copay_used, child=child)
        deductible_used = share.deductible_paid_before + share.deductible_part
        copay_used = share.copay_paid_before + share.copay_part
        calculated.append(Line(line.number, "bill", share=share, invoice=line.invoice))
        cap = share.copay_cap
    return Combined(
        lines=calculated,
        deductible=deductible,
        deductible_used=min(deductible_used, deductible) if deductible is not None else None,
        copay_used=copay_used,
        copay_cap=cap,
        assumptions=assumptions,
    )


# {label} is the document as the text names it: the statement by its treatment date.
TEXTS = {
    "de": {
        "statement": "Abrechnung für die Behandlung vom {treated}",
        "document": "Dokument {number}",
        "line_bill": "{label}, Kosten von {invoice}: davon {deductible_part} Franchise und {copay} Selbstbehalt. "
        "Sie zahlen {insured}, die Versicherung übernimmt {insurer}.",
        "line_settled": "{label} ist schon in {other} enthalten und zählt nur einmal.",
        "line_unread": "Auf {label} finde ich keinen Betrag, den ich einrechnen kann.",
        "line_apart": "{label} rechne ich nicht ein, weil ich es keiner der Abrechnungen zuordnen kann.",
        "total": "Zusammen zahlen Sie {insured}, die Versicherung übernimmt {insurer}.",
        "deductible_open": "Von Ihrer Franchise von {deductible} sind danach noch {deductible_open} offen.",
        "cap_open": "Ihre Franchise von {deductible} ist aufgebraucht. Bis zum Höchstbetrag des Selbstbehalts von "
        "{cap} pro Jahr fehlen noch {cap_open}.",
        "cap_reached": "Ihre Franchise von {deductible} ist aufgebraucht, und der Höchstbetrag des Selbstbehalts "
        "von {cap} pro Jahr ist erreicht.",
        "apart_people": "Die Abrechnungen gehören zu verschiedenen versicherten Personen. Ich rechne sie deshalb "
        "nicht zusammen.",
        "apart_years": "Die Abrechnungen gehören zu verschiedenen Kalenderjahren. Ich rechne sie deshalb nicht "
        "zusammen.",
        "assumed": "Die Berechnung gilt für ambulante Behandlungen, die ganz von der Grundversicherung gedeckt "
        "sind, mit 10 Prozent Selbstbehalt und allen Beträgen im gleichen Kalenderjahr.",
        "bills_after_statements": "Angenommen ist, dass die Rechnungen nach der neuesten Abrechnung kommen.",
        "bills_in_order_sent": "Die Rechnungen sind in der Reihenfolge berechnet, in der Sie sie geschickt haben.",
        "nothing_paid_before": "Angenommen ist, dass dieses Jahr vorher noch nichts an Franchise und Selbstbehalt "
        "angerechnet wurde.",
        "adult": "Der Höchstbetrag von {cap} gilt für Erwachsene.",
        "as_of": "Beträge Stand {year}. Massgebend ist die Abrechnung Ihrer Versicherung.",
    },
    "fr": {
        "statement": "Le décompte du traitement du {treated}",
        "document": "Le document {number}",
        "line_bill": "{label}, coûts de {invoice} : dont {deductible_part} de franchise et {copay} de quote-part. "
        "Vous payez {insured}, l'assurance prend en charge {insurer}.",
        "line_settled": "{label} est déjà compris dans {other} et ne compte qu'une fois.",
        "line_unread": "Sur {label}, je ne trouve aucun montant que je puisse inclure.",
        "line_apart": "Je n'inclus pas {label}, car je ne peux l'attribuer à aucun des décomptes.",
        "total": "Au total, vous payez {insured}, l'assurance prend en charge {insurer}.",
        "deductible_open": "Sur votre franchise de {deductible}, il reste ensuite {deductible_open}.",
        "cap_open": "Votre franchise de {deductible} est épuisée. Jusqu'au montant maximal de la quote-part de "
        "{cap} par an, il reste {cap_open}.",
        "cap_reached": "Votre franchise de {deductible} est épuisée, et le montant maximal de la quote-part de "
        "{cap} par an est atteint.",
        "apart_people": "Les décomptes concernent des personnes assurées différentes. Je ne les additionne donc pas.",
        "apart_years": "Les décomptes concernent des années civiles différentes. Je ne les additionne donc pas.",
        "assumed": "Le calcul vaut pour des traitements ambulatoires entièrement couverts par l'assurance de base, "
        "avec une quote-part de 10 pour cent et tous les montants dans la même année civile.",
        "bills_after_statements": "On suppose que les factures arrivent après le décompte le plus récent.",
        "bills_in_order_sent": "Les factures sont calculées dans l'ordre où vous les avez envoyées.",
        "nothing_paid_before": "On suppose que rien n'a encore été imputé cette année sur la franchise et la "
        "quote-part.",
        "adult": "Le montant maximal de {cap} vaut pour les adultes.",
        "as_of": "Montants valables en {year}. Le décompte de votre assurance fait foi.",
    },
    "it": {
        "statement": "Il conteggio del trattamento del {treated}",
        "document": "Il documento {number}",
        "line_bill": "{label}, costi di {invoice}: di cui {deductible_part} di franchigia e {copay} di aliquota "
        "percentuale. Lei paga {insured}, l'assicurazione assume {insurer}.",
        "line_settled": "{label} è già compreso in {other} e conta una sola volta.",
        "line_unread": "Su {label} non trovo un importo che io possa includere.",
        "line_apart": "Non includo {label}, perché non posso attribuirlo a nessuno dei conteggi.",
        "total": "In tutto lei paga {insured}, l'assicurazione assume {insurer}.",
        "deductible_open": "Della sua franchigia di {deductible} restano poi aperti {deductible_open}.",
        "cap_open": "La sua franchigia di {deductible} è esaurita. Fino all'importo massimo dell'aliquota "
        "percentuale di {cap} all'anno mancano ancora {cap_open}.",
        "cap_reached": "La sua franchigia di {deductible} è esaurita, e l'importo massimo dell'aliquota percentuale "
        "di {cap} all'anno è raggiunto.",
        "apart_people": "I conteggi riguardano persone assicurate diverse. Per questo non li sommo.",
        "apart_years": "I conteggi riguardano anni civili diversi. Per questo non li sommo.",
        "assumed": "Il calcolo vale per trattamenti ambulatoriali interamente coperti dall'assicurazione di base, "
        "con un'aliquota percentuale del 10 per cento e tutti gli importi nello stesso anno civile.",
        "bills_after_statements": "Si presume che le fatture arrivino dopo il conteggio più recente.",
        "bills_in_order_sent": "Le fatture sono calcolate nell'ordine in cui le ha inviate.",
        "nothing_paid_before": "Si presume che quest'anno non sia ancora stato computato nulla per franchigia e "
        "aliquota percentuale.",
        "adult": "L'importo massimo di {cap} vale per gli adulti.",
        "as_of": "Importi validi nel {year}. Fa stato il conteggio della sua assicurazione.",
    },
    "en": {
        "statement": "The statement for the treatment of {treated}",
        "document": "Document {number}",
        "line_bill": "{label}, costs of {invoice}: of it {deductible_part} deductible and {copay} co-payment. "
        "You pay {insured}, the insurer covers {insurer}.",
        "line_settled": "{label} is already part of {other} and counts once.",
        "line_unread": "On {label} I find no amount I can include.",
        "line_apart": "I do not include {label}, because I cannot match it to any of the statements.",
        "total": "Altogether you pay {insured}, and the insurer covers {insurer}.",
        "deductible_open": "Of your deductible of {deductible}, {deductible_open} is still open afterwards.",
        "cap_open": "Your deductible of {deductible} is used up. Up to the co-payment cap of {cap} a year, "
        "{cap_open} is left.",
        "cap_reached": "Your deductible of {deductible} is used up, and the co-payment cap of {cap} a year is "
        "reached.",
        "apart_people": "The statements are for different insured people, so I do not add them up.",
        "apart_years": "The statements are for different calendar years, so I do not add them up.",
        "assumed": "The calculation applies to outpatient treatments fully covered by basic insurance, with a "
        "10 percent co-payment and all amounts in the same calendar year.",
        "bills_after_statements": "It assumes that the bills come after the newest statement.",
        "bills_in_order_sent": "The bills are calculated in the order you sent them.",
        "nothing_paid_before": "It assumes that nothing was counted towards the deductible and co-payment earlier "
        "this year.",
        "adult": "The cap of {cap} applies to adults.",
        "as_of": "Amounts as of {year}. Your insurer's statement is what counts.",
    },
}


def _label(line: Line, lines: Sequence[Line], texts: dict[str, str]) -> str:
    """The statement by its treatment date, when no other statement has the same; otherwise the document number."""
    treated = line.printed.treated if line.printed else None
    same_day = [other for other in lines if other.printed and other.printed.treated == treated]
    if treated and len(same_day) == 1:
        return texts["statement"].format(treated=f"{treated:%d.%m.%Y}")
    return texts["document"].format(number=line.number)


def _lower(label: str, language: str) -> str:
    """A label inside a sentence: "in Dokument 1", "dans le document 1"."""
    return label if language == "de" else label[0].lower() + label[1:]


def steps(combined: Combined, language: str) -> str:
    """Each document, then the total and what is open of the year, as the text of the answer."""
    language = language if language in TEXTS else "de"
    texts = TEXTS[language]

    def money(value: Decimal) -> str:
        return francs(value, language)

    labels = {line.number: _label(line, combined.lines, texts) for line in combined.lines}
    sentences = [texts[f"apart_{combined.apart}"]] if combined.apart else []
    for line in combined.lines:
        label = labels[line.number]
        if line.kind in COUNTED:
            # A statement with the split it prints, a bill with the one calculated here.
            split = line.printed or line.share
            sentences.append(
                texts["line_bill"].format(
                    label=label,
                    invoice=money(split.total if line.printed else split.invoice),
                    deductible_part=money(split.deductible_part),
                    copay=money(split.copay_part),
                    insured=money(line.insured_pays),
                    insurer=money(line.insurer_pays),
                )
            )
        elif line.kind == "settled":
            other = _lower(labels[line.settled_by], language)
            sentences.append(texts["line_settled"].format(label=label, other=other))
        elif line.kind == "unread":
            sentences.append(texts["line_unread"].format(label=_lower(label, language)))
        else:
            sentences.append(texts["line_apart"].format(label=_lower(label, language)))
    if combined.apart:
        return " ".join(sentences)
    sentences.append(texts["total"].format(insured=money(combined.insured_pays), insurer=money(combined.insurer_pays)))
    open_deductible = combined.deductible - combined.deductible_used
    open_cap = combined.copay_cap - combined.copay_used
    values = {
        "deductible": money(combined.deductible),
        "deductible_open": money(open_deductible),
        "cap": money(combined.copay_cap),
        "cap_open": money(max(open_cap, Decimal(0))),
    }
    if open_deductible > 0:
        sentences.append(texts["deductible_open"].format(**values))
    elif open_cap > 0:
        sentences.append(texts["cap_open"].format(**values))
    else:
        sentences.append(texts["cap_reached"].format(**values))
    return " ".join(sentences)


def assumptions(combined: Combined, language: str, year: object) -> str:
    """What the calculation assumes, and the year its statutory amounts are from."""
    language = language if language in TEXTS else "de"
    texts = TEXTS[language]
    cap = francs(combined.copay_cap, language) if combined.copay_cap is not None else ""
    keys = [
        "assumed",
        *(code for code in ("bills_after_statements", "bills_in_order_sent", "nothing_paid_before", "adult") if code in combined.assumptions),
        "as_of",
    ]
    return " ".join(texts[key].format(cap=cap, year=year) for key in keys)


def block(combined: Combined) -> str:
    """The combination for the model, like prompts.calculation_block: it knows the amounts, the system writes the text."""
    lines = [
        (
            "BERECHNUNG ÜBER MEHRERE DOKUMENTE (vom System berechnet, verbindlich; den Rechenweg schreibt das "
            "System, siehe Regel 2):"
        )
    ]
    for line in combined.lines:
        if line.kind == "statement":
            lines.append(
                f"Dokument {line.number}, Leistungsabrechnung: versicherte Person zahlt {line.insured_pays}, "
                f"Versicherung {line.insurer_pays}"
            )
        elif line.kind == "bill":
            lines.append(
                f"Dokument {line.number}, Rechnung {line.share.invoice}: versicherte Person zahlt "
                f"{line.share.insured_pays}, Versicherung {line.share.insurer_pays}"
            )
        elif line.kind == "settled":
            lines.append(f"Dokument {line.number}: schon in Dokument {line.settled_by} enthalten")
        else:
            lines.append(f"Dokument {line.number}: nicht eingerechnet")
    if combined.apart:
        lines.append("Nicht zusammengerechnet: verschiedene " + ("Personen" if combined.apart == "people" else "Jahre"))
    else:
        lines.append(f"Zusammen zahlt die versicherte Person {combined.insured_pays}, die Versicherung {combined.insurer_pays}")
    return "\n".join(lines)
