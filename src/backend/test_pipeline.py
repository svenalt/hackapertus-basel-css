"""Answer pipeline with a fake Apertus, and the knowledge base files. Run from src/backend: uv run pytest"""

from __future__ import annotations

import asyncio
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


@pytest.fixture
def kb(tmp_path, monkeypatch):
    """A two-entry knowledge base instead of the real one."""
    for entry_id, title, text in [
        ("franchise", "Franchise", "Die Franchise ist der feste Jahresbetrag, den Versicherte selbst zahlen."),
        ("selbstbehalt", "Selbstbehalt", "Der Selbstbehalt beträgt 10 Prozent der Kosten über der Franchise."),
    ]:
        (tmp_path / f"{entry_id}.md").write_text(ENTRY.format(id=entry_id, title=title, text=text), encoding="utf-8")
    monkeypatch.setenv("KB_DIR", str(tmp_path))
    monkeypatch.setenv("CSS_APP_BACKEND", "apertus")
    monkeypatch.setenv("LLM_BASE_URL", "http://llm.test")
    knowledge.entries.cache_clear()
    yield
    knowledge.entries.cache_clear()


def fake_llm(monkeypatch, reply: dict, numbers: dict | None = None) -> list[dict]:
    """Answers the number extraction and the answer call; returns what was sent."""
    calls = []

    async def chat_json(system, user, schema, name, max_tokens, model):
        calls.append({"system": system, "user": user, "schema": schema, "name": name, "model": model})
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


def reply(text, quellen=("Q1",), antwortart="erklaeren", sprache="de", rueckfrage=None):
    return {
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
    assert "Wie hoch ist Ihre Franchise?" not in extraction["user"]  # only what the person said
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


def test_handover_keeps_its_text_without_a_source(kb, monkeypatch):
    fake_llm(monkeypatch, reply("Bitte wenden Sie sich an den Kundenservice.", [], antwortart="weiterleiten"))
    result = ask()
    assert result.type == "refer"
    assert result.text == "Bitte wenden Sie sich an den Kundenservice."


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


def test_invented_number_twice_becomes_a_fixed_clarifying_question(kb, monkeypatch):
    calls = fake_llm(monkeypatch, reply("Mit 250 Franken Franchise zahlen Sie 150.", antwortart="rueckfrage"))
    result = ask("Ich habe eine Rechnung, was muss ich zahlen?")
    assert len(calls) == 2
    assert result.type == "clarify"
    assert result.text.endswith("wie viel haben Sie dieses Jahr schon selbst bezahlt?")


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
    fake_claude_sdk(monkeypatch, [""], is_error=True)
    with pytest.raises(pipeline.LLMError, match="error_during_execution"):
        ask()


def test_claude_output_without_json_is_an_llm_error(kb, monkeypatch):
    fake_claude_sdk(monkeypatch, ["Die Franchise ist ein Jahresbetrag."])
    with pytest.raises(pipeline.LLMError, match="unusable Claude output"):
        ask()
