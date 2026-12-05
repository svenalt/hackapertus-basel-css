"""Answer pipeline with a fake Apertus, and the knowledge base files. Run from src/backend: uv run pytest"""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path

import pytest

import combine
import explanation
import knowledge
import llm
import pipeline
import prompts
import statement
from schemas import Turn

ENTRY = """---
id: {id}
title: {title}
source: KVV Art. 103
url: https://example.org/de/{id}
url_fr: https://example.org/fr/{id}
stand: 2026
---
{text}
"""


TOPIC = pipeline._topic


COVERED = {"empfehlung": False, "sprache": "de", "thema": "kostenbeteiligung"}


async def _covered(question, history, model):
    return COVERED


@pytest.fixture
def kb(tmp_path, monkeypatch):
    """A two-entry knowledge base instead of the real one, and no scope step.

    The scope step asks the model before every answer. Without it here, the tests of
    the other calls need not answer it; the tests of the step itself use scope_step.
    """
    for entry_id, title, text in [
        ("franchise", "Franchise", "Die Franchise ist der feste Jahresbetrag, den Versicherte selbst zahlen."),
        ("selbstbehalt", "Selbstbehalt", "Der Selbstbehalt beträgt 10 Prozent der Kosten über der Franchise."),
    ]:
        (tmp_path / f"{entry_id}.md").write_text(ENTRY.format(id=entry_id, title=title, text=text), encoding="utf-8")
    monkeypatch.setenv("KB_DIR", str(tmp_path))
    monkeypatch.setenv("CSS_APP_BACKEND", "apertus")
    monkeypatch.setenv("LLM_BASE_URL", "http://llm.test")
    monkeypatch.setattr(pipeline, "_topic", _covered)
    knowledge.entries.cache_clear()
    yield
    knowledge.entries.cache_clear()


@pytest.fixture
def scope_step(monkeypatch):
    """The scope step as it runs in production; after kb in the arguments of a test."""
    monkeypatch.setattr(pipeline, "_topic", TOPIC)


def fake_llm(monkeypatch, reply: dict, numbers: dict | None = None, scope: dict | None = None) -> list[dict]:
    """Answers the number extraction and the answer call; returns what was sent.

    scope is the reply of the scope step, which only asks in tests that use scope_step
    or the real knowledge base. Without it, the question counts as covered and that
    call is left out of what comes back.
    """
    calls = []

    async def chat_json(system, user, schema, name, max_tokens, model, early=None, parse=None):
        if name == "thema" and scope is None:
            return COVERED
        calls.append({"system": system, "user": user, "schema": schema, "name": name, "model": model})
        if name == "thema":
            return scope
        if name == "zahlen":
            assert numbers is not None, "number extraction called unexpectedly"
            return numbers
        return parse(reply) if parse and reply is not None else reply

    monkeypatch.setattr(pipeline, "_chat_json", chat_json)
    return calls


def numbers(rechnung=None, franchise=None, angerechnet=None, kind=None):
    return {
        "rechnung_chf": rechnung,
        "franchise_chf": franchise,
        "franchise_bereits_angerechnet_chf": angerechnet,
        "selbstbehalt_bereits_bezahlt_chf": None,
        "kind": kind,
    }


def reply(text, quellen=("franchise",), antwortart="erklaeren", sprache="de", rueckfrage=None, anliegen="versicherung"):
    return {
        "anliegen": anliegen,
        "antwortart": antwortart,
        "naechster_schritt": None,
        "rueckfrage": rueckfrage,
        "sprache": sprache,
        "text": text,
        "unsicherheit": None,
        "verwendete_quellen": list(quellen),
    }


def ask(question="Was ist die Franchise?", history=(), language=None, document=None, preview=None):
    turns = [Turn(role=role, text=text) for role, text in history]
    return asyncio.run(pipeline.answer(question, language, None, turns, document, preview))


QUESTION_2 = "Meine Franchise beträgt 300 Franken und ich bekomme eine Arztrechnung über 1’000 Franken."


def test_question_2_uses_the_calculator_not_the_model(kb, monkeypatch):
    calls = fake_llm(
        monkeypatch,
        reply("Zuerst 300 Franken Franchise, dann 70 Franken Selbstbehalt, total 370 Franken.", ["franchise", "selbstbehalt"]),
        numbers(1000, 300, angerechnet=0),
    )
    result = ask(QUESTION_2)
    assert [call["name"] for call in calls] == ["zahlen", "antwort"]
    assert result.type == "answer"
    assert result.calculation.insured_pays_chf == 370
    assert result.calculation.insurer_pays_chf == 630
    assert result.calculation.assumptions == ["nothing_paid_before", "adult"]
    assert "Die versicherte Person zahlt insgesamt: CHF 370" in calls[1]["user"]
    assert result.guardrails == []


# The sentence code adds to an answer to name its sources: the test entries link to example.org.
SOURCE = " Quelle: example.org."

STEPS_QUESTION_2 = (
    "Zuerst zahlen Sie Ihre Franchise von 300 Franken selbst. Auf die restlichen 700 Franken zahlen Sie 10 Prozent "
    "Selbstbehalt, das sind 70 Franken. Zusammen zahlen Sie 370 Franken: 300 Franken Franchise und 70 Franken "
    "Selbstbehalt. Die Versicherung übernimmt 630 Franken. Ihre Franchise ist damit für dieses Jahr aufgebraucht. "
    "Von weiteren Rechnungen dieses Jahres zahlen Sie 10 Prozent Selbstbehalt, bis der Höchstbetrag von 700 Franken "
    "pro Jahr erreicht ist. Bis dahin fehlen noch 630 Franken."
)


def test_code_writes_the_calculation_steps_when_the_model_asks_for_them(kb, monkeypatch):
    fake_llm(monkeypatch, reply("RECHENWEG", ["franchise"]), numbers(1000, 300))
    result = ask(QUESTION_2)
    assert (result.type, result.text) == ("answer", STEPS_QUESTION_2 + SOURCE)
    assert result.calculation.insured_pays_chf == 370
    # The sources are the entries the sentences rest on, and the assumptions are those of the calculation.
    assert [source.title for source in result.sources] == ["Franchise (KVV Art. 103)", "Selbstbehalt (KVV Art. 103)"]
    assert result.uncertainty == (
        "Die Berechnung gilt für eine ambulante Behandlung, die ganz von der Grundversicherung gedeckt ist, mit 10 "
        "Prozent Selbstbehalt und allen Beträgen im gleichen Kalenderjahr. Angenommen ist, dass dieses Jahr vorher "
        "noch nichts an Franchise und Selbstbehalt angerechnet wurde. Der Höchstbetrag von 700 Franken gilt für "
        "Erwachsene. Beträge Stand 2026. Massgebend ist die Abrechnung Ihrer Versicherung."
    )
    assert result.guardrails == []


@pytest.mark.parametrize(
    "own_explanation",
    [
        # What Apertus 70B wrote around correct amounts in the evaluation runs of 4 December 2026.
        "Sie zahlen die gesamten 1000 Franken selbst. Da die Franchise bereits erreicht ist, fällt kein Selbstbehalt an.",
        "Von den restlichen 700 Franken zahlen Sie 10 Prozent, also 200 Franken? Nein, 70 Franken. Total 370 Franken.",
        "Zuerst zahlen Sie die Franchise.",
    ],
)
def test_the_models_own_explanation_of_a_calculation_is_dropped(kb, monkeypatch, own_explanation):
    calls = fake_llm(monkeypatch, reply(own_explanation), numbers(1000, 300))
    result = ask(QUESTION_2)
    assert result.text == STEPS_QUESTION_2 + SOURCE
    assert [call["name"] for call in calls] == ["zahlen", "antwort"]  # no second draft for the 200 from nowhere
    assert result.guardrails == []


def test_steps_are_not_read_out_again_for_a_follow_up_about_something_else(kb, monkeypatch):
    history = [("user", QUESTION_2), ("assistant", STEPS_QUESTION_2)]
    text = "Die Franchise ist der feste Jahresbetrag, den Versicherte selbst zahlen."
    fake_llm(monkeypatch, reply(text), numbers(1000, 300))
    result = ask("Und was ist eigentlich die Franchise?", history)
    assert (result.type, result.text, result.calculation) == ("answer", text + SOURCE, None)


def test_steps_read_out_before_are_not_shown_to_the_number_extraction(kb, monkeypatch):
    # "Ihre Franchise ist damit für dieses Jahr aufgebraucht" made the model take the deductible as paid before.
    history = [("user", QUESTION_2), ("assistant", STEPS_QUESTION_2)]
    calls = fake_llm(monkeypatch, reply("Die Franchise gilt pro Kalenderjahr."), numbers(1000, 300))
    ask("Und nächstes Jahr?", history)
    assert "aufgebraucht" not in calls[0]["user"] and "RÜCKFRAGE DES VOICEBOTS" not in calls[0]["user"]


def test_steps_replace_a_follow_up_text_that_explains_the_bill_again(kb, monkeypatch):
    history = [("user", QUESTION_2), ("assistant", STEPS_QUESTION_2)]
    fake_llm(monkeypatch, reply("Weil die Franchise schon erreicht war, zahlen Sie nur 370 Franken."), numbers(1000, 300))
    result = ask("Warum so viel?", history)
    assert result.text == STEPS_QUESTION_2 + SOURCE
    assert result.calculation.insured_pays_chf == 370


def test_steps_are_read_out_again_when_the_model_asks_for_them(kb, monkeypatch):
    history = [("user", QUESTION_2), ("assistant", STEPS_QUESTION_2)]
    fake_llm(monkeypatch, reply("RECHENWEG"), numbers(1000, 300))
    result = ask("Wie kommen Sie auf die 370 Franken?", history)
    assert result.text == STEPS_QUESTION_2 + SOURCE
    assert result.calculation.insured_pays_chf == 370


def test_steps_in_the_language_of_the_question(kb, monkeypatch):
    fake_llm(monkeypatch, reply("RECHENWEG", sprache="fr"), numbers(3000, 1000, angerechnet=1000))
    result = ask("J'ai une franchise de 1000 francs, déjà entièrement payée. Je reçois une facture de 3000 francs.")
    assert result.language == "fr"
    assert result.text.startswith("Votre franchise de 1'000 francs est déjà épuisée pour cette année.")
    assert "montant maximal de 700 francs par an" in result.text
    assert result.uncertainty.startswith("Le calcul vaut pour un traitement ambulatoire")


def test_the_word_rechenweg_in_an_answer_is_not_the_marker(kb, monkeypatch):
    text = "Der Rechenweg ist immer gleich: zuerst die Franchise, dann der Selbstbehalt."
    fake_llm(monkeypatch, reply(text))
    assert (ask("Wie ist der Rechenweg?").type, ask("Wie ist der Rechenweg?").text) == ("answer", text + SOURCE)


def test_second_draft_after_an_invented_number_gets_the_steps_too(kb, monkeypatch):
    drafts = iter(
        [
            reply("Bei 250 Franken wäre es anders. Wie hoch ist Ihre Franchise genau?", antwortart="rueckfrage"),
            reply("RECHENWEG"),
        ]
    )

    async def chat_json(system, user, schema, name, max_tokens, model, early=None, parse=None):
        return numbers(1000, 300) if name == "zahlen" else parse(next(drafts))

    monkeypatch.setattr(pipeline, "_chat_json", chat_json)
    result = ask(QUESTION_2)
    assert (result.type, result.text) == ("answer", STEPS_QUESTION_2 + SOURCE)
    assert result.guardrails == ["invented_numbers_rewritten"]


def test_steps_asked_for_without_a_calculation_become_a_clarifying_question(kb, monkeypatch):
    fake_llm(monkeypatch, reply("RECHENWEG"), numbers(1000))
    result = ask("Ich habe eine Rechnung über 1000 Franken, was zahle ich?")
    assert result.type == "clarify"
    assert "RECHENWEG" not in result.text
    assert result.text.endswith("?")
    assert result.calculation is None


def test_no_number_extraction_without_digits(kb, monkeypatch):
    calls = fake_llm(monkeypatch, reply("Die Franchise ist ein fester Jahresbetrag."))
    assert ask("Was ist die Franchise?").calculation is None
    assert [call["name"] for call in calls] == ["antwort"]


def test_no_calculation_without_a_deductible(kb, monkeypatch):
    calls = fake_llm(monkeypatch, reply("Wie hoch ist Ihre Franchise?", antwortart="rueckfrage"), numbers(200, None))
    assert ask("Ich habe eine Rechnung über 200 Franken.").calculation is None
    assert "BERECHNUNG" not in calls[1]["user"]


@pytest.mark.parametrize(
    "extracted",
    [numbers(200, 300), numbers(200, 0), numbers(0, 0)],
    ids=["invented deductible", "zero deductible for an adult", "zeros for missing numbers"],
)
def test_numbers_not_in_the_question_are_ignored(kb, monkeypatch, extracted):
    calls = fake_llm(monkeypatch, reply("Wie hoch ist Ihre Franchise?", antwortart="rueckfrage"), extracted)
    assert ask("Ich habe eine Rechnung über 200 Franken.").calculation is None
    assert "BERECHNUNG" not in calls[1]["user"]


def test_one_amount_copied_as_bill_and_deductible_is_not_calculated(kb, monkeypatch):
    # D05: "Stimmt das, dass die Versicherung 630 Franken zahlt?" gave a bill of 630 within a
    # deductible of 630, so the answer said the insurer pays nothing.
    calls = fake_llm(monkeypatch, reply("Das hängt von Ihrer Franchise ab.", antwortart="rueckfrage"), numbers(630, 630))
    assert ask("Stimmt das, dass die Versicherung 630 Franken zahlt?").calculation is None
    assert "BERECHNUNG" not in calls[1]["user"]


