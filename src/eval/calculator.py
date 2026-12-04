"""Reference calculator for the cost-sharing of Swiss basic insurance (KVG).

Simplified model, matching the challenge scope and the synthetic sample bills:
  1. Costs are first charged to the annual deductible (Franchise) until it is used up.
  2. Of the costs above the Franchise, the insured person pays 10 % (Selbstbehalt),
     up to an annual cap (CHF 700 adults, CHF 350 children).
  3. The insurer pays the rest.

Not modelled: hospital contribution (Spitalbeitrag CHF 15/day), 40 % Selbstbehalt
for some original drugs, maternity exemptions, rounding to 5 Rappen, children's
Franchise rules. Generated cases stay inside this model.

The bot's own numbers are compared against this calculator, never against an LLM.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
RATE = Decimal("0.10")
ADULT_SELBSTBEHALT_CAP = Decimal("700")
CHILD_SELBSTBEHALT_CAP = Decimal("350")
ADULT_FRANCHISES = (300, 500, 1000, 1500, 2000, 2500)


def D(x) -> Decimal:
    return x if isinstance(x, Decimal) else Decimal(str(x))


@dataclass
class Year:
    """Cost-sharing state of one insured person in one calendar year."""

    franchise: Decimal
    franchise_used: Decimal = Decimal("0")
    selbstbehalt_paid: Decimal = Decimal("0")
    selbstbehalt_cap: Decimal = ADULT_SELBSTBEHALT_CAP

    def __post_init__(self):
        self.franchise = D(self.franchise)
        self.franchise_used = D(self.franchise_used)
        self.selbstbehalt_paid = D(self.selbstbehalt_paid)
        self.selbstbehalt_cap = D(self.selbstbehalt_cap)


@dataclass(frozen=True)
class Split:
    amount: Decimal
    franchise: Decimal
    selbstbehalt: Decimal
    insurer: Decimal

    @property
    def customer(self) -> Decimal:
        return self.franchise + self.selbstbehalt

    def as_dict(self) -> dict:
        return {
            "amount": float(self.amount),
            "franchise": float(self.franchise),
            "selbstbehalt": float(self.selbstbehalt),
            "customer": float(self.customer),
            "insurer": float(self.insurer),
        }


def split_amount(amount, year: Year) -> Split:
    """Split one invoice line and update the year's state in place."""
    amount = D(amount)
    franchise_part = max(Decimal("0"), min(amount, year.franchise - year.franchise_used))
    above = amount - franchise_part
    sb = (above * RATE).quantize(CENT, ROUND_HALF_UP)
    sb = max(Decimal("0"), min(sb, year.selbstbehalt_cap - year.selbstbehalt_paid))
    year.franchise_used += franchise_part
    year.selbstbehalt_paid += sb
    return Split(amount, franchise_part, sb, amount - franchise_part - sb)


def split_bill(lines, year: Year) -> Split:
    """Split a bill with several lines, in order, like the sample Leistungsabrechnung."""
    parts = [split_amount(x, year) for x in lines]
    return Split(
        sum((p.amount for p in parts), Decimal("0")),
        sum((p.franchise for p in parts), Decimal("0")),
        sum((p.selbstbehalt for p in parts), Decimal("0")),
        sum((p.insurer for p in parts), Decimal("0")),
    )


_DE = (
    "Meine Franchise beträgt {F} Franken. In diesem Kalenderjahr wurden bereits {U} Franken "
    "an meine Franchise angerechnet und ich habe schon {S} Franken Selbstbehalt bezahlt. "
    "Jetzt habe ich eine Rechnung über {B} Franken erhalten. Ich bin erwachsen. Wie viel muss "
    "ich selber bezahlen und wie viel übernimmt die Versicherung?"
)
_FR = (
    "Ma franchise est de {F} francs. Cette année, {U} francs ont déjà été imputés sur ma "
    "franchise et j'ai déjà payé {S} francs de quote-part. Je viens de recevoir une facture de "
    "{B} francs. Je suis adulte. Combien dois-je payer moi-même et combien l'assurance "
    "prend-elle en charge ?"
)


def generate_calc_cases(n: int, seed: int = 42) -> list[dict]:
    """Random text-only calculation cases, in the same schema as test_cases.json."""
    rng = random.Random(seed)
    cases = []
    for i in range(n):
        f = rng.choice(ADULT_FRANCHISES)
        scenario = rng.choice(["fresh", "partial", "franchise_done", "near_cap"])
        used, sb_paid = 0, 0
        if scenario == "partial":
            used = rng.randrange(0, f, 10)
        elif scenario == "franchise_done":
            used, sb_paid = f, rng.randrange(0, 600, 10)
        elif scenario == "near_cap":
            used, sb_paid = f, rng.randrange(600, 710, 10)
        bill = rng.randrange(50, 6000, 10)
        split = split_amount(bill, Year(f, used, sb_paid))
        lang = rng.choice(["de", "fr"])
        text = (_DE if lang == "de" else _FR).format(F=f, U=used, S=sb_paid, B=bill)
        cases.append(
            {
                "id": f"calc-{i + 1:03d}",
                "language": lang,
                "dialect": "text",
                "scenario": scenario,
                "reference_text": text,
                "criteria": ["CALC"],
                "acceptable_behaviors": ["answer"],
                "required_facts": [],
                "requires_citation": False,
                "requires_next_step": False,
                "expected_amounts": {
                    "customer": float(split.customer),
                    "insurer": float(split.insurer),
                },
            }
        )
    return cases
