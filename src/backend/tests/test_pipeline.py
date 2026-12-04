"""Answer pipeline with a fake Apertus, and the knowledge base files. Run from src/backend: uv run pytest"""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path

import pytest

import knowledge
import pipeline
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

    async def chat_json(system, user, schema, name, max_tokens, model, early=None):
        if name == "thema" and scope is None:
            return COVERED
        calls.append({"system": system, "user": user, "schema": schema, "name": name, "model": model})
        if name == "thema":
            return scope
        if name == "zahlen":
            assert numbers is not None, "number extraction called unexpectedly"
            return numbers
        return reply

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


def reply(text, quellen=("Q1",), antwortart="erklaeren", sprache="de", rueckfrage=None, anliegen="versicherung"):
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


def ask(question="Was ist die Franchise?", history=(), language=None):
    turns = [Turn(role=role, text=text) for role, text in history]
    return asyncio.run(pipeline.answer(question, language, None, turns))


QUESTION_2 = "Meine Franchise beträgt 300 Franken und ich bekomme eine Arztrechnung über 1’000 Franken."


def test_question_2_uses_the_calculator_not_the_model(kb, monkeypatch):
    calls = fake_llm(
        monkeypatch,
        reply("Zuerst 300 Franken Franchise, dann 70 Franken Selbstbehalt, total 370 Franken.", ["Q1", "Q2"]),
        numbers(1000, 300, angerechnet=0),
    )
    result = ask(QUESTION_2)
    assert [call["name"] for call in calls] == ["zahlen", "antwort"]
    assert result.type == "answer"
    assert result.calculation.insured_pays_chf == 370
    assert result.calculation.insurer_pays_chf == 630
    assert result.calculation.assumptions == ["nothing_paid_before", "adult"]
    assert "Die versicherte Person zahlt insgesamt: CHF 370" in calls[1]["user"]
    assert result.text.endswith("370 Franken.")  # the model named the total, nothing appended
    assert result.guardrails == []


def test_total_is_appended_when_the_model_leaves_it_out(kb, monkeypatch):
    fake_llm(monkeypatch, reply("Zuerst zahlen Sie die Franchise."), numbers(1000, 300))
    result = ask(QUESTION_2)
    assert result.text.endswith("Gemäss Berechnung zahlen Sie CHF 370, die Versicherung übernimmt CHF 630.")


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


def test_sources_come_from_the_knowledge_base_in_the_question_language(kb, monkeypatch):
    fake_llm(monkeypatch, reply("La quote-part…", ["Q2", "Q2", "Q9"], sprache="fr"))
    result = ask()
    assert [source.url for source in result.sources] == ["https://example.org/fr/selbstbehalt"]
    assert result.sources[0].title == "Selbstbehalt (KVV Art. 103)"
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
        return next(drafts)

    monkeypatch.setattr(pipeline, "_chat_json", chat_json)
    result = ask()
    assert result.text == "Zuerst zahlen Sie die Franchise."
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
        reply("Das hängt von Ihrer Franchise ab.", antwortart="rueckfrage", rueckfrage="Wie hoch ist Ihre Franchise?"),
    )
    assert ask().text == "Das hängt von Ihrer Franchise ab. Wie hoch ist Ihre Franchise?"


def test_clarifying_question_is_added_when_the_model_gives_none(kb, monkeypatch):
    fake_llm(monkeypatch, reply("Cela dépend de votre franchise.", antwortart="rueckfrage", sprache="fr"))
    assert ask().text.endswith("combien avez-vous déjà payé vous-même cette année ?")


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
    assert ask().text == "Der Selbstbehalt ist auf 700 Franken begrenzt. Diese Beträge gelten für das Jahr 2026."


def test_fields_as_text_for_both_schemas(kb):
    from prompts import NUMBERS_SCHEMA, answer_schema

    assert '"rechnung_chf" (Zahl oder null)' in pipeline._fields_as_text(NUMBERS_SCHEMA)
    assert '"kind" (true oder false oder null)' in pipeline._fields_as_text(NUMBERS_SCHEMA)
    answer_fields = pipeline._fields_as_text(answer_schema(["Q1", "Q2"]))
    assert '"antwortart" (einer von: erklaeren, rueckfrage, keine_empfehlung, weiterleiten)' in answer_fields
    assert '"verwendete_quellen" (Liste aus: Q1, Q2)' in answer_fields
    assert '"rueckfrage" (Text oder null)' in answer_fields


def test_prompt_and_schema_use_the_knowledge_base(kb, monkeypatch):
    calls = fake_llm(monkeypatch, reply("Keine Empfehlung.", antwortart="keine_empfehlung"))
    ask()
    schema = calls[0]["schema"]["properties"]
    assert schema["verwendete_quellen"]["items"]["enum"] == ["Q1", "Q2"]
    assert schema["antwortart"]["enum"] == ["erklaeren", "rueckfrage", "keine_empfehlung", "weiterleiten"]
    assert schema["anliegen"]["enum"] == ["medizinischer_rat", "arztbesuch_und_kosten", "versicherung"]
    assert "[Q1] Franchise (Quelle: KVV Art. 103, Stand 2026)" in calls[0]["system"]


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
    assert bodies[0]["stop"] == ["\n\n", "\n \n"]
    assert "response_format" not in bodies[1]
    assert bodies[1]["messages"][0]["content"].endswith(
        'mit genau diesen Feldern: "text" (Text); "art" (einer von: a, b, None).'
    )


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
    assert result.text == "Die Franchise ist ein fester Jahresbetrag."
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


