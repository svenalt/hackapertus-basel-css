"""Calculation steps written by code. Run from src/backend: uv run pytest"""

from __future__ import annotations

import itertools
import re

import pytest

import explanation
import pipeline
import prompts
import wording
from calculator import cost_share

LANGUAGES = ("de", "fr", "it", "en")

# (bill, deductible, deductible paid before, co-payment paid before, child) -> the sentences chosen.
CASES = [
    # The bill lies within the deductible: sample bill Lea (B02) and E06 of the evaluation.
    ((1200, 2500, 0, 0, False), ["what", "within", "deductible_open"]),
    ((400, 2500, 0, 0, False), ["what", "within", "deductible_open"]),
    ((200, 300, 250, 0, False), ["deductible_rest_first", "copay", "total_both", "used_up_now", "cap_open"]),
    ((40, 300, 250, 0, False), ["what", "within_rest", "deductible_open"]),
    ((300, 300, 0, 0, False), ["what", "within", "used_up_now", "cap_open"]),
    # The bill goes past the deductible: test questions 2 and 9, sample bill Anna.
    ((1000, 300, 0, 0, False), ["deductible_first", "copay", "total_both", "used_up_now", "cap_open"]),
    ((1200, 500, 0, 0, False), ["deductible_first", "copay", "total_both", "used_up_now", "cap_open"]),
    # The deductible was used up before: E08.
    ((3000, 1000, 1000, 0, False), ["deductible_used_up", "copay", "total", "cap_open"]),
    # The cap limits the co-payment: E07, and a large first bill.
    ((1000, 300, 300, 680, False), ["deductible_used_up", "copay_capped", "total", "cap_now_reached", "nothing_more"]),
    ((10000, 300, 0, 0, False), ["deductible_first", "copay_capped", "total_both", "used_up_now", "cap_now_reached", "nothing_more"]),
    ((7300, 300, 0, 0, False), ["deductible_first", "copay", "total_both", "used_up_now", "cap_now_reached", "nothing_more"]),
    # The cap was reached before.
    ((1000, 300, 300, 700, False), ["deductible_used_up", "cap_reached_before", "total_nothing", "nothing_more"]),
    # A child: no deductible, cap of 350 francs.
    ((500, 0, 0, 0, True), ["no_deductible", "copay", "total", "cap_open"]),
    ((5000, 100, 0, 0, True), ["deductible_first", "copay_capped", "total_both", "used_up_now", "cap_now_reached", "nothing_more"]),
]


@pytest.mark.parametrize(("arguments", "keys"), CASES)
def test_sentences_for_each_state_of_deductible_and_cap(arguments, keys):
    assert explanation.parts(cost_share(*arguments)) == keys


def test_bill_within_the_deductible_says_what_is_still_open():
    # B02: the model wrote "Da die Franchise bereits erreicht ist" and left out the CHF 1'300.
    assert explanation.steps(cost_share(1200, 2500), "de") == (
        "Die Franchise ist der Betrag, den Sie pro Kalenderjahr zuerst selbst zahlen. Die Rechnung von 1'200 Franken "
        "liegt ganz innerhalb Ihrer Franchise von 2'500 Franken. Sie zahlen deshalb den ganzen Betrag selbst, und "
        "die Versicherung übernimmt nichts. Von Ihrer Franchise sind danach noch 1'300 Franken offen. Erst wenn sie "
        "aufgebraucht ist, übernimmt die Versicherung weitere Kosten, und Sie zahlen davon noch 10 Prozent "
        "Selbstbehalt, höchstens 700 Franken pro Jahr."
    )
    assert "noch 2'100 Franken offen" in explanation.steps(cost_share(400, 2500), "de")  # E06


def test_paid_deductible_is_not_subtracted_again():
    # E07: the model took 10 percent of "den verbleibenden 700 Franken" after a deductible that was already paid.
    assert explanation.steps(cost_share(1000, 300, 300, 680), "de") == (
        "Ihre Franchise von 300 Franken ist für dieses Jahr schon aufgebraucht. Auf die Rechnung von 1'000 Franken "
        "wären 10 Prozent Selbstbehalt 100 Franken. Der Selbstbehalt ist aber auf 700 Franken pro Jahr begrenzt, und "
        "davon haben Sie schon 680 Franken bezahlt. Sie zahlen deshalb nur noch 20 Franken Selbstbehalt. Sie zahlen "
        "von dieser Rechnung also 20 Franken, die Versicherung übernimmt 980 Franken. Damit ist der Höchstbetrag des "
        "Selbstbehalts von 700 Franken pro Jahr erreicht. Für weitere Behandlungen in diesem Kalenderjahr zahlen Sie "
        "keine Franchise und keinen Selbstbehalt mehr."
    )


def test_used_up_deductible_in_french_names_the_cap():
    # E08: "soit 200 francs ? Non, 10 % de 3000 francs", and no word on the cap.
    assert explanation.steps(cost_share(3000, 1000, 1000), "fr") == (
        "Votre franchise de 1'000 francs est déjà épuisée pour cette année. Sur la facture de 3'000 francs, vous "
        "payez 10 pour cent de quote-part, soit 300 francs. Vous payez donc 300 francs de cette facture, et "
        "l'assurance prend en charge 2'700 francs. Sur les prochaines factures de cette année, vous payez 10 pour "
        "cent de quote-part, jusqu'à ce que le montant maximal de 700 francs par an soit atteint. Il manque encore "
        "400 francs pour y arriver."
    )


def test_amounts_with_centimes():
    text = explanation.steps(cost_share("1234.55", 300), "de")
    assert "Auf die restlichen 934.55 Franken zahlen Sie 10 Prozent Selbstbehalt, das sind 93.46 Franken." in text
    assert "Zusammen zahlen Sie 393.46 Franken" in text and "übernimmt 841.09 Franken" in text


@pytest.mark.parametrize(("arguments", "language"), list(itertools.product([case for case, _ in CASES], LANGUAGES)))
def test_every_text_is_complete_neutral_and_made_of_known_amounts(arguments, language):
    share = cost_share(*arguments)
    codes = ["nothing_paid_before", "adult"]
    text = explanation.steps(share, language)
    limits = explanation.assumptions(share, codes, language, 2026)
    for written in (text, limits):
        assert not re.search(r"[{}]|\s\s|\bNone\b", written)
        assert len(written) <= 2000  # schemas.Turn: the text comes back in the history
    # No sentence reads as a recommendation (wording.py), or the whole answer would be replaced.
    assert wording.findings(f"{text} {limits}", personal=False) == []
    # Every amount is one the model was given too, so it can refer to it in a follow-up turn.
    known = pipeline._numbers_in(prompts.calculation_block(share, codes)) | {2026}
    assert pipeline._numbers_in(f"{text} {limits}") <= known
    # The person's total is said in words when it is nothing, in digits otherwise.
    if share.insured_pays:
        assert explanation.francs(share.insured_pays, language) in text


def test_same_sentences_in_every_language():
    assert all(TEXTS.keys() == explanation.TEXTS["de"].keys() for TEXTS in explanation.TEXTS.values())
    assert set(explanation.TEXTS) == set(LANGUAGES) == set(explanation.CURRENCY)