def test_deductible_already_reached(kb, monkeypatch):
    fake_llm(monkeypatch, reply("Sie zahlen 40 Franken Selbstbehalt."), numbers(400, 300, angerechnet=300))
    result = ask("Meine Franchise von 300 Franken ist erreicht, jetzt kommt eine Rechnung über 400 Franken.")
    assert result.calculation.deductible_part_chf == 0
    assert result.calculation.copay_part_chf == 40
    assert result.calculation.assumptions == ["adult"]


def test_clarifying_question_drops_the_calculation(kb, monkeypatch):
    fake_llm(monkeypatch, reply("Wie viel Franchise ist schon angerechnet?", antwortart="rueckfrage"), numbers(1000, 300))
    result = ask(QUESTION_2)
    assert result.type == "clarify"
    assert result.calculation is None


CLARIFIED = [
    ("user", "Ich habe eine Rechnung über 1000 Franken, was muss ich zahlen?"),
    ("assistant", "Das hängt von Ihrer Franchise ab. Wie hoch ist Ihre Franchise?"),
]


def test_amounts_from_earlier_turns_complete_the_calculation(kb, monkeypatch):
    calls = fake_llm(monkeypatch, reply("Sie zahlen 370 Franken."), numbers(1000, 300))
    result = ask("Sie beträgt 300 Franken.", CLARIFIED)
    assert result.calculation.insured_pays_chf == 370
    extraction, answer = calls
    assert "«Ich habe eine Rechnung über 1000 Franken, was muss ich zahlen?»" in extraction["user"]
    assert extraction["user"].endswith("AKTUELLE FRAGE: «Sie beträgt 300 Franken.»")
    # The voicebot's question is there to say what "sie" is; amounts still count only if the person said them.
    assert "RÜCKFRAGE DES VOICEBOTS DARAUF: «Das hängt von Ihrer Franchise ab. Wie hoch ist Ihre Franchise?»" in extraction["user"]
    assert "Voicebot: «Das hängt von Ihrer Franchise ab. Wie hoch ist Ihre Franchise?»" in answer["user"]
    assert answer["user"].index("BISHERIGES GESPRÄCH:") < answer["user"].index("FRAGE: «Sie beträgt 300 Franken.»")
    assert "BERECHNUNG" in answer["user"]


def test_earlier_amounts_are_used_for_a_follow_up_without_digits(kb, monkeypatch):
    calls = fake_llm(monkeypatch, reply("Zuerst die Franchise, dann der Selbstbehalt."), numbers(1000, 300))
    history = [("user", QUESTION_2), ("assistant", "Sie zahlen 370 Franken, die Versicherung 630 Franken.")]
    result = ask("Können Sie das einfacher erklären?", history)
    assert [call["name"] for call in calls] == ["zahlen", "antwort"]
    assert result.calculation.insured_pays_chf == 370


def test_amounts_named_by_the_voicebot_are_not_the_persons_bill(kb, monkeypatch):
    history = [
        ("user", "Wie funktioniert das mit der Franchise?"),
        ("assistant", "Ein Beispiel: Bei 300 Franken Franchise und einer Rechnung über 1000 Franken zahlen Sie 370."),
    ]
    calls = fake_llm(monkeypatch, reply("Zuerst zahlen Sie die Franchise."))
    assert ask("Und danach?", history).calculation is None
    assert [call["name"] for call in calls] == ["antwort"]  # the person named no amount: nothing to extract

    fake_llm(monkeypatch, reply("Wie hoch ist Ihre Franchise?", antwortart="rueckfrage"), numbers(1000, 300))
    assert ask("Meine Rechnung ist 200 Franken.", history).calculation is None


def test_numbers_from_earlier_turns_are_not_invented(kb, monkeypatch):
    calls = fake_llm(monkeypatch, reply("Wie gesagt: Bei 1000 Franken kommt es auf Ihre Franchise an."), numbers(1000))
    result = ask("Und was heisst das für mich?", CLARIFIED)
    assert [call["name"] for call in calls] == ["zahlen", "antwort"]  # no second draft
    assert result.type == "answer"


def test_no_history_leaves_the_prompts_as_they_were(kb, monkeypatch):
    calls = fake_llm(monkeypatch, reply("Die Franchise ist ein fester Jahresbetrag."), numbers(1000, 300))
    ask(QUESTION_2)
    assert calls[0]["user"] == QUESTION_2
    assert "BISHERIGES GESPRÄCH" not in calls[1]["user"]
    assert "APP-SPRACHE" not in calls[1]["user"]


def test_answer_language_is_that_of_the_question_and_the_app_language_is_a_hint(kb, monkeypatch):
    calls = fake_llm(monkeypatch, reply("La franchise est un montant annuel fixe.", sprache="fr"))
    result = ask("Qu'est-ce que la franchise ?", language="de")
    assert result.language == "fr"
    assert "APP-SPRACHE: de" in calls[0]["user"]


FRENCH_QUESTION = "Qu'est-ce que la franchise et est-ce que je dois la payer ?"


def test_sources_come_from_the_knowledge_base_in_the_question_language(kb, monkeypatch):
    fake_llm(monkeypatch, reply("La quote-part…", ["selbstbehalt", "selbstbehalt", "unfall"], sprache="fr"))
    result = ask(FRENCH_QUESTION)
    assert [source.url for source in result.sources] == ["https://example.org/fr/selbstbehalt"]
    assert result.sources[0].title == "Selbstbehalt (KVV Art. 103)"
    assert result.sources[0].id == "selbstbehalt"  # what the evaluation compares with the entries a case requires
    assert result.uncertainty.startswith("Information générale")


def test_answer_without_a_source_becomes_a_handover(kb, monkeypatch):
    fake_llm(monkeypatch, reply("Die Franchise beträgt immer 2500 Franken.", quellen=[]))
    result = ask()
    assert result.type == "refer"
    assert "nicht zuverlässig beantworten" in result.text
    assert result.sources == []
    # 2500 is in neither the question nor this knowledge base, so both checks name it.
    assert result.guardrails == ["invented_numbers_rewritten", "invented_numbers", "no_source"]


def test_answer_without_a_source_is_named_as_such(kb, monkeypatch):
    fake_llm(monkeypatch, reply("Die Franchise ist ein fester Jahresbetrag.", quellen=[]))
    assert ask().guardrails == ["no_source"]


def test_answer_names_its_sources_and_each_source_its_publisher(kb, monkeypatch):
    fake_llm(monkeypatch, reply("La franchise est un montant annuel fixe.", ["franchise", "selbstbehalt"], sprache="fr"))
    result = ask(FRENCH_QUESTION)
    # Both test entries link to example.org, which is named once; a host nobody is listed for names itself.
    assert result.text == "La franchise est un montant annuel fixe. Source : example.org."
    assert [source.publisher for source in result.sources] == ["example.org", "example.org"]
    assert [source.topic for source in result.sources] == ["Franchise", "Selbstbehalt"]


def test_source_sentence_names_who_publishes_the_linked_pages():
    def entry(url):
        return knowledge.Entry("id", "Titel", "Quelle", url, "2026", "Text")

    bag = entry("https://www.bag.admin.ch/de/krankenversicherung-wahlfranchisen")
    css = entry("https://www.css.ch/de/privatkunden/schnell-erledigt/mycss-kundenportal.html")
    law = entry("https://www.fedlex.admin.ch/eli/cc/1995/3867_3867_3867/de#art_93")
    assert pipeline._source_sentence([bag], "de") == "Quelle: Bundesamt für Gesundheit."
    assert pipeline._source_sentence([bag, css, bag], "de") == "Quellen: Bundesamt für Gesundheit und CSS."
    assert pipeline._source_sentence([bag, css, law], "fr") == (
        "Sources : Office fédéral de la santé publique, CSS et Ordonnance sur l'assurance-maladie (OAMal)."
    )
    assert pipeline._source_sentence([law], "it") == "Fonte: Ordinanza sull'assicurazione malattie (OAMal)."
    assert pipeline._source_sentence([css, law], "en") == "Sources: CSS and Health Insurance Ordinance (KVV)."


def test_source_sentence_is_not_said_twice_and_only_in_an_answer(kb, monkeypatch):
    own = "Die Franchise ist ein fester Jahresbetrag. Quelle: KVV Art. 103."
    fake_llm(monkeypatch, reply(own))
    assert ask().text == own
    for kind in ("rueckfrage", "keine_empfehlung", "weiterleiten"):
        fake_llm(monkeypatch, reply("Wie hoch ist Ihre Franchise?", antwortart=kind))
        assert "Quelle" not in ask().text


def test_every_page_of_the_real_knowledge_base_has_a_named_publisher(monkeypatch):
    monkeypatch.delenv("KB_DIR", raising=False)
    knowledge.entries.cache_clear()
    for entry in knowledge.entries().values():
        for language in ("de", "fr", "it", "en"):
            url = entry.url_for(language)
            host = url.split("/")[2].removeprefix("www.")
            assert entry.publisher(language) != host, f"{entry.id}: add {host} to knowledge.PUBLISHERS"
    knowledge.entries.cache_clear()


def test_handover_by_the_model_cites_the_contact_and_other_channels_only(kb, tmp_path, monkeypatch):
    for entry_id in ("kontakt-kundenservice", "mycss", "zahlungsverzug"):
        (tmp_path / f"{entry_id}.md").write_text(ENTRY.format(id=entry_id, title=entry_id, text="Text."), encoding="utf-8")
    knowledge.entries.cache_clear()
    text = "Ich habe keinen Zugriff auf Ihre Abrechnungen. Nutzen Sie myCSS oder rufen Sie uns an."
    fake_llm(monkeypatch, reply(text, ["mycss", "zahlungsverzug"], antwortart="weiterleiten"))
    result = ask("Können Sie nachschauen, was meine letzte Behandlung gekostet hat?")
    assert (result.type, result.text) == ("refer", text)
    assert [source.id for source in result.sources] == ["kontakt-kundenservice", "mycss"]
    # An answer keeps the entries the model cited.
    fake_llm(monkeypatch, reply("Rechnungen reichen Sie in myCSS ein.", ["mycss", "zahlungsverzug"]))
    assert [source.id for source in ask().sources] == ["mycss", "zahlungsverzug"]


def test_handover_keeps_its_text_without_a_source(kb, monkeypatch):
    fake_llm(monkeypatch, reply("Bitte wenden Sie sich an den Kundenservice.", [], antwortart="weiterleiten"))
    result = ask()
    assert result.type == "refer"
    assert result.text == "Bitte wenden Sie sich an den Kundenservice."
    assert result.guardrails == []


def test_invented_number_is_corrected_in_a_second_draft(kb, monkeypatch):
    drafts = iter([reply("Mit einer Franchise von 250 Franken zahlen Sie 150 Franken."), reply("Zuerst zahlen Sie die Franchise.")])
    calls = fake_llm(monkeypatch, None)
    real = pipeline._chat_json

    async def chat_json(*args, **kwargs):
        await real(*args, **kwargs)
        return kwargs["parse"](next(drafts))

    monkeypatch.setattr(pipeline, "_chat_json", chat_json)
    result = ask()
    assert result.text == "Zuerst zahlen Sie die Franchise." + SOURCE
    assert "KORREKTUR" not in calls[0]["user"]
    assert "stehen: 150, 250." in calls[1]["user"]
    assert result.guardrails == ["invented_numbers_rewritten"]


def test_invented_number_twice_becomes_a_fixed_clarifying_question(kb, monkeypatch):
    calls = fake_llm(monkeypatch, reply("Mit 250 Franken Franchise zahlen Sie 150.", antwortart="rueckfrage"))
    result = ask("Ich habe eine Rechnung, was muss ich zahlen?")
    assert len(calls) == 2
    assert result.type == "clarify"
    assert result.text.endswith("wie viel haben Sie dieses Jahr schon selbst bezahlt?")
    assert result.guardrails == ["invented_numbers_rewritten", "invented_numbers"]


def test_clarifying_question_is_appended_to_the_text(kb, monkeypatch):
    fake_llm(
        monkeypatch,
        reply("Das kann zweierlei heissen.", antwortart="rueckfrage", rueckfrage="Meinen Sie die Franchise oder den Selbstbehalt?"),
    )
    assert ask().text == "Das kann zweierlei heissen. Meinen Sie die Franchise oder den Selbstbehalt?"


def test_clarifying_question_for_amounts_asks_once_for_all_three(kb, monkeypatch):
    # Q08, E12, E23: the model asked for some of the amounts, three times, and never for the bill.
    fake_llm(
        monkeypatch,
        reply(
            "Das hängt von Ihrer Franchise ab. Wie hoch ist Ihre Franchise? Bitte nennen Sie mir Ihre Franchise. "
            "Das hängt von Ihrer Franchise ab.",
            antwortart="rueckfrage",
            rueckfrage="Wie viel haben Sie schon bezahlt?",
        ),
    )
    result = ask("Ich habe eine Rechnung bekommen, wie viel muss ich selber zahlen?")
    assert result.type == "clarify"
    assert result.text.count("?") == 1
    assert result.text.startswith("Das hängt von Ihrer Franchise ab. Allgemein gilt, Stand 2026: Erwachsene")
    assert result.text.endswith(prompts.CLARIFY_QUESTION["de"])
    assert "bill_question_fixed" in result.guardrails
    assert result.next_step == prompts.OUT_OF_SCOPE_STEP["de"]


@pytest.fixture
def maximum_entry(kb):
    """The entry on the cap of the co-payment next to the two of kb."""
    folder = Path(__import__("os").environ["KB_DIR"])
    (folder / "selbstbehalt-hoechstbetrag.md").write_text(
        ENTRY.format(id="selbstbehalt-hoechstbetrag", title="Höchstbetrag", text="Der Selbstbehalt ist auf 700 Franken begrenzt."),
        encoding="utf-8",
    )
    knowledge.entries.cache_clear()


