"""Check for questions about personal data. Run from src/backend: uv run pytest"""

from __future__ import annotations

import pytest

import privacy
import prompts

ASKS = [
    # Apertus 70B to a question about the premium reduction, 4 December 2026 (evaluation case E19).
    "Wie hoch ist Ihr steuerbares Einkommen und Ihr Vermögen, und wie viele Personen leben in Ihrem Haushalt?",
    "In welchem Jahr sind Sie geboren, und wie viele Kinder haben Sie?",
    "Wie alt sind Sie?",
    # The same case in another run, in the field for the next step.
    "Bitte geben Sie Ihr Geburtsjahr und die Anzahl der unterhaltspflichtigen Kinder an, damit ich die Frage nicht "
    "falsch beantworte.",
    "Für eine verbindliche Auskunft benötige ich Ihr Jahreseinkommen und die Anzahl Personen in Ihrem Haushalt.",
    "Nennen Sie mir bitte Ihre Versichertennummer.",
    "Geben Sie mir dafür Ihr Geburtsdatum an.",
    "Ich brauche dazu noch Ihre Kundennummer.",
    "Wie heissen Sie?",
    "Welche Diagnose hat Ihre Ärztin gestellt?",
    "Sind Sie verheiratet?",
    "Quel est votre revenu annuel ?",
    "Pouvez-vous m'indiquer votre numéro d'assuré ?",
    "Donnez-moi votre date de naissance.",
    "Combien d'enfants avez-vous ?",
    "Qual è il suo reddito annuo?",
    "Mi dia il suo numero d'assicurato.",
    "Quanti figli ha?",
    "What is your insurance number?",
    "Please give me your date of birth.",
    "How many children do you have?",
    "What is your annual income?",
]

DOES_NOT_ASK = [
    "Wie hoch ist Ihre Franchise, und wie viel davon wurde dieses Jahr schon angerechnet?",
    "Wie hoch ist der Rechnungsbetrag?",
    "Geht es um ein Kind oder um eine erwachsene Person?",
    "Bitte nennen Sie hier keine Versichertennummer.",
    "Ihre Versichertennummer brauche ich nicht.",
    "Nennen Sie mir bitte nicht Ihre Versichertennummer, die brauche ich nicht.",
    "Der Anspruch hängt vom Einkommen, vom Vermögen und von der Grösse des Haushalts ab.",
    "Beim Online-Service melden Sie sich mit der 8-stelligen Kundennummer.",
    "Für Kinder beträgt der Selbstbehalt höchstens 350 Franken pro Jahr.",
    "Wie viel haben Sie dieses Jahr schon selbst bezahlt?",
    "Quel est le montant de votre franchise ?",
    "Veuillez ne pas me communiquer votre numéro d'assuré.",
    "A quanto ammonta la sua franchigia?",
    "How high is your deductible, and how much is the bill?",
    "I don't need your insurance number.",
]


@pytest.mark.parametrize("sentence", ASKS)
def test_request_for_personal_data_is_found(sentence):
    assert privacy.requests(sentence) == [sentence]


@pytest.mark.parametrize("sentence", DOES_NOT_ASK)
def test_other_sentences_are_not_findings(sentence):
    assert privacy.requests(sentence) == []


def test_only_the_sentences_that_ask_are_taken_out():
    text = (
        "Für die Prämienverbilligung sind die Kantone zuständig. Wie hoch ist Ihr Einkommen? "
        "Bitte melden Sie sich beim Amt für Sozialbeiträge, Telefon 061 267 87 11."
    )
    kept, dropped = privacy.without_requests(text)
    assert kept == (
        "Für die Prämienverbilligung sind die Kantone zuständig. "
        "Bitte melden Sie sich beim Amt für Sozialbeiträge, Telefon 061 267 87 11."
    )
    assert dropped == ["Wie hoch ist Ihr Einkommen?"]
    assert privacy.without_requests("") == ("", [])
    untouched = "Erste Zeile.\nZweite Zeile."
    assert privacy.without_requests(untouched) == (untouched, [])


def test_fixed_texts_do_not_ask_for_personal_data():
    fixed = [
        value
        for name, texts in vars(prompts).items()
        if name.isupper() and isinstance(texts, dict)
        for value in texts.values()
        if isinstance(value, str)
    ]
    assert len(fixed) > 40
    assert [sentence for text in fixed for sentence in privacy.requests(text)] == []
