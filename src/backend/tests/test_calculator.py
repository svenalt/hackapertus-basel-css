"""Cost share arithmetic. Run from src/backend: uv run pytest"""

from __future__ import annotations

from decimal import Decimal

import pytest

from calculator import chf, cost_share


def test_test_question_2_bill_1000_deductible_300():
    # data/data_description.md, questions 2 and 9: CHF 300 deductible + CHF 70 co-payment = CHF 370.
    share = cost_share(1000, 300)
    assert share.deductible_part == 300
    assert share.copay_part == 70
    assert share.insured_pays == 370
    assert share.insurer_pays == 630


def test_sample_bill_anna():
    # data/synthetic_leistungsabrechnung.pdf: CHF 1'200, Franchise CHF 500 -> 500 + 70 = 570, insurer 630.
    share = cost_share(1200, 500)
    assert (share.deductible_part, share.copay_part, share.insured_pays, share.insurer_pays) == (500, 70, 570, 630)


def test_sample_bill_lea():
    # data/synthetic_leistungsabrechnung_v2.pdf: CHF 1'200 within a CHF 2'500 Franchise, all paid by Lea.
    share = cost_share(1200, 2500)
    assert (share.deductible_part, share.copay_part, share.insured_pays, share.insurer_pays) == (1200, 0, 1200, 0)


def test_bill_below_the_deductible_is_paid_in_full():
    share = cost_share(200, 300)
    assert (share.deductible_part, share.copay_part, share.insured_pays, share.insurer_pays) == (200, 0, 200, 0)


def test_deductible_already_partly_used():
    share = cost_share(200, 300, deductible_paid_before=250)
    assert share.deductible_part == 50
    assert share.copay_part == 15
    assert share.insured_pays == 65


def test_deductible_reached_only_copay_remains():
    share = cost_share(400, 300, deductible_paid_before=300)
    assert share.deductible_part == 0
    assert share.copay_part == 40
    assert share.insurer_pays == 360


def test_copay_stops_at_the_annual_cap():
    share = cost_share(10_000, 300)
    assert share.copay_part == 700
    assert share.insured_pays == 1000
    assert share.copay_cap_reached


def test_copay_cap_counts_what_was_paid_earlier_in_the_year():
    share = cost_share(1000, 300, deductible_paid_before=300, copay_paid_before=650)
    assert share.copay_part == 50


def test_children_have_a_lower_cap():
    share = cost_share(10_000, 0, child=True)
    assert share.copay_part == 350


def test_amounts_are_rounded_to_cents():
    share = cost_share("1000.55", 300)
    assert share.copay_part == Decimal("70.06")


def test_negative_amounts_are_rejected():
    with pytest.raises(ValueError):
        cost_share(-1, 300)


def test_swiss_number_format():
    assert chf(Decimal("370.00")) == "CHF 370"
    assert chf(Decimal("1370.5")) == "CHF 1'370.50"


@pytest.mark.parametrize(
    ("arguments", "open_before", "open_after", "above", "uncapped", "cap_open"),
    [
        ((1200, 2500), 2500, 1300, 0, 0, 700),  # sample bill Lea: CHF 1'300 of the deductible stay open
        ((1000, 300), 300, 0, 700, 70, 630),
        ((1000, 300, 300, 680), 0, 0, 1000, 100, 0),  # the cap leaves CHF 20 of the CHF 100
        ((200, 300, 250), 50, 0, 150, 15, 685),
    ],
)
def test_what_is_open_before_and_after_the_bill(arguments, open_before, open_after, above, uncapped, cap_open):
    share = cost_share(*arguments)
    assert share.deductible_open_before == open_before
    assert share.deductible_open == open_after
    assert share.above_deductible == above
    assert share.copay_uncapped == uncapped
    assert share.copay_cap_open == cap_open