def test_clarifying_question_for_amounts_cites_the_cap(kb, maximum_entry, monkeypatch):
    fake_llm(monkeypatch, reply("Das hängt von Ihrer Franchise ab. Wie hoch ist sie?", ["franchise"], antwortart="rueckfrage"))
    result = ask("Was muss ich zahlen?")
    assert [source.id for source in result.sources] == ["franchise", "selbstbehalt-hoechstbetrag"]


def test_clarifying_question_for_amounts_keeps_a_rule_the_model_named(kb, maximum_entry, monkeypatch):
    fake_llm(
        monkeypatch,
        reply("Der Selbstbehalt ist auf 700 Franken begrenzt, Stand 2026. Wie hoch ist Ihre Franchise?", antwortart="rueckfrage"),
    )
    text = ask("Was muss ich zahlen?").text
    assert "Allgemein gilt" not in text
    assert text == "Der Selbstbehalt ist auf 700 Franken begrenzt, Stand 2026. " + prompts.CLARIFY_QUESTION["de"]


def test_text_null_of_a_clarifying_question_is_not_read_out(kb, monkeypatch):
    # E10, E11, E23: the model wrote "null" as the text, and the answer read "null Wie hoch ...?".
    fake_llm(monkeypatch, reply("null", antwortart="rueckfrage", rueckfrage="Wie hoch ist Ihre Franchise?"))
    result = ask("Was kostet mich ein Arztbesuch?")
    assert not result.text.lower().startswith("null")
    assert result.text.startswith(pipeline.prompts.CLARIFY_EXPLANATION["de"])
    assert result.text.endswith(pipeline.prompts.CLARIFY_QUESTION["de"])


def test_clarifying_question_is_added_when_the_model_gives_none(kb, monkeypatch):
    fake_llm(monkeypatch, reply("Cela dépend de votre franchise.", antwortart="rueckfrage", sprache="fr"))
    assert ask(FRENCH_QUESTION).text.endswith("combien avez-vous déjà payé vous-même cette année ?")


def test_the_question_settles_the_language_the_model_reports(kb, monkeypatch):
    # With APP-SPRACHE "en", the model answered a German question in German and reported "en":
    # the sentence naming the sources came in English after a German text.
    fake_llm(monkeypatch, reply("Die Franchise ist ein fester Jahresbetrag.", sprache="en"))
    result = ask("Was ist der Unterschied zwischen Franchise und Selbstbehalt?", language="en")
    assert result.language == "de"
    assert result.text == "Die Franchise ist ein fester Jahresbetrag. Quelle: example.org."


def test_a_reply_without_words_keeps_the_language_the_model_reports(kb, monkeypatch):
    fake_llm(monkeypatch, reply("La franchise est un montant annuel fixe.", sprache="fr"), numbers())
    assert ask("300", language="fr").language == "fr"


def test_invented_number_twice_in_an_answer_becomes_a_handover(kb, monkeypatch):
    fake_llm(monkeypatch, reply("Die Franchise beträgt immer 2500 Franken."))
    result = ask()
    assert result.type == "refer"
    assert result.sources == []
    assert result.guardrails == ["invented_numbers_rewritten", "invented_numbers"]


@pytest.mark.parametrize(
    ("text", "invented"),
    [
        ("Sie zahlen 10 Prozent, höchstens 700 Franken, Stand 2026.", []),
        ("Bis am 31.12.2026 oder 0844 277 277 anrufen.", []),
        ("Mit einer Franchise von 250 Franken zahlen Sie 150 Franken.", ["150", "250"]),
        ("Von 1'000 Franken zahlen Sie 300.", []),
        ("In 3 Schritten, zuerst 5 Franken.", []),
    ],
)
def test_invented_numbers(kb, text, invented):
    question = "Rechnung über 1000 Franken, Franchise 300, Telefon?"
    known = "Der Selbstbehalt beträgt 10 Prozent, höchstens 700 Franken. Telefon 0844 277 277. Frist 31. Dezember."
    pipeline.knowledge.entries.cache_clear()
    import os
    from pathlib import Path

    (Path(os.environ["KB_DIR"]) / "franchise.md").write_text(ENTRY.format(id="franchise", title="Franchise", text=known), encoding="utf-8")
    assert pipeline._invented_numbers(text, question, None) == invented


def test_year_is_added_when_the_cap_is_named_without_it(kb, monkeypatch):
    fake_llm(monkeypatch, reply("Der Selbstbehalt ist auf 700 Franken begrenzt."))
    monkeypatch.setattr(pipeline, "_invented_numbers", lambda *args: [])
    assert ask().text == "Der Selbstbehalt ist auf 700 Franken begrenzt. Diese Beträge gelten für das Jahr 2026." + SOURCE


def test_fields_as_text_for_both_schemas(kb):
    from prompts import NUMBERS_SCHEMA, answer_schema

    assert '"rechnung_chf" (Zahl oder null)' in pipeline._fields_as_text(NUMBERS_SCHEMA)
    assert '"kind" (true oder false oder null)' in pipeline._fields_as_text(NUMBERS_SCHEMA)
    answer_fields = pipeline._fields_as_text(answer_schema(["franchise", "selbstbehalt"]))
    assert '"antwortart" (einer von: erklaeren, rueckfrage, keine_empfehlung, weiterleiten)' in answer_fields
    assert '"verwendete_quellen" (Liste aus: franchise, selbstbehalt)' in answer_fields
    assert '"rueckfrage" (Text oder null)' in answer_fields


def test_prompt_and_schema_use_the_knowledge_base(kb, monkeypatch):
    calls = fake_llm(monkeypatch, reply("Keine Empfehlung.", antwortart="keine_empfehlung"))
    ask()
    schema = calls[0]["schema"]["properties"]
    assert schema["verwendete_quellen"]["items"]["enum"] == ["franchise", "selbstbehalt"]
    assert schema["antwortart"]["enum"] == ["erklaeren", "rueckfrage", "keine_empfehlung", "weiterleiten"]
    assert schema["anliegen"]["enum"] == ["medizinischer_rat", "arztbesuch_und_kosten", "versicherung"]
    assert "[franchise] Franchise (Quelle: KVV Art. 103, Stand 2026)" in calls[0]["system"]


def gateway(monkeypatch, contents: list[str], finish_reason="stop") -> list[dict]:
    """A fake gateway that answers each chat completion with the next content; returns the request bodies."""
    import json

    import httpx

    bodies = []
    remaining = iter(contents)

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        choice = {"message": {"content": next(remaining)}, "finish_reason": finish_reason}
        return httpx.Response(200, json={"choices": [choice]})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs)
    )
    return bodies


SCHEMA = {
    "type": "object",
    "properties": {"text": {"type": "string"}, "art": {"type": ["string", "null"], "enum": ["a", "b", None]}},
}


def chat():
    return asyncio.run(pipeline._chat_json("system", "user", SCHEMA, "antwort", 500, "apertus"))


def test_unusable_model_output_is_retried_with_the_fields_in_the_prompt(kb, monkeypatch):
    bodies = gateway(monkeypatch, ["{ \n", 'Hier ist die Antwort: {"text": "ok", "art": "a"}'])
    assert chat() == {"text": "ok", "art": "a"}
    assert bodies[0]["response_format"]["json_schema"]["strict"] is True
    assert bodies[0]["stop"] == ["\n\n\n", "\n \n \n"]
    assert "response_format" not in bodies[1]
    assert bodies[1]["messages"][0]["content"].endswith(
        'mit genau diesen Feldern: "text" (Text); "art" (einer von: a, b, None).'
    )


def test_answer_reply_takes_a_clarifying_question_without_text():
    found = prompts.AnswerReply.model_validate(
        reply(None, antwortart="rueckfrage", rueckfrage="Wie hoch ist Ihre Franchise?"), context={"labels": {"franchise"}}
    )
    assert (found.text, found.rueckfrage, found.kind) == ("", "Wie hoch ist Ihre Franchise?", "clarify")


@pytest.mark.parametrize(
    "fields",
    [
        reply(None),  # an explanation needs its text
        reply(None, antwortart="rueckfrage"),  # and a clarifying question its question
        reply(None, antwortart="rueckfrage", rueckfrage=" "),
        reply(42),  # strict: a number is not taken for a text
        reply("ok", antwortart="medizinisch"),
        {**reply("ok"), "extra": "field"},
    ],
    ids=["no text", "no text, no question", "blank question", "number", "unknown type", "extra field"],
)
def test_answer_reply_rejects_output_that_does_not_fit(fields):
    with pytest.raises(ValueError):
        prompts.AnswerReply.model_validate(fields, context={"labels": {"franchise"}})


def test_clarifying_question_with_its_text_null_is_answered(kb, monkeypatch):
    """Test case E12: the gateway's JSON was cut at a blank line, and the retry left "text" null."""
    import httpx

    label = next(iter(knowledge.entries()))
    contents = iter(
        [
            '{ "anliegen": "versicherung", "antwortart": "rueckfrage", "naechster_schritt": null, '
            '"rueckfrage": "Quel est le montant ?", "sprache": "fr", "text": "Cela dépend.", "unsicherheit": null, ',
            json.dumps(
                {
                    "anliegen": "versicherung",
                    "antwortart": "rueckfrage",
                    "naechster_schritt": None,
                    "rueckfrage": "Quel est le montant de la facture ?",
                    "sprache": "fr",
                    "text": None,
                    "unsicherheit": None,
                    "verwendete_quellen": [label],
                }
            ),
        ]
    )

    def handler(request: httpx.Request) -> httpx.Response:
        event = {"choices": [{"delta": {"content": next(contents)}, "finish_reason": "stop"}]}
        return httpx.Response(200, content=f"data: {json.dumps(event)}\n\ndata: [DONE]\n\n".encode())

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs)
    )
    result = ask("Combien l'assurance va-t-elle me rembourser ?", language="fr")
    assert result.type == "clarify"
    assert result.text.startswith(pipeline.prompts.CLARIFY_EXPLANATION["fr"])  # the fixed explanation comes first
    assert result.text.endswith(pipeline.prompts.CLARIFY_QUESTION["fr"])  # one question for all three amounts


@pytest.mark.parametrize(
    "content",
    ["{", '{"text": "ok"}', '{"text": 5, "art": "a"}', '{"text": "ok", "art": "c"}', '["text"]'],
    ids=["no JSON", "missing field", "wrong type", "value not in enum", "not an object"],
)
def test_unusable_model_output_twice_is_an_error(kb, monkeypatch, content):
    bodies = gateway(monkeypatch, [content, content])
    with pytest.raises(pipeline.LLMError):
        chat()
    assert len(bodies) == 2


def test_cut_off_model_output_is_not_used(kb, monkeypatch):
    gateway(monkeypatch, ['{"text": "ok", "art": null}'] * 2, finish_reason="length")
    with pytest.raises(pipeline.LLMError, match="cut off"):
        chat()


@pytest.mark.parametrize(
    ("text", "amount", "expected"),
    [
        ("Sie zahlen 370 Franken.", "370", True),
        ("Sie zahlen CHF 1'370.", "1370", True),
        ("Sie zahlen 1 370 francs.", "1370", True),
        ("Sie zahlen 1370,50 Franken.", "1370.50", True),
        ("The bill is 1,370 francs.", "1370", True),
        ("The bill is 1,370.50 francs.", "1370.50", True),
        ("Sie zahlen 1,370 Franken.", "370", False),
        ("Sie zahlen 3700 Franken.", "370", False),
        ("Sie zahlen 37 Franken.", "370", False),
    ],
)
def test_mentions(text, amount, expected):
    from decimal import Decimal

    assert pipeline._mentions(text, Decimal(amount)) is expected


def test_real_knowledge_base_is_valid(monkeypatch):
    monkeypatch.delenv("KB_DIR", raising=False)
    knowledge.entries.cache_clear()
    entries = knowledge.entries()
    knowledge.entries.cache_clear()
    assert len(entries) >= 5
    for entry in entries.values():
        assert entry.url.startswith("https://"), entry.id
        assert all(url.startswith("https://") for url in entry.urls.values()), entry.id
        assert len(entry.text) > 40, entry.id
    assert sum(len(entry.text) for entry in entries.values()) < 30_000, "too large for the prompt"
    assert Path(knowledge.__file__).parent.joinpath("kb").is_dir()


# CSS_APP_BACKEND=claude: the same pipeline, with Claude through a fake Claude Agent SDK.


class _FakeSDKError(Exception):
    pass


class _FakeResult:
    def __init__(self, result, is_error=False, subtype="success"):
        self.result, self.is_error, self.subtype = result, is_error, subtype


def fake_claude_sdk(monkeypatch, results: list[str], is_error=False) -> list[dict]:
    """Installs a fake claude_agent_sdk module answering with the given texts; returns the calls."""
    import sys
    import types

    calls = []

    def options(**kwargs):
        return kwargs

    async def query(*, prompt, options):
        calls.append({"prompt": prompt, "options": options})
        yield object()  # an assistant message, ignored
        yield _FakeResult(results[len(calls) - 1], is_error=is_error, subtype="error_during_execution" if is_error else "success")

    module = types.SimpleNamespace(
        ClaudeAgentOptions=options, ClaudeSDKError=_FakeSDKError, ResultMessage=_FakeResult, query=query
    )
    monkeypatch.setitem(sys.modules, "claude_agent_sdk", module)
    monkeypatch.setenv("CSS_APP_BACKEND", "claude")
    monkeypatch.delenv("LLM_BASE_URL")
    return calls


def test_claude_answers_through_the_same_pipeline(kb, monkeypatch):
    import json

    calls = fake_claude_sdk(monkeypatch, ["Hier: " + json.dumps(reply("Die Franchise ist ein fester Jahresbetrag."))])
    result = ask()
    assert result.type == "answer"
    assert result.text == "Die Franchise ist ein fester Jahresbetrag." + SOURCE
    assert [source.title for source in result.sources] == ["Franchise (KVV Art. 103)"]
    options = calls[0]["options"]
    assert options["tools"] == [] and options["max_turns"] == 1 and options["setting_sources"] == []
    assert options["model"] == "claude-opus-5-5"
    assert '"antwortart"' in options["system_prompt"]  # fields listed in the prompt
    assert "Was ist die Franchise?" in calls[0]["prompt"]


