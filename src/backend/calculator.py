"""Cost share of one bill in Swiss basic insurance, computed in code, not by the LLM.

Apertus without this step answered the test example (bill CHF 1000, deductible
CHF 300) with CHF 300 instead of CHF 370: it left out the co-payment. So the
model only extracts the numbers from the question, and this module does the
arithmetic.

Simplified model, which the answer states as assumptions: outpatient treatment
(no hospital contribution per day), co-payment of 10 % (no higher rate for
original drugs), the whole bill counts towards basic insurance, and all amounts
fall in the same calendar year.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

COPAY_RATE = Decimal("0.10")
COPAY_CAP_ADULT = Decimal("700")
COPAY_CAP_CHILD = Decimal("350")
# The deductibles the ordinance provides (KVV Art. 93 Abs. 1 and Art. 103 Abs. 1, as of 2026):
# the ordinary one of 300 francs and the optional ones; children have no ordinary deductible.
DEDUCTIBLES_ADULT = tuple(Decimal(level) for level in (300, 500, 1000, 1500, 2000, 2500))
DEDUCTIBLES_CHILD = tuple(Decimal(level) for level in (0, 100, 200, 300, 400, 500, 600))
CENT = Decimal("0.01")


@dataclass(frozen=True)
class CostShare:
    invoice: Decimal
    deductible: Decimal
    deductible_paid_before: Decimal
    copay_paid_before: Decimal
    copay_cap: Decimal
    deductible_part: Decimal
    copay_part: Decimal
    insured_pays: Decimal
    insurer_pays: Decimal

    @property
    def copay_cap_reached(self) -> bool:
        return self.copay_paid_before + self.copay_part >= self.copay_cap

    @property
    def deductible_open_before(self) -> Decimal:
        """What was left of the deductible before this bill."""
        return self.deductible - self.deductible_paid_before

    @property
    def deductible_open(self) -> Decimal:
        """What is left of the deductible after this bill, for the next ones of the year."""
        return self.deductible_open_before - self.deductible_part

    @property
    def above_deductible(self) -> Decimal:
        """The part of the bill beyond the deductible, which the co-payment is taken from."""
        return self.invoice - self.deductible_part

    @property
    def copay_uncapped(self) -> Decimal:
        """10 % of the part beyond the deductible, before the annual cap."""
        return (self.above_deductible * COPAY_RATE).quantize(CENT, ROUND_HALF_UP)

    @property
    def copay_cap_open(self) -> Decimal:
        """How much co-payment can still come this year after this bill, until the cap."""
        return self.copay_cap - self.copay_paid_before - self.copay_part


def _money(value: float | int | str | Decimal) -> Decimal:
    amount = Decimal(str(value))
    if amount < 0:
        raise ValueError(f"amount must not be negative: {value}")
    return amount.quantize(CENT, ROUND_HALF_UP)


def cost_share(
    invoice: float | int | str | Decimal,
    deductible: float | int | str | Decimal,
    deductible_paid_before: float | int | str | Decimal = 0,
    copay_paid_before: float | int | str | Decimal = 0,
    child: bool = False,
) -> CostShare:
    """Splits one bill: first the rest of the deductible, then 10 % of the remainder up to the cap.

    deductible_paid_before and copay_paid_before are what already counted in the
    same calendar year; an example without them assumes nothing was paid yet.
    """
    invoice_ = _money(invoice)
    deductible_ = _money(deductible)
    deductible_paid = min(_money(deductible_paid_before), deductible_)
    cap = COPAY_CAP_CHILD if child else COPAY_CAP_ADULT
    copay_paid = min(_money(copay_paid_before), cap)

    deductible_part = min(invoice_, deductible_ - deductible_paid)
    copay_due = ((invoice_ - deductible_part) * COPAY_RATE).quantize(CENT, ROUND_HALF_UP)
    copay_part = min(copay_due, cap - copay_paid)
    insured_pays = deductible_part + copay_part

    return CostShare(
        invoice=invoice_,
        deductible=deductible_,
        deductible_paid_before=deductible_paid,
        copay_paid_before=copay_paid,
        copay_cap=cap,
        deductible_part=deductible_part,
        copay_part=copay_part,
        insured_pays=insured_pays,
        insurer_pays=invoice_ - insured_pays,
    )


def chf(amount: Decimal) -> str:
    """CHF 370 or CHF 1'370.50, as written in Switzerland."""
    whole = amount == amount.to_integral_value()
    text = f"{amount:,.0f}" if whole else f"{amount:,.2f}"
    return "CHF " + text.replace(",", "'")
