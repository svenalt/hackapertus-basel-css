"""The amounts a statement of benefits (Leistungsabrechnung) prints, read in code.

A statement already says what the person pays and what the insurer pays. For a
question about it, those printed amounts are the answer, so no model copies them
and nothing is worked out from a model's reading of them. The calculator only
repeats the split from the statement's own figures: if it arrives at the printed
amounts, the answer explains them with its steps; if not, the statement follows
rules the calculator does not model (a hospital contribution, 20 % on a drug)
and no calculation is shown.

The line "Franchise im Kalenderjahr 2026: CHF 500.00 von CHF 500.00
ausgeschöpft" is the state after the statement. Apertus took it for what had
counted before, and the calculator then left the deductible out: CHF 120
instead of CHF 570 for the sample bill. What counted before is therefore worked
out here, as the year's amount minus the part of this statement.

Only the layout of the CSS sample statements (data/synthetic_leistungsabrechnung*.pdf)
is read, from the text layer of the PDF or from the Markdown table Apertus
writes for a photo of it. Any other document is not a statement for this module.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from calculator import COPAY_CAP_ADULT, COPAY_CAP_CHILD, CostShare, cost_share

_AMOUNT = r"(\d{1,3}(?:['’]\d{3})+(?:\.\d{2})?|\d+(?:\.\d{2})?)"
_CELLS = r"[\s|*]+"  # between two cells of a row: spaces in a PDF, "| **" in the table of a photo
_LABEL_END = r"[\s:*]*(?:CHF\s*)?"  # from a label to its amount
_TOTAL_ROW = re.compile(
    rf"^[\s|*]*Total[\s|*:]+{_AMOUNT}{_CELLS}{_AMOUNT}{_CELLS}{_AMOUNT}{_CELLS}{_AMOUNT}", re.IGNORECASE | re.MULTILINE
)
_OWN_SHARE = re.compile(rf"Ihr\s+Anteil\s+in\s+dieser\s+Abrechnung{_LABEL_END}{_AMOUNT}", re.IGNORECASE)
_REIMBURSED = re.compile(rf"Vergütung\s+durch\s+Ihre\s+Krankenversicherung{_LABEL_END}{_AMOUNT}", re.IGNORECASE)
_DEDUCTIBLE_YEAR = re.compile(
    rf"Franchise\s+im\s+Kalenderjahr\s+\d{{4}}{_LABEL_END}{_AMOUNT}\s+von{_LABEL_END}{_AMOUNT}", re.IGNORECASE
)
_COPAY_YEAR = re.compile(
    rf"Selbstbehalt\s+im\s+Kalenderjahr\s+\d{{4}}{_LABEL_END}{_AMOUNT}\s+von\s+(?:max\.?)?{_LABEL_END}{_AMOUNT}",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Statement:
    total: Decimal  # all services on the statement
    deductible_part: Decimal  # of the total, what went to the deductible
    copay_part: Decimal  # of the total, the co-payment
    reimbursed: Decimal  # what the insurer pays
    deductible: Decimal  # level of the deductible
    deductible_used: Decimal  # of it, used this calendar year, this statement included
    copay_used: Decimal  # co-payment this calendar year, this statement included
    copay_cap: Decimal

    @property
    def own_share(self) -> Decimal:
        return self.deductible_part + self.copay_part


def _amounts(pattern: re.Pattern, text: str) -> tuple[Decimal, ...] | None:
    """The amounts of the one line the pattern finds; None without it, or with two that differ."""
    found = {
        tuple(Decimal(re.sub(r"['’]", "", amount)) for amount in match.groups()) for match in pattern.finditer(text)
    }
    return found.pop() if len(found) == 1 else None


def read(text: str) -> Statement | None:
    """The statement in the text of a document, if its printed amounts add up; else None.

    A misread digit on a photo breaks one of the sums, so such a statement is
    not used rather than used with a wrong amount.
    """
    total_row = _amounts(_TOTAL_ROW, text)
    own_share = _amounts(_OWN_SHARE, text)
    reimbursed = _amounts(_REIMBURSED, text)
    deductible_year = _amounts(_DEDUCTIBLE_YEAR, text)
    copay_year = _amounts(_COPAY_YEAR, text)
    if not (total_row and own_share and reimbursed and deductible_year and copay_year):
        return None
    found = Statement(*total_row, deductible_year[1], deductible_year[0], *copay_year)
    adds_up = (
        found.own_share == own_share[0]
        and found.reimbursed == reimbursed[0]
        and found.own_share + found.reimbursed == found.total
        and found.deductible_part <= found.deductible_used <= found.deductible
        and found.copay_part <= found.copay_used <= found.copay_cap
    )
    return found if adds_up else None


def split(statement: Statement) -> CostShare | None:
    """The calculator's split from the statement's own figures, if it gives the printed amounts; else None."""
    if statement.copay_cap not in (COPAY_CAP_ADULT, COPAY_CAP_CHILD):
        return None
    share = cost_share(
        statement.total,
        statement.deductible,
        statement.deductible_used - statement.deductible_part,
        statement.copay_used - statement.copay_part,
        child=statement.copay_cap == COPAY_CAP_CHILD,
    )
    printed = (statement.deductible_part, statement.copay_part)
    return share if (share.deductible_part, share.copay_part) == printed else None