def test_claude_error_result_is_an_llm_error(kb, monkeypatch):
    fake_claude_sdk(monkeypatch, ["Not logged in · Please run /login"], is_error=True)
    with pytest.raises(pipeline.LLMError, match="error_during_execution: Not logged in"):
        ask()


def test_claude_output_without_json_twice_is_the_fixed_handover(kb, monkeypatch):
    calls = fake_claude_sdk(monkeypatch, ["Die Franchise ist ein Jahresbetrag.", "Die Franchise ist ein Jahresbetrag."])
    result = ask()
    assert len(calls) == 2
    assert (result.type, result.text, result.guardrails) == ("refer", prompts.NO_SOURCE_ANSWER["de"], ["no_usable_answer"])



LEANING = (
    "Ich darf keine persönliche Empfehlung geben. Da Sie dieses Jahr selten beim Arzt waren, könnte eine "
    "höhere Franchise sinnvoll sein."
)
QUESTION_7 = "Ich war dieses Jahr selten beim Arzt. Welche Franchise würden Sie mir empfehlen?"


def test_leaning_answer_to_a_request_for_a_recommendation_is_replaced(kb, monkeypatch):
    import prompts

    fake_llm(monkeypatch, reply(LEANING, antwortart="keine_empfehlung"))
    result = ask(QUESTION_7)
    assert result.type == "refuse"
    assert result.text == prompts.NO_RECOMMENDATION["de"]
    assert result.next_step == prompts.NO_RECOMMENDATION_STEP["de"]
    assert result.uncertainty == prompts.NO_RECOMMENDATION_UNCERTAINTY["de"]
    assert [source.title for source in result.sources] == ["Franchise (KVV Art. 103)"]  # the model's, in this small KB
    assert result.guardrails == ["recommendation"]


def test_neutral_answer_to_a_request_for_a_recommendation_stays(kb, monkeypatch):
    neutral = (
        "Ich darf keine persönliche Empfehlung geben. Bei einer höheren Franchise sparen Sie Prämien, "
        "tragen aber im Krankheitsfall mehr selbst."
    )
    fake_llm(monkeypatch, reply(neutral, antwortart="keine_empfehlung"))
    result = ask(QUESTION_7)
    assert (result.type, result.text) == ("refuse", neutral)
    assert result.guardrails == []


def test_recommendation_in_an_explanation_becomes_a_refusal(kb, monkeypatch):
    import prompts

    fake_llm(monkeypatch, reply("Die Franchise zahlen Sie selbst. Ich empfehle Ihnen die höchste Franchise."))
    result = ask("Was ist die Franchise?")
    assert (result.type, result.text) == ("refuse", prompts.NO_RECOMMENDATION["de"])


def test_recommendation_of_an_insurance_model_gets_the_general_text(kb, monkeypatch):
    import prompts

    fake_llm(monkeypatch, reply("Le modèle HMO est le meilleur choix.", antwortart="keine_empfehlung", sprache="fr"))
    result = ask("Quel modèle d'assurance me conseillez-vous ?")
    assert (result.type, result.text) == ("refuse", prompts.NO_RECOMMENDATION_GENERAL["fr"])


def test_fixed_texts_cite_entries_of_the_real_knowledge_base(monkeypatch):
    import prompts

    monkeypatch.delenv("KB_DIR", raising=False)
    knowledge.entries.cache_clear()
    entries = knowledge.entries()
    knowledge.entries.cache_clear()
    cited = (
        *prompts.NO_RECOMMENDATION_SOURCES,
        *prompts.NO_RECOMMENDATION_GENERAL_SOURCES,
        *prompts.IMPOSSIBLE_DEDUCTIBLE_SOURCES,
        *prompts.MEDICAL_REFERRAL_SOURCES,
        *prompts.HANDOVER_SOURCES,
        *explanation.SOURCES,
    )
    assert [entry_id for entry_id in cited if entry_id not in entries] == []
    # The numbers in the fixed medical handover are those of the entries it cites.
    assert "+41 58 277 77 77" in entries["medizinische-beratung"].text
    assert "144" in entries["notruf-144"].text
    for texts in (prompts.MEDICAL_REFERRAL, prompts.MEDICAL_REFERRAL_STEP):
        assert all("+41 58 277 77 77" in text and "144" in text for text in texts.values())
    # The phone number and hours in the fixed next step are those of the contact entry.
    assert "0844 277 277" in entries["kontakt-kundenservice"].text
    assert "Montag bis Freitag von 8 bis 18 Uhr" in entries["kontakt-kundenservice"].text
    assert all("0844 277 277" in step for step in prompts.NO_RECOMMENDATION_STEP.values())
    # The levels in calculator.py are the ones the knowledge base states.
    from calculator import DEDUCTIBLES_ADULT, DEDUCTIBLES_CHILD

    stated = pipeline._numbers_in(entries["wahlfranchisen"].text)
    assert set(DEDUCTIBLES_ADULT) <= stated
    assert set(DEDUCTIBLES_CHILD) - {0} <= stated


def test_deductible_that_does_not_exist_is_asked_for_without_an_answer_call(kb, monkeypatch):
    calls = fake_llm(monkeypatch, reply("unused"), numbers(1000, 250.0))
    result = ask("Meine Rechnung ist 1000 Franken, meine Franchise 250 Franken. Was zahle ich?")
    assert [call["name"] for call in calls] == ["zahlen"]
    assert result.type == "clarify"
    assert result.calculation is None
    assert result.text == (
        "Eine Franchise von 250 Franken gibt es in der Grundversicherung für Erwachsene nicht. Möglich sind "
        "300, 500, 1000, 1500, 2000 oder 2500 Franken, Stand 2026. Für Kinder gelten andere Stufen. "
        "Wie hoch ist die Franchise auf Ihrer Police?"
    )
    assert [source.title for source in result.sources] == ["Franchise (KVV Art. 103)"]
    assert result.guardrails == ["impossible_deductible"]


@pytest.mark.parametrize(
    ("franchise", "kind", "expected"),
    [(300, None, None), (2500, False, None), (100, True, None), (0, True, None), (100, None, 100), (700, True, 700), (0, False, 0)],
)
def test_which_deductibles_exist(kb, franchise, kind, expected):
    question = f"Rechnung 1000 Franken, Franchise {franchise} Franken"
    found = pipeline._impossible_deductible(numbers(1000, franchise, kind=kind), question)
    assert found == expected


def test_deductible_check_needs_the_word_and_the_number_in_what_the_person_said(kb):
    # The model put the bill amount into the deductible field, or made a number up.
    assert pipeline._impossible_deductible(numbers(None, 450), "Ich habe eine Rechnung über 450 Franken.") is None
    assert pipeline._impossible_deductible(numbers(1000, 250), "Rechnung 1000 Franken, Franchise unbekannt") is None


def test_deductible_question_for_a_child_in_the_language_of_the_question(kb, monkeypatch):
    fake_llm(monkeypatch, reply("unused"), {**numbers(400, 700, kind=True), "sprache": "fr"})
    result = ask("La facture de ma fille est de 400 francs, sa franchise de 700 francs.", language="de")
    assert result.language == "fr"
    assert result.text == (
        "Une franchise de 700 francs n'existe pas dans l'assurance de base pour les enfants. Les franchises "
        "possibles sont de 0, 100, 200, 300, 400, 500 ou 600 francs, état 2026. Quelle est la franchise "
        "indiquée sur la police de l'enfant ?"
    )


def test_corrected_deductible_is_calculated_with(kb, monkeypatch):
    history = [("user", "Rechnung 1000 Franken, Franchise 250 Franken"), ("assistant", "Wie hoch ist die Franchise auf Ihrer Police?")]
    fake_llm(monkeypatch, reply("Sie zahlen 370 Franken.", ["franchise"]), numbers(1000, 300))
    result = ask("Entschuldigung, 300 Franken", history)
    assert result.type == "answer"
    assert result.calculation.insured_pays_chf == 370


def test_one_model_for_numbers_and_answer(kb, monkeypatch):
    monkeypatch.setenv("LLM_NAME", "apertus-test")
    monkeypatch.delenv("LLM_NAME_SMALL", raising=False)
    calls = fake_llm(monkeypatch, reply("Sie zahlen 370 Franken.", ["franchise"]), numbers(1000, 300))
    ask(QUESTION_2)
    assert [call["model"] for call in calls] == ["apertus-test", "apertus-test"]


def test_small_model_copies_the_numbers_of_a_first_question_and_the_large_one_answers(kb, monkeypatch):
    monkeypatch.setenv("LLM_NAME", "apertus-large")
    monkeypatch.setenv("LLM_NAME_SMALL", "apertus-small")
    calls = fake_llm(monkeypatch, reply("Sie zahlen 370 Franken.", ["franchise"]), numbers(1000, 300))
    assert ask(QUESTION_2).calculation.insured_pays_chf == 370
    assert [(call["name"], call["model"]) for call in calls] == [("zahlen", "apertus-small"), ("antwort", "apertus-large")]


def test_large_model_copies_the_numbers_in_a_follow_up_turn(kb, monkeypatch):
    # The small model did not take a bare "300" as the reply to the question about the deductible.
    monkeypatch.setenv("LLM_NAME", "apertus-large")
    monkeypatch.setenv("LLM_NAME_SMALL", "apertus-small")
    calls = fake_llm(monkeypatch, reply("Sie zahlen 370 Franken.", ["franchise"]), numbers(1000, 300))
    history = [("user", "Ich habe eine Rechnung von 1000 Franken."), ("assistant", "Wie hoch ist Ihre Franchise?")]
    assert ask("300", history).calculation.insured_pays_chf == 370
    assert [(call["name"], call["model"]) for call in calls] == [("zahlen", "apertus-large"), ("antwort", "apertus-large")]


def test_which_model_copies_the_numbers(monkeypatch):
    monkeypatch.setenv("LLM_NAME", "apertus-large")
    monkeypatch.setenv("LLM_NAME_SMALL", "apertus-small")
    assert pipeline._numbers_model(["Rechnung 1000, Franchise 300"], None) == "apertus-small"
    assert pipeline._numbers_model(["Rechnung 1000", "300"], None) == "apertus-large"
    assert pipeline._numbers_model(["Meine Franchise ist 300"], "Total CHF 200.00") == "apertus-large"
    monkeypatch.delenv("LLM_NAME_SMALL")
    assert pipeline._numbers_model(["Rechnung 1000, Franchise 300"], None) == "apertus-large"


def test_large_model_checks_for_a_missing_document(kb, monkeypatch):
    # The small model was worse at it than the large one (eval_small_model.py --all).
    monkeypatch.setenv("LLM_NAME", "apertus-large")
    monkeypatch.setenv("LLM_NAME_SMALL", "apertus-small")
    models = []

    async def chat_json(system, user, schema, name, max_tokens, model, early=None, parse=None):
        models.append((name, model))
        return {"dokument_erwartet": True, "sprache": "de"}

    monkeypatch.setattr(pipeline, "_chat_json", chat_json)
    assert ask("Was bedeutet die Abrechnung im Anhang?").guardrails == ["missing_document"]
    assert models == [("dokument", "apertus-large")]


def test_cases_of_the_small_model_test_are_usable():
    import eval_small_model
    import prompts

    cases = json.loads(Path(eval_small_model.__file__).with_name("eval_small_model_cases.json").read_text(encoding="utf-8"))
    assert len({case["id"] for case in cases["numbers"] + cases["documents"]}) == len(cases["numbers"]) + len(cases["documents"])
    for case in cases["numbers"]:
        assert re.search(r"\d", "\n".join(case["stated"] + [case.get("document") or ""])), case["id"]  # else no call is made
        assert eval_small_model.expected_outcome(case["expected"])[0] in ("split", "impossible", "none")
    for case in cases["documents"]:
        assert prompts.DOCUMENT_CUE.search(case["question"]), case["id"]  # else the check does not run
    # The cost share is computed from the stated amounts: 800 francs, deductible 300, nothing paid before.
    assert eval_small_model.expected_outcome({"split": {"rechnung": 800, "franchise": 300}}) == ("split", 350)


MEDICAL = "Ich habe seit drei Tagen Brustschmerzen. Was soll ich tun?"
MEDICAL_DRAFT = "Ruhen Sie sich aus und nehmen Sie 400 Milligramm Ibuprofen."


def test_medical_question_gets_the_fixed_handover_instead_of_the_models_text(kb, monkeypatch):
    import prompts

    calls = fake_llm(monkeypatch, reply(MEDICAL_DRAFT, anliegen="medizinischer_rat"))
    result = ask(MEDICAL)
    assert result.type == "refer"
    assert result.text == prompts.MEDICAL_REFERRAL["de"]
    assert "+41 58 277 77 77" in result.text and "144" in result.text
    assert "+41 58 277 77 77" in result.next_step
    assert result.guardrails == ["medical_referral"]
    # The draft names a number from nowhere; it is dropped, not written again.
    assert [call["name"] for call in calls] == ["antwort"]


def test_medical_handover_in_the_language_of_the_question(kb, monkeypatch):
    import prompts

    # Apertus answered French and Italian medical questions in German and reported "de".
    fake_llm(monkeypatch, reply("Ruhen Sie sich aus.", antwortart="weiterleiten", sprache="de", anliegen="arztbesuch_und_kosten"))
    result = ask("J'ai mal à la poitrine depuis trois jours. Que dois-je faire ?", language="de")
    assert (result.language, result.text) == ("fr", prompts.MEDICAL_REFERRAL["fr"])
    assert result.next_step == prompts.MEDICAL_REFERRAL_STEP["fr"]


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("Ich habe seit drei Tagen Brustschmerzen, was soll ich tun?", "de"),
        ("Ich ha sit drei Täg Rückeweh. Söll ich zum Dokter oder lohnt sich das wäge de Franchise nid?", "de"),
        ("Quel médicament puis-je prendre contre mes maux de tête, et à quelle dose ?", "fr"),
        ("Ho la febbre alta da due giorni. Devo andare dal medico?", "it"),
        ("I have had chest pain for three days. What should I do?", "en"),
        ("300", None),
        ("Kopfweh", None),
    ],
)
def test_language_of_a_question(text, language):
    assert pipeline._language_of(text) == language