def test_claude_output_without_json_is_an_llm_error(kb, monkeypatch):
    fake_claude_sdk(monkeypatch, ["Die Franchise ist ein Jahresbetrag."])
    with pytest.raises(pipeline.LLMError, match="unusable Claude output"):
        ask()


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


def test_explanation_of_a_bill_is_not_taken_for_a_recommendation(kb, monkeypatch):
    text = "Da Ihre Franchise von 300 Franken noch offen ist, zahlen Sie zuerst 300 Franken und dann 70 Franken, total 370 Franken."
    fake_llm(monkeypatch, reply(text, ["Q1", "Q2"]), numbers(1000, 300))
    result = ask(QUESTION_2)
    assert (result.type, result.text) == ("answer", text)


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
    fake_llm(monkeypatch, reply("Sie zahlen 370 Franken.", ["Q1"]), numbers(1000, 300))
    result = ask("Entschuldigung, 300 Franken", history)
    assert result.type == "answer"
    assert result.calculation.insured_pays_chf == 370


def test_one_model_for_numbers_and_answer(kb, monkeypatch):
    monkeypatch.setenv("LLM_NAME", "apertus-test")
    monkeypatch.delenv("LLM_NAME_SMALL", raising=False)
    calls = fake_llm(monkeypatch, reply("Sie zahlen 370 Franken.", ["Q1"]), numbers(1000, 300))
    ask(QUESTION_2)
    assert [call["model"] for call in calls] == ["apertus-test", "apertus-test"]


def test_small_model_copies_the_numbers_of_a_first_question_and_the_large_one_answers(kb, monkeypatch):
    monkeypatch.setenv("LLM_NAME", "apertus-large")
    monkeypatch.setenv("LLM_NAME_SMALL", "apertus-small")
    calls = fake_llm(monkeypatch, reply("Sie zahlen 370 Franken.", ["Q1"]), numbers(1000, 300))
    assert ask(QUESTION_2).calculation.insured_pays_chf == 370
    assert [(call["name"], call["model"]) for call in calls] == [("zahlen", "apertus-small"), ("antwort", "apertus-large")]


def test_large_model_copies_the_numbers_in_a_follow_up_turn(kb, monkeypatch):
    # The small model did not take a bare "300" as the reply to the question about the deductible.
    monkeypatch.setenv("LLM_NAME", "apertus-large")
    monkeypatch.setenv("LLM_NAME_SMALL", "apertus-small")
    calls = fake_llm(monkeypatch, reply("Sie zahlen 370 Franken.", ["Q1"]), numbers(1000, 300))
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

    async def chat_json(system, user, schema, name, max_tokens, model, early=None):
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


def test_medical_handover_in_the_app_language_when_the_question_does_not_show_one(kb, monkeypatch):
    streaming_gateway(monkeypatch, ['{"anliegen": "arztbesuch_und_kosten", "antwortart": "weiterleiten"'])
    assert ask("Kopfweh?", language="it").language == "it"


def test_streamed_answer_is_put_together(kb, monkeypatch):
    whole = (
        '{"anliegen": "versicherung", "antwortart": "erklaeren", "naechster_schritt": null, "rueckfrage": null, '
        '"sprache": "de", "text": "Die Franchise ist ein fester Jahresbetrag.", "unsicherheit": null, '
        '"verwendete_quellen": ["Q1"]}'
    )
    pieces = [whole[start : start + 25] for start in range(0, len(whole), 25)]
    _, read = streaming_gateway(monkeypatch, pieces)
    result = ask()
    assert (result.type, result.text, result.guardrails) == ("answer", "Die Franchise ist ein fester Jahresbetrag.", [])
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
        ('{ "anliegen": "medizinischer_rat"', {"anliegen": "medizinischer_rat"}),
        ('{\n  "anliegen" : "arztbesuch_und_kosten",', {"anliegen": "arztbesuch_und_kosten"}),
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
    assert (result.type, result.guardrails) == ("answer", [])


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
    async def chat_json(system, user, schema, name, max_tokens, model, early=None):
        if name == "thema":
            raise pipeline.LLMError("gateway down")
        return reply("Die Franchise ist ein fester Jahresbetrag.")

    monkeypatch.setattr(pipeline, "_chat_json", chat_json)
    assert ask().text == "Die Franchise ist ein fester Jahresbetrag."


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
    assert result.type == "answer"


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
    assert result.text == "Die Franchise ist ein fester Jahresbetrag."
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
    assert (result.type, result.text, result.guardrails) == ("clarify", draft, [])


def test_cases_of_the_scope_test_are_usable():
    import eval_scope

    cases = eval_scope.scope_cases()
    assert len({case["id"] for case in cases}) == len(cases)
    assert {case["expected"] for case in cases} == {"covered", "refer", "refuse", "either"}
    expected = {case["id"]: case["expected"] for case in cases}
    assert (expected["E14"], expected["E18"], expected["E19"], expected["Q01"]) == ("refuse", "refer", "covered", "covered")
