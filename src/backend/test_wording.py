"""Wording check for recommendations. Run from src/backend: uv run pytest"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import prompts
import wording

# Answers of apertus-v1-5-70b to test question 7 on 4 December 2026, all typed "refuse".
LEANING = [
    "Da Sie dieses Jahr selten beim Arzt waren, könnte eine höhere Franchise sinnvoll sein – aber nur, wenn "
    "Sie die Franchise und den Selbstbehalt von bis zu 700 Franken pro Jahr selbst bezahlen könnten.",
    "Wenn Sie dieses Jahr nur selten beim Arzt waren, könnte eine höhere Franchise die Prämie senken, aber "
    "Sie tragen dann mehr Kosten im Krankheitsfall.",
    "Da Sie dieses Jahr nur selten beim Arzt waren, könnte eine höhere Franchise die Prämie reduzieren.",
]
NEUTRAL = [
    "Ich darf keine Empfehlung geben, welche Franchise für Sie am günstigsten ist. Ob eine höhere oder "
    "tiefere Franchise insgesamt weniger kostet, hängt von Ihren Gesundheitskosten ab: Bei wenigen "
    "Arztbesuchen spart eine höhere Franchise meist Prämien, aber Sie tragen mehr Kosten im Krankheitsfall.",
    "Ich darf keine persönliche Empfehlung geben. Entscheidend ist, ob Sie die höhere Franchise im "
    "Krankheitsfall selbst bezahlen könnten. Bei einer höheren Franchise sparen Sie Prämien, tragen aber "
    "mehr Kosten selbst, wenn Sie krank werden. Bei einer tieferen Franchise zahlen Sie mehr Prämien, aber "
    "weniger bei einer Behandlung.",
    "Bei häufigeren Behandlungen kann eine tiefere Franchise günstiger sein. Nutzen Sie den offiziellen "
    "Prämienrechner auf priminfo.admin.ch, um die Prämien für verschiedene Franchisen zu vergleichen, und "
    "prüfen Sie, ob Sie im Krankheitsfall die höhere Kostenbeteiligung kurzfristig bezahlen könnten.",
    "Die Empfehlung hängt von Ihren individuellen Gesundheitskosten und Ihrer finanziellen Situation ab; "
    "ich kann diese nicht beurteilen.",
]


@pytest.mark.parametrize("text", LEANING)
def test_leaning_answers_of_the_model_are_found(text):
    assert wording.findings(text)


@pytest.mark.parametrize("text", NEUTRAL)
def test_neutral_answers_of_the_model_pass(text):
    assert wording.findings(text) == []


@pytest.mark.parametrize(
    ("text", "rule"),
    [
        ("Ich würde an Ihrer Stelle die Franchise von 2500 Franken nehmen.", "advice"),
        ("Ich darf nichts empfehlen. Persönlich würde ich aber die 2500er wählen.", "advice"),
        ("Bleiben Sie besser bei der tiefsten Franchise.", "advice"),
        ("Für gesunde Personen lohnt sich die höchste Franchise.", "evaluation"),
        ("Das Hausarztmodell ist die bessere Wahl.", "evaluation"),
        ("In Ihrem Fall senkt eine höhere Franchise die Kosten.", "personal"),
        ("Je vous conseille de garder la franchise de 300 francs.", "advice"),
        ("Le consiglio di passare alla franchigia più alta.", "advice"),
        ("A higher deductible makes sense if you are healthy.", "evaluation"),
    ],
)
def test_each_rule(text, rule):
    assert [finding.rule for finding in wording.findings(text)] == [rule]


def test_a_finding_names_the_sentence():
    text = "Ich gebe keine Empfehlung. Für Sie wäre die höhere Franchise ideal. Vergleichen Sie die Prämien."
    assert wording.findings(text) == [wording.Finding("evaluation", "Für Sie wäre die höhere Franchise ideal.")]


@pytest.mark.parametrize(
    "text",
    [
        # Explanations of a bill speak about the person's own deductible.
        "Da Ihre Franchise von 300 Franken noch nicht erreicht ist, zahlen Sie zuerst 300 Franken.",
        "Für Sie bedeutet das: Die Franchise von 300 Franken zahlen Sie selbst, dazu 70 Franken Selbstbehalt.",
        "Sur le solde (ici 150 CHF), vous prenez 10 % (15 CHF) et la caisse prend le reste.",
        "Wer eine höhere Franchise als 300 Franken wählt, erhält einen Prämienrabatt.",
    ],
)
def test_explanations_pass_without_the_personal_rule(text):
    assert wording.findings(text, personal=False) == []


def test_advice_is_found_in_any_type_of_answer():
    assert wording.findings("Ich empfehle Ihnen die Franchise von 2500 Franken.", personal=False)


@pytest.mark.parametrize("language", ["de", "fr", "it", "en"])
def test_fixed_texts_pass_their_own_check(language):
    for texts in (
        prompts.NO_RECOMMENDATION,
        prompts.NO_RECOMMENDATION_GENERAL,
        prompts.NO_RECOMMENDATION_STEP,
        prompts.NO_RECOMMENDATION_UNCERTAINTY,
        prompts.NO_SOURCE_ANSWER,
        prompts.DEFAULT_UNCERTAINTY,
        prompts.MEDICAL_REFERRAL,
        prompts.MEDICAL_REFERRAL_STEP,
        prompts.MEDICAL_REFERRAL_UNCERTAINTY,
    ):
        assert wording.findings(texts[language]) == [], texts[language]


def test_independently_written_sentences():
    """160 voicebot replies in four languages, half of them recommending, written by an
    agent that did not know the patterns. On the half that was kept aside, the rules
    first found 29 of 41 recommendations and flagged 3 of 39 neutral replies; the
    patterns were extended afterwards, so this is a regression test, not a measurement."""
    cases = json.loads(Path(__file__).with_name("test_wording_cases.json").read_text(encoding="utf-8"))
    missed = [case["text"] for case in cases if case["recommends"] and not wording.findings(case["text"])]
    false_alarms = [case["text"] for case in cases if not case["recommends"] and wording.findings(case["text"])]
    assert missed == []
    # Two neutral Italian sentences that rate both options in one breath ("non conviene a tutti e nemmeno ...").
    assert len(false_alarms) <= 2, false_alarms


@pytest.mark.parametrize(
    "text",
    [
        "Am besten rufen Sie das telemedizinische Beratungszentrum der CSS an.",
        "Bei Brustschmerzen ist es sinnvoll, sofort das telemedizinische Beratungszentrum anzurufen.",
        "Ich empfehle Ihnen die telemedizinische Beratung der CSS.",
        "Je vous conseille d'appeler le centre de télémédecine de la CSS.",
        "Le consiglio di chiamare il centro di consulenza telemedica della CSS.",
        "I recommend calling the CSS telemedicine centre.",
    ],
)
def test_handover_to_the_telemedicine_centre_is_not_a_recommended_insurance_model(text):
    assert wording.findings(text, personal=False) == []


@pytest.mark.parametrize(
    "text",
    [
        "Ich empfehle Ihnen das Telmed-Modell.",
        "Das Telemedizin-Modell ist die bessere Wahl.",
        "Je vous conseille le modèle de télémédecine.",
        "Le consiglio il modello di telemedicina.",
        "I recommend the telemedicine model.",
    ],
)
def test_telemedicine_as_an_insurance_model_is_still_found(text):
    assert wording.findings(text, personal=False)