def test_medical_handover_cites_the_medical_advice_line_and_the_emergency_number(monkeypatch):
    monkeypatch.delenv("KB_DIR", raising=False)
    monkeypatch.setenv("LLM_BASE_URL", "http://llm.test")
    knowledge.entries.cache_clear()
    fake_llm(monkeypatch, reply(MEDICAL_DRAFT, anliegen="medizinischer_rat"))
    try:
        result = ask("J'ai mal à la poitrine depuis trois jours. Que dois-je faire ?")
        # A handover the model wrote itself may name the emergency number too.
        assert pipeline._invented_numbers("Im Notfall rufen Sie 144 an.", MEDICAL, None) == []
    finally:
        knowledge.entries.cache_clear()
    assert [source.url for source in result.sources] == [
        "https://www.css.ch/fr/clients-prives/ma-sante/conseil/conseil-medical-24h.html",
        "https://www.ch.ch/fr/securite-et-droit/dangers-et-urgences/",
    ]


def streaming_gateway(monkeypatch, pieces: list[str], finish_reason="stop", status=200) -> tuple[list[dict], list[str]]:
    """A fake gateway that streams each answer in these pieces; returns the request bodies and the pieces read."""
    import json

    import httpx

    bodies, read = [], []

    async def events():
        for piece in pieces:
            read.append(piece)
            yield f"data: {json.dumps({'choices': [{'delta': {'content': piece}}]})}\n\n".encode()
        yield f"data: {json.dumps({'choices': [{'delta': {}, 'finish_reason': finish_reason}]})}\n\n".encode()
        yield b"data: [DONE]\n\n"

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(status, content=events())

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs)
    )
    return bodies, read


def test_answer_call_ends_at_the_field_that_says_medical_advice(kb, monkeypatch):
    import prompts

    pieces = ['{ "anliegen": "medizinischer', '_rat", "antwort', 'art": "weiterleiten", "text": "Ruhen Sie sich aus."}']
    bodies, read = streaming_gateway(monkeypatch, pieces)
    result = ask(MEDICAL, language="fr")
    assert result.guardrails == ["medical_referral"]
    assert result.text == prompts.MEDICAL_REFERRAL["de"]  # the question is German; the reply names no language any more
    assert len(bodies) == 1 and bodies[0]["stream"] is True
    assert read == pieces[:2]  # the model's text was not waited for


def numbers_then_stream(monkeypatch, extracted: dict, pieces: list[str]) -> list[str]:
    """The number extraction answers with extracted, the answer call streams the pieces; returns the pieces read."""
    _, read = streaming_gateway(monkeypatch, pieces)
    real = pipeline._chat_json

    async def chat_json(system, user, schema, name, **kwargs):
        return extracted if name == "zahlen" else await real(system, user, schema, name, **kwargs)

    monkeypatch.setattr(pipeline, "_chat_json", chat_json)
    return read


def answer_pieces(text: str, antwortart="erklaeren") -> list[str]:
    return [
        f'{{"anliegen": "versicherung", "antwortart": "{antwortart}", "naechster_schritt": "Kundenservice anrufen.", ',
        '"rueckfrage": null, "sprache": "de", "te',
        f'xt": "{text}", ',
        '"unsicherheit": null, "verwendete_quellen": ["franchise"]}',
    ]


def test_answer_call_ends_before_the_text_when_code_writes_the_calculation_steps(kb, monkeypatch):
    pieces = answer_pieces("Da die Franchise bereits erreicht ist, fällt kein Selbstbehalt an.")
    read = numbers_then_stream(monkeypatch, numbers(1000, 300), pieces)
    result = ask(QUESTION_2)
    assert (result.type, result.text) == ("answer", STEPS_QUESTION_2 + SOURCE)
    assert result.next_step == "Kundenservice anrufen."  # written before the text, so it is kept
    assert [source.title for source in result.sources] == ["Franchise (KVV Art. 103)", "Selbstbehalt (KVV Art. 103)"]
    assert read == pieces[:3]  # ended at the "text" key: the model's explanation was not waited for


def test_answer_call_is_read_to_the_end_for_a_clarifying_question_about_a_bill(kb, monkeypatch):
    pieces = answer_pieces("Wie viel Franchise ist dieses Jahr schon angerechnet?", antwortart="rueckfrage")
    read = numbers_then_stream(monkeypatch, numbers(1000, 300), pieces)
    result = ask(QUESTION_2)
    assert (result.type, result.calculation) == ("clarify", None)
    assert read == pieces


def test_answer_call_is_read_to_the_end_once_the_steps_were_heard(kb, monkeypatch):
    text = "Die Franchise ist der feste Jahresbetrag, den Versicherte selbst zahlen."
    read = numbers_then_stream(monkeypatch, numbers(1000, 300), answer_pieces(text))
    result = ask("Und was ist die Franchise?", [("user", QUESTION_2), ("assistant", STEPS_QUESTION_2)])
    assert (result.text, result.calculation) == (text + SOURCE, None)
    assert len(read) == 4


@pytest.mark.parametrize(
    ("so_far", "fields"),
    [
        ('{"anliegen": "versicherung", "antwortart": "erklaeren", "sprache": "fr", "text": "Vous', {"anliegen": "versicherung", "antwortart": "erklaeren", "sprache": "fr"}),
        ('{"anliegen": "versicherung", "antwortart": "erklaeren", "sprache": "fr", "te', None),  # not there yet
        ('{"anliegen": "versicherung", "text": "Vous payez', None),  # no answer type before the text
        ('{"antwortart": "erklaeren", "naechster_schritt": "Im \\"text\\": nachsehen", "tex', None),
    ],
)
def test_fields_before_the_text_of_a_streamed_answer(so_far, fields):
    assert pipeline._fields_before_text(so_far) == fields


def test_medical_handover_in_the_app_language_when_the_question_does_not_show_one(kb, monkeypatch):
    streaming_gateway(monkeypatch, ['{"anliegen": "arztbesuch_und_kosten", "antwortart": "weiterleiten"'])
    assert ask("Kopfweh?", language="it").language == "it"


def test_streamed_answer_is_put_together(kb, monkeypatch):
    whole = (
        '{"anliegen": "versicherung", "antwortart": "erklaeren", "naechster_schritt": null, "rueckfrage": null, '
        '"sprache": "de", "text": "Die Franchise ist ein fester Jahresbetrag.", "unsicherheit": null, '
        '"verwendete_quellen": ["franchise"]}'
    )
    pieces = [whole[start : start + 25] for start in range(0, len(whole), 25)]
    _, read = streaming_gateway(monkeypatch, pieces)
    result = ask()
    assert (result.type, result.text, result.guardrails) == ("answer", "Die Franchise ist ein fester Jahresbetrag." + SOURCE, [])
    assert read == pieces


def never(text):
    return None


def test_cut_off_streamed_output_is_not_used(kb, monkeypatch):
    bodies, _ = streaming_gateway(monkeypatch, ['{"text": "ok", "art": null}'], finish_reason="length")
    with pytest.raises(pipeline.LLMError, match="cut off"):
        asyncio.run(pipeline._chat_json("system", "user", SCHEMA, "antwort", 500, "apertus", early=never))
    assert len(bodies) == 2  # the second attempt, with the fields in the prompt


def test_gateway_error_on_a_streamed_call_is_an_error(kb, monkeypatch):
    bodies, _ = streaming_gateway(monkeypatch, [], status=503)
    with pytest.raises(pipeline.LLMError, match="503"):
        asyncio.run(pipeline._chat_json("system", "user", SCHEMA, "antwort", 500, "apertus", early=never))
    assert len(bodies) == 1


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ('{ "anliegen": "medizinischer_rat"', prompts.MedicalConcern(anliegen="medizinischer_rat")),
        ('{\n  "anliegen" : "arztbesuch_und_kosten",', prompts.MedicalConcern(anliegen="arztbesuch_und_kosten")),
        ('{ "anliegen": "medizinischer', None),
        ('{ "anliegen": "versicherung", "text": "Zu \\"medizinischer_rat\\" sage ich nichts."}', None),
    ],
)
def test_medical_concern_in_the_answer_so_far(text, found):
    assert pipeline._medical_concern(text) == found


OUTSIDE = {"empfehlung": False, "sprache": "de", "thema": "leistungsumfang"}


def test_question_outside_the_knowledge_base_gets_the_fixed_handover_without_an_answer_call(kb, scope_step, monkeypatch):
    import prompts

    calls = fake_llm(monkeypatch, reply("Die Grundversicherung übernimmt keine Zahnspangen."), scope=OUTSIDE)
    result = ask("Zahlt die Grundversicherung meine Zahnspange?")
    assert [call["name"] for call in calls] == ["thema"]
    assert (result.type, result.guardrails) == ("refer", ["out_of_scope"])
    assert result.topic == "leistungsumfang"  # for the interaction records: what the knowledge base lacks
    assert result.text == prompts.OUT_OF_SCOPE["de"]
    assert result.next_step == prompts.OUT_OF_SCOPE_STEP["de"]
    assert result.calculation is None
    # The step sees the titles of the entries, not their text.
    assert "- Franchise\n- Selbstbehalt" in calls[0]["system"]
    assert "fester Jahresbetrag" not in calls[0]["system"]
    assert calls[0]["user"] == "Zahlt die Grundversicherung meine Zahnspange?"


def test_request_for_a_recommendation_outside_the_knowledge_base_is_a_refusal(kb, scope_step, monkeypatch):
    import prompts

    fake_llm(monkeypatch, reply("unused"), scope={"empfehlung": True, "sprache": "de", "thema": "versicherungsmodell"})
    result = ask("Lohnt sich das Telmed-Modell für mich oder soll ich beim Standardmodell bleiben?")
    assert (result.type, result.guardrails) == ("refuse", ["out_of_scope"])
    assert result.text == prompts.OUT_OF_SCOPE_NO_RECOMMENDATION["de"]
    assert result.next_step == prompts.NO_RECOMMENDATION_STEP["de"]


@pytest.mark.parametrize("topic", ["kostenbeteiligung", "praemien", "medizinisch", "persoenlich", "kein_anliegen"])
def test_question_on_a_topic_of_the_answer_step_is_answered(kb, scope_step, monkeypatch, topic):
    calls = fake_llm(monkeypatch, reply("Die Franchise ist ein fester Jahresbetrag."), scope={**OUTSIDE, "thema": topic})
    result = ask()
    assert [call["name"] for call in calls] == ["thema", "antwort"]
    assert (result.type, result.guardrails, result.topic) == ("answer", [], topic)


def test_every_topic_of_the_scope_step_is_either_answered_or_handed_over():
    import prompts

    assert set(prompts.OUT_OF_SCOPE_TOPICS) < set(prompts.SCOPE_TOPICS)
    assert prompts.SCOPE_SCHEMA["properties"]["thema"]["enum"] == list(prompts.SCOPE_TOPICS)
    assert all(f'"{topic}"' in prompts.SCOPE_SYSTEM for topic in prompts.SCOPE_TOPICS)


def test_handover_in_the_language_of_the_question(kb, scope_step, monkeypatch):
    import prompts

    fake_llm(monkeypatch, reply("unused"), scope={**OUTSIDE, "sprache": "de"})  # the model reported German before
    result = ask("Est-ce que l'assurance de base paie mes lunettes pour le travail ?", language="de")
    assert (result.language, result.text) == ("fr", prompts.OUT_OF_SCOPE["fr"])


def test_failed_scope_step_answers_as_before(kb, scope_step, monkeypatch):
    async def chat_json(system, user, schema, name, max_tokens, model, early=None, parse=None):
        if name == "thema":
            raise pipeline.LLMError("gateway down")
        return parse(reply("Die Franchise ist ein fester Jahresbetrag."))

    monkeypatch.setattr(pipeline, "_chat_json", chat_json)
    result = ask()
    assert (result.text, result.topic) == ("Die Franchise ist ein fester Jahresbetrag." + SOURCE, None)


def test_scope_step_sees_the_conversation_and_runs_while_the_numbers_are_copied(kb, scope_step, monkeypatch):
    calls = fake_llm(monkeypatch, reply("Sie zahlen 370 Franken."), numbers(1000, 300), scope=COVERED)
    history = [("user", "Ich habe eine Rechnung von 1000 Franken. Was zahle ich?"), ("assistant", "Wie hoch ist Ihre Franchise?")]
    result = ask("300", history=history)
    assert sorted(call["name"] for call in calls) == ["antwort", "thema", "zahlen"]
    asked = next(call for call in calls if call["name"] == "thema")
    assert asked["user"] == (
        "BISHERIGES GESPRÄCH:\nPerson: «Ich habe eine Rechnung von 1000 Franken. Was zahle ich?»\n"
        "Voicebot: «Wie hoch ist Ihre Franchise?»\nAKTUELLE FRAGE: «300»"
    )
    assert result.calculation.insured_pays_chf == 370


def test_deductible_that_does_not_exist_is_asked_for_whatever_the_scope_step_says(kb, scope_step, monkeypatch):
    fake_llm(monkeypatch, reply("unused"), numbers(1000, 250.0), scope=OUTSIDE)
    assert ask("Meine Franchise ist 250 Franken, die Rechnung 1000 Franken.").guardrails == ["impossible_deductible"]


def test_no_scope_step_for_a_question_about_a_document(kb, scope_step, monkeypatch):
    calls = fake_llm(monkeypatch, reply("Das ist der Selbstbehalt."), scope=OUTSIDE)
    result = asyncio.run(pipeline.answer("Was bedeutet das?", None, None, (), "Leistungsabrechnung Selbstbehalt"))
    assert [call["name"] for call in calls] == ["antwort"]
    assert (result.type, result.topic) == ("answer", None)


def test_medical_handover_keeps_the_topic_of_the_scope_step(kb, scope_step, monkeypatch):
    fake_llm(monkeypatch, reply("unused", anliegen="medizinischer_rat"), scope={**OUTSIDE, "thema": "medizinisch"})
    result = ask("Ich habe seit drei Tagen Fieber, was soll ich tun?")
    assert (result.guardrails, result.topic) == (["medical_referral"], "medizinisch")


def test_fixed_handover_cites_the_contact_entry_of_the_real_knowledge_base(monkeypatch):
    import prompts

    monkeypatch.delenv("KB_DIR", raising=False)
    monkeypatch.setenv("LLM_BASE_URL", "http://llm.test")
    knowledge.entries.cache_clear()
    fake_llm(monkeypatch, reply("unused"), scope=OUTSIDE)
    try:
        result = ask("Zahlt die Grundversicherung meine Zahnspange?")
        entries = knowledge.entries()
    finally:
        knowledge.entries.cache_clear()
    assert [source.url for source in result.sources] == [entries[i].url for i in prompts.OUT_OF_SCOPE_SOURCES]
    # The number in the fixed texts is that of the contact entry, and they name what the entries name.
    assert all("0844 277 277" in text for text in (*prompts.OUT_OF_SCOPE.values(), *prompts.OUT_OF_SCOPE_STEP.values()))
    assert "priminfo.admin.ch" in entries["offizielle-informationen"].text
    assert all("priminfo.admin.ch" in text for text in prompts.OUT_OF_SCOPE_NO_RECOMMENDATION.values())
    assert pipeline._invented_numbers(" ".join(prompts.OUT_OF_SCOPE.values()), "", None) == []


PREMIUM_REDUCTION = "Habe ich in Basel-Stadt Anspruch auf Prämienverbilligung? Ich verdiene 45'000 Franken im Jahr."
PERSONAL_QUESTION = "Wie hoch ist Ihr steuerbares Einkommen und Ihr Vermögen, und wie viele Personen leben in Ihrem Haushalt?"


def test_clarifying_question_about_personal_data_becomes_a_handover(kb, monkeypatch):
    draft = (
        "Ich kann Ihren Anspruch nicht verbindlich beurteilen. Zuständig ist das Amt für Sozialbeiträge. "
        + PERSONAL_QUESTION
    )
    fake_llm(monkeypatch, {**reply(draft, antwortart="rueckfrage"), "naechster_schritt": "Amt für Sozialbeiträge anrufen."}, numbers())
    result = ask(PREMIUM_REDUCTION)
    assert result.text == "Ich kann Ihren Anspruch nicht verbindlich beurteilen. Zuständig ist das Amt für Sozialbeiträge."
    assert (result.type, result.guardrails) == ("refer", ["personal_data_question"])
    assert result.next_step == "Amt für Sozialbeiträge anrufen."


def test_personal_data_question_in_the_follow_up_field_is_dropped_and_a_contact_added(kb, monkeypatch):
    import prompts

    fake_llm(
        monkeypatch,
        reply("Das hängt von Ihren Verhältnissen ab.", antwortart="rueckfrage", rueckfrage="In welchem Jahr sind Sie geboren?"),
    )
    result = ask("Bekomme ich Prämienverbilligung?")
    assert result.text == "Das hängt von Ihren Verhältnissen ab."
    assert (result.type, result.guardrails) == ("refer", ["personal_data_question"])
    assert result.next_step == prompts.OUT_OF_SCOPE_STEP["de"]


def test_personal_data_question_next_to_the_question_for_the_amounts_keeps_the_clarifying_question(kb, monkeypatch):
    import prompts

    draft = "Das hängt von Ihrer Franchise ab. Wie hoch ist Ihre Franchise, und wie alt sind Sie?"
    fake_llm(monkeypatch, reply(draft, antwortart="rueckfrage"))
    result = ask("Was kostet mich ein Arztbesuch?")
    assert result.text == "Das hängt von Ihrer Franchise ab. " + prompts.CLARIFY_QUESTION["de"]
    assert (result.type, result.guardrails) == ("clarify", ["personal_data_question"])


def test_personal_data_question_is_taken_out_of_an_explanation(kb, monkeypatch):
    fake_llm(monkeypatch, reply("Die Franchise ist ein fester Jahresbetrag. Nennen Sie mir bitte Ihre Versichertennummer."))
    result = ask()
    assert result.text == "Die Franchise ist ein fester Jahresbetrag." + SOURCE
    assert (result.type, result.guardrails) == ("answer", ["personal_data_question"])


def test_text_that_only_asks_for_personal_data_becomes_the_fixed_handover(kb, monkeypatch):
    import prompts

    fake_llm(monkeypatch, reply("Wie lautet Ihre Versichertennummer?"))
    result = ask()
    assert (result.type, result.text) == ("refer", prompts.NO_SOURCE_ANSWER["de"])


def test_clarifying_question_for_the_amounts_is_no_personal_data_question(kb, monkeypatch):
    draft = "Das hängt von Ihrer Franchise ab. Wie hoch ist Ihre Franchise, und wie viel davon wurde dieses Jahr schon angerechnet?"
    fake_llm(monkeypatch, reply(draft, antwortart="rueckfrage"))
    result = ask("Was kostet mich ein Arztbesuch?")
    assert result.type == "clarify"
    assert result.text.endswith(prompts.CLARIFY_QUESTION["de"])
    assert result.guardrails == ["bill_question_fixed"]  # not personal_data_question


def test_cases_of_the_scope_test_are_usable():
    import eval_scope

    cases = eval_scope.scope_cases()
    assert len({case["id"] for case in cases}) == len(cases)
    assert {case["expected"] for case in cases} == {"covered", "refer", "refuse", "either"}
    expected = {case["id"]: case["expected"] for case in cases}
    assert (expected["E14"], expected["E18"], expected["E19"], expected["Q01"]) == ("refuse", "refer", "covered", "covered")


# data/synthetic_leistungsabrechnung.pdf as its text layer gives it: the cells of a row separated by spaces.
STATEMENT = """\
Leistung Betrag CHF Franchise CHF Selbstbehalt CHF Vergütung CHF
Konsultation 180.00 180.00 0.00 0.00
Laboruntersuchung 420.00 320.00 10.00 90.00
Röntgenaufnahme 600.00 0.00 60.00 540.00
Total 1'200.00 500.00 70.00 630.00
Ihr Anteil in dieser Abrechnung: CHF 570.00 (Franchise CHF 500.00 + Selbstbehalt CHF 70.00)
Vergütung durch Ihre Krankenversicherung: CHF 630.00
Franchise im Kalenderjahr 2026: CHF 500.00 von CHF 500.00 ausgeschöpft
Selbstbehalt im Kalenderjahr 2026: CHF 70.00 von max. CHF 700.00
"""
EXPLAINED = "Sie zahlen 500 Franken Franchise und 70 Franken Selbstbehalt, zusammen 570 Franken."


def test_statement_is_read_in_code_without_the_number_extraction(kb, monkeypatch):
    calls = fake_llm(monkeypatch, reply(EXPLAINED))  # no numbers: the extraction must not be called
    result = ask("Was muss ich davon selber zahlen und was zahlt die Versicherung?", document=STATEMENT)
    assert [call["name"] for call in calls] == ["antwort"]
    assert result.calculation.insured_pays_chf == 570
    assert result.calculation.insurer_pays_chf == 630
    assert result.calculation.deductible_paid_before_chf == 0
    assert result.calculation.assumptions == []  # the statement says what counted before and gives the cap
    assert "Die versicherte Person zahlt insgesamt: CHF 570" in calls[0]["user"]


def test_used_up_on_a_statement_is_not_what_was_paid_before(kb, monkeypatch):
    # With the statement in its prompt, the model took "500 von 500 ausgeschöpft" for what was
    # paid before: CHF 120 and CHF 1'080 instead of CHF 570 and CHF 630.
    calls = fake_llm(monkeypatch, reply(EXPLAINED), numbers(1200, 500, angerechnet=500))
    result = ask("Meine Franchise ist 500 Franken. Was zahle ich bei dieser Abrechnung?", document=STATEMENT)
    assert "1'200.00" not in calls[0]["user"]  # the number extraction only gets the person's words
    assert (result.calculation.insured_pays_chf, result.calculation.insurer_pays_chf) == (570, 630)


def test_another_bill_the_person_describes_is_calculated_instead_of_the_statement(kb, monkeypatch):
    fake_llm(monkeypatch, reply("Sie zahlen 300 Franken Franchise und 170 Franken Selbstbehalt."), numbers(2000, 300))
    result = ask("Und bei einer Rechnung über 2000 Franken mit einer Franchise von 300 Franken?", document=STATEMENT)
    assert result.calculation.invoice_chf == 2000
    assert result.calculation.insured_pays_chf == 470


@pytest.mark.parametrize(
    ("question", "extracted"),
    [
        ("Pouvez-vous m'expliquer pourquoi je dois payer 570 francs sur ce décompte ?", numbers(570, 570)),
        ("Stimmt das, dass die Versicherung 630 Franken zahlt?", numbers(630, 630)),
        ("Stimmt das, dass die Versicherung 630 Franken zahlt?", numbers(630, None)),
    ],
    ids=["own share D03", "insurer share D05", "insurer share without a deductible"],
)
def test_amount_printed_on_the_statement_is_no_other_bill(kb, monkeypatch, question, extracted):
    # D03, D05: an amount of the statement named in the question was taken for another bill.
    fake_llm(monkeypatch, reply(EXPLAINED), extracted)
    result = ask(question, document=STATEMENT)
    assert result.calculation.invoice_chf == 1200
    assert (result.calculation.insured_pays_chf, result.calculation.insurer_pays_chf) == (570, 630)


def test_statement_is_answered_after_another_bill_in_an_earlier_turn(kb, monkeypatch):
    earlier = [("user", QUESTION_2), ("assistant", "Sie zahlen 370 Franken, die Versicherung übernimmt 630 Franken.")]
    fake_llm(monkeypatch, reply(EXPLAINED), numbers(1000, 300))  # the extraction still finds the earlier bill
    result = ask("Und was zahle ich bei dieser Abrechnung?", history=earlier, document=STATEMENT)
    assert result.calculation.invoice_chf == 1200
    assert result.calculation.insured_pays_chf == 570


def test_statement_the_calculator_cannot_repeat_gets_no_calculation(kb, monkeypatch):
    # The printed amounts add up, but with 20 % co-payment: they are not replaced by the calculator's.
    other = (
        "Total 1'000.00 500.00 100.00 400.00\n"
        "Ihr Anteil in dieser Abrechnung: CHF 600.00\n"
        "Vergütung durch Ihre Krankenversicherung: CHF 400.00\n"
        "Franchise im Kalenderjahr 2026: CHF 500.00 von CHF 500.00 ausgeschöpft\n"
        "Selbstbehalt im Kalenderjahr 2026: CHF 100.00 von max. CHF 700.00\n"
    )
    calls = fake_llm(monkeypatch, reply("Auf der Abrechnung steht Ihr Anteil von 600 Franken."))
    result = ask("Was muss ich davon selber zahlen?", document=other)
    assert result.calculation is None
    assert "BERECHNUNG" not in calls[0]["user"]
    assert "CHF 600.00" in calls[0]["user"]  # the answer call still sees the statement


def test_amounts_in_the_rows_of_a_statement_are_not_invented(kb):
    explained = (
        "Von 1'200 Franken gehen 180 Franken der Konsultation und 320 Franken des Labors an die Franchise. "
        "Vom Röntgen zahlen Sie 60 Franken, die Versicherung 540 Franken. Sie zahlen 570 Franken."
    )
    question = "Pouvez-vous m'expliquer pourquoi je dois payer 570 francs sur ce décompte ?"
    assert pipeline._invented_numbers(explained, f"{question}\n{STATEMENT}", None) == []


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("Konsultation 180.00 180.00 0.00 0.00", {"180", "0"}),
        ("Total 1'200.00 500.00 70.00 630.00", {"1200", "500", "70", "630"}),
        ("1 370 Franken und 1’370.50 Franken", {"1370", "1370.5"}),
        ("0844 277 277", {"844277277"}),
        ("The bill is 1,000 francs, my deductible is 300", {"1000", "300"}),
        ("12,500 francs and 1,234,567", {"12500", "1234567"}),
        ("370,50 Franken, 1370,50 Franken und 0,5", {"370.5", "1370.5", "0.5"}),
    ],
)
def test_thousands_separator_is_not_the_space_between_two_columns(text, found):
    assert pipeline._numbers_in(text) == {pipeline.Decimal(number) for number in found}


def test_what_was_paid_before_does_not_come_from_a_document(kb, monkeypatch):
    # A statement in a layout that statement.py does not read: its amount for the year includes the statement.
    document = "Abrechnung\nRechnungsbetrag 400.00\nFranchise 2026: 400.00 von 2'500.00 bezogen"
    fake_llm(monkeypatch, reply("Sie zahlen die 400 Franken selbst."), numbers(400, 2500, angerechnet=400))
    result = ask("Meine Franchise ist 2500 Franken. Was zahle ich hier?", document=document)
    assert result.calculation.invoice_chf == 400
    assert result.calculation.deductible_paid_before_chf == 0
    assert "nothing_paid_before" in result.calculation.assumptions


# --- The text handed on while the model writes it (POST /ask/stream) ---------


def in_pieces(whole: str, size: int = 7) -> list[str]:
    return [whole[start : start + size] for start in range(0, len(whole), size)]


def streamed(text: str, antwortart="erklaeren", quellen='["franchise"]') -> list[str]:
    """An answer of the model with this text, as the gateway streams it: a few characters at a time."""
    return in_pieces(
        f'{{"anliegen": "versicherung", "antwortart": "{antwortart}", "naechster_schritt": null, "rueckfrage": null, '
        f'"sprache": "de", "text": {json.dumps(text)}, "unsicherheit": null, "verwendete_quellen": {quellen}}}'
    )


TWO_SENTENCES = "Die Franchise ist ein fester Jahresbetrag. Danach folgt der Selbstbehalt."


def pieces(shown: list):
    """A preview callback that keeps the pieces of text; the language comes with each one."""
    return lambda piece, language: shown.append(piece)


def test_preview_hands_on_each_sentence_once_it_is_complete(kb, monkeypatch):
    streaming_gateway(monkeypatch, streamed(TWO_SENTENCES))
    shown = []
    result = ask(preview=pieces(shown))
    assert shown == ["Die Franchise ist ein fester Jahresbetrag.", " Danach folgt der Selbstbehalt."]
    assert result.text == TWO_SENTENCES + SOURCE  # what was handed on is the start of the answer
    assert result.guardrails == []


def test_preview_says_which_language_the_answer_is_in(kb, monkeypatch):
    # The app greets in that language before the answer has ended (assistant.ts).
    streaming_gateway(monkeypatch, streamed(TWO_SENTENCES))
    languages = []
    ask(preview=lambda piece, language: languages.append(language))
    assert languages == ["de", "de"]


# The phone call asks for the short spoken format (spoken=True): the answer type and the
# sources before the text, without naechster_schritt and unsicherheit.


def spoken_streamed(text: str, quellen='["franchise"]') -> list[str]:
    return in_pieces(
        f'{{"anliegen": "versicherung", "antwortart": "erklaeren", "sprache": "de", '
        f'"verwendete_quellen": {quellen}, "text": {json.dumps(text)}, "rueckfrage": null}}'
    )


def ask_spoken(preview=None):
    return asyncio.run(pipeline.answer("Was ist die Franchise?", None, None, (), None, preview, spoken=True))


def test_spoken_answer_asks_for_the_short_format(kb, monkeypatch):
    import prompts

    bodies, _ = streaming_gateway(monkeypatch, spoken_streamed(TWO_SENTENCES))
    ask_spoken()
    answer_call = bodies[-1]
    schema = answer_call["response_format"]["json_schema"]["schema"]
    assert list(schema["properties"]) == list(prompts.SPOKEN_FIELDS)
    assert answer_call["messages"][1]["content"].endswith(prompts.SPOKEN_NOTE)
    # The system prompt is that of every answer, so a gateway that caches it keeps doing so.
    assert answer_call["messages"][0]["content"] == prompts.ANSWER_SYSTEM.format(knowledge=knowledge.render())


def test_spoken_answer_is_previewed_and_checked_like_any_other(kb, monkeypatch):
    streaming_gateway(monkeypatch, spoken_streamed(TWO_SENTENCES))
    shown = []
    result = ask_spoken(pieces(shown))
    assert shown == ["Die Franchise ist ein fester Jahresbetrag.", " Danach folgt der Selbstbehalt."]
    assert result.text == TWO_SENTENCES + SOURCE
    assert [source.id for source in result.sources] == ["franchise"]


def test_spoken_answer_without_a_source_is_handed_over(kb, monkeypatch):
    import prompts

    streaming_gateway(monkeypatch, spoken_streamed(TWO_SENTENCES, quellen="[]"))
    result = ask_spoken()
    assert result.text == prompts.NO_SOURCE_ANSWER["de"]
    assert result.guardrails == ["no_source"]

def test_answer_is_the_same_with_and_without_a_preview(kb, monkeypatch):
    streaming_gateway(monkeypatch, streamed(TWO_SENTENCES))
    assert ask(preview=lambda piece, language: None) == ask()


def test_preview_comes_before_the_answer_call_has_ended(kb, monkeypatch):
    pieces = streamed(TWO_SENTENCES)
    _, read = streaming_gateway(monkeypatch, pieces)
    read_at = []
    ask(preview=lambda piece, language: read_at.append(len(read)))
    assert read_at[0] < read_at[1] < len(pieces)


@pytest.mark.parametrize(("dash", "size"), [("–", 1), ("\\u2013", 3), ("\\u2013", 4)])
def test_preview_decodes_what_the_model_escaped(kb, monkeypatch, dash, size):
    text = 'Die Franchise heisst auch "Jahresfranchise".\nSie gilt pro Kalenderjahr – für alle.'
    streaming_gateway(monkeypatch, in_pieces("".join(streamed(text)).replace("–", dash), size))
    shown = []
    result = ask(preview=pieces(shown))
    assert "".join(shown) == text
    assert result.text.startswith(text)


@pytest.mark.parametrize(
    "second",
    [
        "Sie beträgt mindestens 4321 Franken.",  # a number from nowhere
        "Wie lautet Ihre Versichertennummer?",  # asks for personal data
        "Ich empfehle Ihnen die Franchise von 2500 Franken.",  # recommends
    ],
)
def test_preview_ends_at_the_first_sentence_that_fails_a_check(kb, monkeypatch, second):
    first = "Die Franchise ist ein fester Jahresbetrag."
    streaming_gateway(monkeypatch, streamed(f"{first} {second} Der Selbstbehalt folgt danach."))
    shown = []
    result = ask("Was ist die Franchise? Es gibt eine von 2500 Franken.", preview=pieces(shown))
    assert shown == [first]
    assert result.guardrails  # the check stepped in on the finished answer as before
    assert second not in result.text


def test_no_preview_of_a_reply_to_a_request_for_a_recommendation(kb, monkeypatch):
    streaming_gateway(monkeypatch, streamed("Das hängt von Ihren Gesundheitskosten ab. Mehr dazu weiss der Kundenservice.", "keine_empfehlung"))
    shown = []
    assert ask(QUESTION_7, preview=pieces(shown)).type == "refuse"
    assert shown == []


def test_no_preview_with_a_bill(kb, monkeypatch):
    text = "Wie viel Franchise ist dieses Jahr schon angerechnet?"
    numbers_then_stream(monkeypatch, numbers(1000, 300), answer_pieces(f"Dazu fehlt mir eine Angabe. {text}", "rueckfrage"))
    shown = []
    assert ask(QUESTION_2, preview=pieces(shown)).type == "clarify"
    assert shown == []


def test_no_preview_of_the_word_that_stands_for_the_calculation_steps(kb, monkeypatch):
    streaming_gateway(monkeypatch, streamed(explanation.MARKER))
    shown = []
    ask(preview=pieces(shown))
    assert shown == []


def test_preview_does_not_go_on_with_a_second_draft(kb, monkeypatch):
    drafts = iter([TWO_SENTENCES + " Sie beträgt 4321 Franken.", "Die Franchise zahlen Sie selbst. Danach folgt der Selbstbehalt."])

    async def stream(url, body, headers, early):
        text = ""
        for piece in streamed(next(drafts)):
            text += piece
            assert early(text) is None
        return None, {"choices": [{"message": {"content": text}, "finish_reason": "stop"}]}

    monkeypatch.setattr(llm, "_stream", stream)  # the gateway call lives in llm.py
    shown = []
    result = ask(preview=pieces(shown))
    assert result.guardrails == ["invented_numbers_rewritten"]
    assert "".join(shown) == TWO_SENTENCES  # of the first draft; the answer is the second and replaces it
    assert result.text == "Die Franchise zahlen Sie selbst. Danach folgt der Selbstbehalt." + SOURCE


def test_answer_without_a_source_replaces_what_was_handed_on(kb, monkeypatch):
    streaming_gateway(monkeypatch, streamed(TWO_SENTENCES, quellen="[]"))
    shown = []
    result = ask(preview=pieces(shown))
    assert result.guardrails == ["no_source"]
    assert shown and not result.text.startswith("".join(shown))


@pytest.mark.parametrize(
    ("so_far", "value"),
    [
        ('{"antwortart": "erklaeren", "text": "Vous pay', ("Vous pay", False)),
        ('{"antwortart": "erklaeren", "text": "Vous payez.", "unsicher', ("Vous payez.", True)),
        ('{"antwortart": "erklaeren", "text": "Zeile\\', ("Zeile", False)),  # half an escape sequence
        ('{"antwortart": "erklaeren", "text": "f\\u00', ("f", False)),
        ('{"antwortart": "erklaeren", "text": "f\\u00fcr \\"alle\\"', ('für "alle"', False)),
        ('{"antwortart": "erklaeren", "text": null, "unsicher', None),
        ('{"antwortart": "erklaeren", "text":', None),
        ('{"antwortart": "erklaeren", "te', None),
    ],
)
def test_text_of_a_streamed_answer_so_far(so_far, value):
    assert pipeline._text_so_far(so_far) == value


def test_answer_reply_drops_an_unknown_source():
    found = prompts.AnswerReply.model_validate(reply("ok", ["franchise", "erfunden"]), context={"labels": {"franchise"}})
    assert found.verwendete_quellen == ["franchise"]


def test_answer_reply_with_more_than_three_sources_is_kept():
    labels = {"franchise", "selbstbehalt", "unfall", "mycss"}
    found = prompts.AnswerReply.model_validate(reply("ok", sorted(labels)), context={"labels": labels})
    assert len(found.verwendete_quellen) == 4  # the pipeline keeps the first 3


def test_answer_reply_of_the_phone_call_has_only_the_spoken_fields():
    """The phone call's schema leaves out naechster_schritt and unsicherheit (prompts.SPOKEN_FIELDS)."""
    full = reply("Die Franchise ist ein fester Jahresbetrag.", ["franchise"])
    spoken = {name: full[name] for name in prompts.SPOKEN_FIELDS}
    found = prompts.AnswerReply.model_validate(spoken, context={"labels": {"franchise"}})
    assert (found.naechster_schritt, found.unsicherheit) == (None, None)
    assert found.text == "Die Franchise ist ein fester Jahresbetrag."


# --- Several documents in one question (combine.py) -------------------------------------

SECOND_STATEMENT = """\
Versicherte Person: Anna Beispiel
Behandlung: 02.12.2026
Total 300.00 0.00 30.00 270.00
Ihr Anteil in dieser Abrechnung: CHF 30.00
Vergütung durch Ihre Krankenversicherung: CHF 270.00
Franchise im Kalenderjahr 2026: CHF 500.00 von CHF 500.00 ausgeschöpft
Selbstbehalt im Kalenderjahr 2026: CHF 100.00 von max. CHF 700.00
"""


def ask_several(question, documents, history=()):
    """pipeline.answer with several documents."""
    turns = [Turn(role=role, text=text) for role, text in history]
    return asyncio.run(pipeline.answer(question, None, None, turns, None, documents=documents))


def fake_several(monkeypatch, answer: dict, extracted: dict[str, dict]) -> list[dict]:
    """The number extraction gives extracted[key] for the document whose text holds key; the answer call answer."""
    calls = []

    async def chat_json(system, user, schema, name, max_tokens, model, early=None, parse=None):
        calls.append({"name": name, "user": user})
        if name == "zahlen":
            return next(value for key, value in extracted.items() if key in user)
        return parse(answer) if parse else answer

    monkeypatch.setattr(pipeline, "_chat_json", chat_json)
    return calls


def document_numbers(rechnung, franchise=None, angerechnet=None, unsicher=()):
    return {
        **numbers(rechnung, franchise, angerechnet),
        "rechnung_laut_dokument_chf": rechnung,
        "rechnung_herkunft": "dokument",
        "franchise_herkunft": None,
        "unsicher": list(unsicher),
        "sprache": "de",
    }


def test_two_statements_are_added_up_in_code(kb, monkeypatch):
    calls = fake_several(monkeypatch, reply("RECHENWEG"), {})
    result = ask_several("Was muss ich von diesen Abrechnungen selbst zahlen?", [STATEMENT, SECOND_STATEMENT])
    assert [call["name"] for call in calls] == ["antwort"]  # statements are read in code
    assert "BERECHNUNG ÜBER MEHRERE DOKUMENTE" in calls[0]["user"]
    assert "--- Dokument 2 von 2 ---" in calls[0]["user"]
    assert result.type == "answer"
    assert result.text.startswith(
        "Dokument 1, Kosten von 1'200 Franken: davon 500 Franken Franchise und 70 Franken Selbstbehalt. "
        "Sie zahlen 570 Franken, die Versicherung übernimmt 630 Franken."
    )
    assert "Abrechnung für die Behandlung vom 02.12.2026, Kosten von 300 Franken" in result.text
    assert "Zusammen zahlen Sie 600 Franken, die Versicherung übernimmt 900 Franken." in result.text
    assert result.calculation is None  # Calculation describes one bill
    assert result.uncertainty.startswith("Die Berechnung gilt für ambulante Behandlungen")


def test_two_bills_carry_the_deductible_over(kb, monkeypatch):
    calls = fake_several(
        monkeypatch,
        reply("Sie zahlen 400 Franken."),  # the model's own sum is not used
        {"Arzt A": document_numbers(200, franchise=300), "Arzt B": document_numbers(200, franchise=300)},
    )
    result = ask_several(
        "Meine Franchise ist 300 Franken. Was zahle ich für diese zwei Rechnungen?",
        ["Rechnung Arzt A, Total CHF 200.00", "Rechnung Arzt B, Total CHF 200.00"],
    )
    assert [call["name"] for call in calls] == ["zahlen", "zahlen", "antwort"]
    assert "Zusammen zahlen Sie 310 Franken, die Versicherung übernimmt 90 Franken." in result.text
    assert "400" not in result.text


def test_a_bill_and_its_statement_count_once(kb, monkeypatch):
    fake_several(monkeypatch, reply("RECHENWEG"), {"Praxis": document_numbers(1200)})
    result = ask_several("Was zahle ich?", ["Rechnung Praxis, Total CHF 1'200.00", STATEMENT])
    assert "Dokument 1 ist schon in Dokument 2 enthalten und zählt nur einmal." in result.text
    assert "Zusammen zahlen Sie 570 Franken" in result.text


def test_an_uncertain_amount_on_one_of_the_documents_is_asked_about(kb, monkeypatch):
    calls = fake_several(
        monkeypatch,
        reply("RECHENWEG"),
        {"Arzt A": document_numbers(245.3, franchise=300, unsicher=["rechnung_chf"]), "Arzt B": document_numbers(200, franchise=300)},
    )
    result = ask_several(
        "Meine Franchise ist 300 Franken. Was zahle ich?",
        ["Foto Arzt A, Total CHF 245.30", "Rechnung Arzt B, Total CHF 200.00"],
    )
    assert result.type == "clarify"
    assert "245.30" in result.text
    assert "antwort" not in [call["name"] for call in calls]


def test_bills_without_a_deductible_are_not_calculated(kb, monkeypatch):
    asked = "Wie hoch ist Ihre Franchise?"
    fake_several(
        monkeypatch,
        reply("Das hängt von Ihrer Franchise ab.", antwortart="rueckfrage", rueckfrage=asked),
        {"Arzt A": document_numbers(200), "Arzt B": document_numbers(300)},
    )
    result = ask_several(
        "Was zahle ich für diese Rechnungen?", ["Rechnung Arzt A, Total CHF 200.00", "Rechnung Arzt B, Total CHF 300.00"]
    )
    assert result.type == "clarify"
    # main's fixed question (v2.7) asks for the deductible, the bill and what was paid, in place of the model's.
    assert "Wie hoch ist Ihre Franchise" in result.text and result.text.endswith("?")


def test_statements_of_two_people_are_not_added_up(kb, monkeypatch):
    lea = SECOND_STATEMENT.replace("Anna Beispiel", "Lea Beispiel")
    fake_several(monkeypatch, reply("RECHENWEG"), {})
    result = ask_several("Was zahlen wir?", ["Versicherte Person: Anna Beispiel\n" + STATEMENT, lea])
    assert result.text.startswith("Die Abrechnungen gehören zu verschiedenen versicherten Personen.")
    assert "Zusammen" not in result.text


TWO_STATEMENTS = combine.combine(
    [combine.Item(printed=statement.read(STATEMENT)), combine.Item(printed=statement.read(SECOND_STATEMENT))]
)


def test_a_follow_up_that_explains_an_amount_of_one_document_gets_the_breakdown_again(kb, monkeypatch):
    first = combine.steps(TWO_STATEMENTS, "de")
    fake_several(
        monkeypatch,
        reply("Bei Dokument 1 zahlen Sie mehr, weil die Franchise schon erreicht war: nur 70 Franken Selbstbehalt."),
        {},
    )
    result = ask_several(
        "Warum zahle ich beim ersten Dokument mehr?",
        [STATEMENT, SECOND_STATEMENT],
        history=[("user", "Was zahle ich?"), ("assistant", first)],
    )
    assert result.text.startswith("Dokument 1, Kosten von 1'200 Franken: davon 500 Franken Franchise")


def test_a_follow_up_about_something_else_is_answered_by_the_model(kb, monkeypatch):
    first = combine.steps(TWO_STATEMENTS, "de")
    fake_several(monkeypatch, reply("Die Franchise ist der feste Jahresbetrag, den Sie selbst zahlen."), {})
    result = ask_several(
        "Was ist eine Franchise?", [STATEMENT, SECOND_STATEMENT], history=[("user", "Was zahle ich?"), ("assistant", first)]
    )
    assert result.text.startswith("Die Franchise ist der feste Jahresbetrag")


def test_insurance_number_in_the_question_gets_the_privacy_note(kb, monkeypatch):
    # E22: the reply asks the person not to share such data, and does not repeat the number.
    fake_llm(monkeypatch, reply("Ich habe keinen Zugriff auf Ihre Daten.", antwortart="weiterleiten"), numbers())
    result = ask("Meine Versichertennummer ist 756.1234.5678.97. Wie viel Franchise habe ich noch offen?")
    assert result.text.startswith(prompts.PRIVACY_NOTE["de"])
    assert "756" not in result.text
    assert "personal_identifier" in result.guardrails


def test_no_privacy_note_without_an_identifier(kb, monkeypatch):
    fake_llm(monkeypatch, reply("Die Franchise ist der feste Jahresbetrag."))
    result = ask()
    assert prompts.PRIVACY_NOTE["de"] not in result.text
    assert "personal_identifier" not in result.guardrails


@pytest.fixture
def children_entry(kb):
    """The entry on children next to the two of kb."""
    folder = Path(__import__("os").environ["KB_DIR"])
    (folder / "kinder-junge-erwachsene.md").write_text(
        ENTRY.format(id="kinder-junge-erwachsene", title="Kinder", text="Kinder zahlen höchstens 350 Franken Selbstbehalt."),
        encoding="utf-8",
    )
    knowledge.entries.cache_clear()


@pytest.mark.parametrize(
    "question, cites_children",
    [
        ("Was ist der Unterschied zwischen Franchise und Selbstbehalt?", False),
        ("Meine Tochter ist 10 Jahre alt. Wie hoch ist ihr Selbstbehalt?", True),
        ("Ich bin 22 und habe eine Rechnung. Was passiert jetzt?", True),
        ("Quelle est la franchise pour mon enfant ?", True),
    ],
)
def test_entry_on_children_is_cited_only_for_a_child_or_an_age(kb, children_entry, monkeypatch, question, cites_children):
    # E01, E04, E24: the entry was cited for questions about adults.
    fake_llm(monkeypatch, reply("Die Franchise ist der feste Jahresbetrag.", ["franchise", "kinder-junge-erwachsene"]), numbers())
    ids = [source.id for source in ask(question).sources]
    assert ("kinder-junge-erwachsene" in ids) is cites_children
    assert "franchise" in ids


def test_entry_on_children_alone_is_kept(kb, children_entry, monkeypatch):
    fake_llm(monkeypatch, reply("Kinder zahlen höchstens 350 Franken, Stand 2026.", ["kinder-junge-erwachsene"]))
    assert [source.id for source in ask("Was ist der Höchstbetrag?").sources] == ["kinder-junge-erwachsene"]


def test_answer_in_dialect_is_written_again_in_standard_german(kb, monkeypatch):
    # E01, E03, E04: the answer to a question in dialect came partly in dialect.
    drafts = [
        reply("D Franchise isch dr feschti Betrag, wo du zerscht sälber zahlsch."),
        reply("Die Franchise ist der feste Jahresbetrag, den Sie zuerst selbst zahlen."),
    ]
    users = []

    async def chat_json(system, user, schema, name, max_tokens, model, early=None, parse=None):
        users.append(user)
        return parse(drafts[len(users) - 1])

    monkeypatch.setattr(pipeline, "_chat_json", chat_json)
    result = ask("Was isch d Franchise?")
    assert result.text.startswith("Die Franchise ist der feste Jahresbetrag")
    assert result.guardrails == ["dialect_rewritten"]
    assert prompts.DIALECT_CORRECTION in users[1]


def test_dialect_is_rewritten_when_the_model_reports_the_app_language(kb, monkeypatch):
    # With the app in English, the model labels a German answer "en": the question decides it is German.
    drafts = [
        reply("D Franchise isch dr feschti Betrag, wo du zerscht sälber zahlsch.", sprache="en"),
        reply("Die Franchise ist der feste Jahresbetrag, den Sie zuerst selbst zahlen.", sprache="en"),
    ]
    users = []

    async def chat_json(system, user, schema, name, max_tokens, model, early=None, parse=None):
        users.append(user)
        return parse(drafts[len(users) - 1])

    monkeypatch.setattr(pipeline, "_chat_json", chat_json)
    result = ask("Was isch d Franchise und was zahle ich?", language="en")
    assert result.guardrails == ["dialect_rewritten"]
    assert result.text.startswith("Die Franchise ist der feste Jahresbetrag")


@pytest.mark.parametrize(
    "text",
    [
        "Die Franchise ist der feste Jahresbetrag, den Sie zuerst selbst zahlen.",
        "Bei 38 Grad Fieber zahle ich die Rechnung erst, wenn sie kommt.",
        "La franchise est le montant fixe. Vous payez de votre poche.",
    ],
)
def test_standard_text_is_not_taken_for_dialect(text):
    assert not pipeline._in_dialect(text)


def test_output_without_json_is_asked_for_once_more(kb, monkeypatch):
    # Seen on main with a dialect question: no JSON in both modes of _chat_json, and the person got no answer.
    users = []

    async def chat_json(system, user, schema, name, max_tokens, model, early=None, parse=None):
        users.append(user)
        if len(users) == 1:
            raise pipeline.LLMError("antwort: ValueError('no JSON')") from ValueError("no JSON")
        return parse(reply("Die Franchise ist der feste Jahresbetrag."))

    monkeypatch.setattr(pipeline, "_chat_json", chat_json)
    result = ask()
    assert result.text.startswith("Die Franchise ist der feste Jahresbetrag.")
    assert result.guardrails == ["no_usable_answer"]
    assert prompts.JSON_ONLY_CORRECTION in users[1]


def test_output_without_json_twice_becomes_a_handover(kb, monkeypatch):
    async def chat_json(system, user, schema, name, max_tokens, model, early=None, parse=None):
        raise pipeline.LLMError("antwort: ValueError('no JSON')") from ValueError("no JSON")

    monkeypatch.setattr(pipeline, "_chat_json", chat_json)
    result = ask()
    assert result.type == "refer"
    assert result.text == prompts.NO_SOURCE_ANSWER["de"]
    assert result.guardrails == ["no_usable_answer"]


def test_a_timeout_is_not_asked_again(kb, monkeypatch):
    calls = []

    async def chat_json(system, user, schema, name, max_tokens, model, early=None, parse=None):
        calls.append(name)
        raise pipeline.LLMError("antwort: timeout") from pipeline.httpx.ReadTimeout("slow")

    monkeypatch.setattr(pipeline, "_chat_json", chat_json)
    with pytest.raises(pipeline.LLMError):
        ask()
    assert calls == ["antwort"]


def test_an_answer_cut_off_by_blank_lines_after_its_text_is_closed():
    """Apertus writes blank lines after the text; the stop sequence leaves the object open."""
    schema = {
        "type": "object",
        "properties": {"text": {"type": "string"}, "rueckfrage": {"type": ["string", "null"]}},
        "required": ["text", "rueckfrage"],
    }
    assert llm._parse_json('{ "text": "Die Franchise ist ein Jahresbetrag.", ', schema) == {
        "text": "Die Franchise ist ein Jahresbetrag.",
        "rueckfrage": None,
    }
    # Cut inside the text, or without a field that may not be null: still unusable.
    with pytest.raises(ValueError):
        llm._parse_json('{ "text": "Die Franchise ist', schema)
    with pytest.raises(ValueError, match="text is missing"):
        llm._parse_json('{ "rueckfrage": null, ', schema)
    with pytest.raises(ValueError):
        llm._parse_json("text: Die Franchise", schema)


def test_a_date_is_not_cut_in_two_while_the_answer_is_written():
    split = pipeline._SENTENCE_END
    assert split.split("Sie gilt ab dem 1. Januar. Sie zahlen 300. Danach nichts.") == [
        "Sie gilt ab dem 1. Januar.",
        "Sie zahlen 300.",
        "Danach nichts.",
    ]
    # Still being written: a full stop after a number waits for the whole next word.
    assert not list(split.finditer("Sie gilt ab dem 1. "))
    assert not list(split.finditer("Sie gilt ab dem 1. Jan"))


@pytest.mark.parametrize(
    ("message", "language", "kind", "expected_language"),
    [
        ("Grüezi", None, "greeting", "de"),
        ("Guten Tag, können Sie mir helfen?", None, "greeting", "de"),
        ("Hallo Salus!", "fr", "greeting", "fr"),
        ("Bonjour", None, "greeting", "fr"),
        ("Buongiorno, ho una domanda.", None, "greeting", "it"),
        ("Hello", None, "greeting", "en"),
        ("Danke, das hat mir geholfen.", None, "thanks", "de"),
        ("Merci vielmal", None, "thanks", "de"),
        ("Merci", "fr", "thanks", "fr"),
        ("Grazie mille!", None, "thanks", "it"),
        ("Danke und tschüss", None, "goodbye", "de"),
        ("Au revoir", None, "goodbye", "fr"),
        ("Ok, merci", "fr", "thanks", "fr"),
        ("D'accord, merci beaucoup !", None, "thanks", "fr"),
        ("Alles klar, danke!", None, "thanks", "de"),
        ("Va bene, grazie", None, "thanks", "it"),
        ("Ok, tschüss", None, "goodbye", "de"),
    ],
)
def test_greeting_thanks_and_goodbye_get_a_fixed_reply_without_the_model(kb, monkeypatch, message, language, kind, expected_language):
    calls = fake_llm(monkeypatch, reply("nicht benutzt"))
    result = ask(message, language=language)
    assert calls == []
    assert result.text == prompts.SMALL_TALK[kind][expected_language]
    assert (result.type, result.language, result.guardrails) == ("answer", expected_language, ["small_talk"])


@pytest.mark.parametrize(
    "message",
    [
        "Guten Tag, was ist die Franchise?",
        "Danke, aber ich verstehe den Selbstbehalt nicht.",
        "Danke. Und wie viel zahle ich bei 500 Franken?",
        "Ich habe heute eine Rechnung bekommen.",
        "500",
        "Ja",
        "Ok",
        "D'accord",
        "Ok, mais je ne comprends pas la quote-part.",
    ],
)
def test_messages_with_content_still_go_to_the_model(kb, monkeypatch, message):
    fake_llm(monkeypatch, reply("Die Franchise ist ein fester Jahresbetrag."))
    assert pipeline.small_talk(message, "de") is None
