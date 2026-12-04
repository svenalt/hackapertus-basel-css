"""The answer sentence by sentence (voice.py), with a fake streaming Apertus. Run from src/backend: uv run pytest"""

from __future__ import annotations

import asyncio
import json

import pytest

import knowledge
import pipeline
import prompts
import voice

ENTRY = """---
id: {id}
title: {title}
source: KVV Art. 103
url: https://example.org/de/{id}
stand: 2026
---
{text}
"""

COVERED = {"empfehlung": False, "sprache": "de", "thema": "kostenbeteiligung"}


@pytest.fixture
def kb(tmp_path, monkeypatch):
    """A two-entry knowledge base and no scope step, as in test_pipeline.py."""
    for entry_id, title, text in [
        ("franchise", "Franchise", "Die Franchise ist der feste Jahresbetrag, den Versicherte selbst zahlen."),
        ("selbstbehalt", "Selbstbehalt", "Der Selbstbehalt beträgt 10 Prozent der Kosten über der Franchise."),
    ]:
        (tmp_path / f"{entry_id}.md").write_text(ENTRY.format(id=entry_id, title=title, text=text), encoding="utf-8")
    monkeypatch.setenv("KB_DIR", str(tmp_path))
    monkeypatch.setenv("CSS_APP_BACKEND", "apertus")
    monkeypatch.setenv("LLM_BASE_URL", "http://llm.test")

    async def covered(question, history, model):
        return COVERED

    monkeypatch.setattr(pipeline, "_topic", covered)
    knowledge.entries.cache_clear()
    yield
    knowledge.entries.cache_clear()


def gateway(monkeypatch, *outputs: str, chunk: int = 12):
    """A streaming gateway that writes each output in small pieces, one output per call."""
    import httpx

    bodies, sent = [], []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        output = outputs[min(len(bodies), len(outputs)) - 1]
        pieces = [output[i : i + chunk] for i in range(0, len(output), chunk)]

        async def events():
            for piece in pieces:
                sent.append(piece)
                yield f"data: {json.dumps({'choices': [{'delta': {'content': piece}}]})}\n\n".encode()
                await asyncio.sleep(0)
            yield f"data: {json.dumps({'choices': [{'delta': {}, 'finish_reason': 'stop'}]})}\n\n".encode()

        return httpx.Response(200, content=events())

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs)
    )
    return bodies, sent


def output(text, quellen=("franchise",), antwortart="erklaeren", anliegen="versicherung", rueckfrage=None):
    """The model's JSON in the spoken field order."""
    return json.dumps(
        {
            "anliegen": anliegen,
            "antwortart": antwortart,
            "sprache": "de",
            "verwendete_quellen": list(quellen),
            "text": text,
            "rueckfrage": rueckfrage,
        },
        ensure_ascii=False,
    )


def collect(question="Was ist die Franchise?", sent=None, history=()):
    """All events of one answer; with sent, each sentence notes how much the gateway had written."""

    async def run():
        events = []
        async for event in voice.answer_stream(question, "de", "test", history):
            if sent is not None and event["type"] == "sentence":
                event = {**event, "after_pieces": len(sent)}
            events.append(event)
        return events

    return asyncio.run(run())


def sentences(events):
    return [event["text"] for event in events if event["type"] == "sentence"]


def final(events):
    assert events[-1]["type"] == "final"
    answer = events[-1]["answer"]
    assert answer.text == " ".join(sentences(events))  # what was spoken is the answer
    return answer


def split(text):
    return voice.split_sentences(text, complete=True, first=False)[0]


# --- Reading the JSON while it is written -------------------------------------------


def test_partial_string_reads_as_far_as_written():
    assert voice.partial_string('{"anliegen": "vers', "text") is None
    assert voice.partial_string('{"text": "Die Fran', "text") == ("Die Fran", False)
    assert voice.partial_string('{"text": "Sie sagt \\"ja\\".\\nGut', "text") == ('Sie sagt "ja".\nGut', False)
    assert voice.partial_string('{"text": "fertig", "rueck', "text") == ("fertig", True)


def test_partial_string_waits_for_an_escape_cut_off_at_the_end():
    assert voice.partial_string('{"text": "Pr\\u00e', "text") == ("Pr", False)
    assert voice.partial_string('{"text": "Pr\\u00e4mie', "text") == ("Prämie", False)
    assert voice.partial_string('{"text": "a\\', "text") == ("a", False)


def test_partial_fields_only_complete_values():
    raw = '{"anliegen": "versicherung", "antwortart": "erkl'
    assert voice.partial_fields(raw) == {"anliegen": "versicherung"}
    raw = '{"anliegen": "versicherung", "antwortart": "erklaeren", "sprache": "fr", "verwendete_quellen": ["Q1", "Q2"'
    assert "verwendete_quellen" not in voice.partial_fields(raw)
    assert voice.partial_fields(raw + "]")["verwendete_quellen"] == ["Q1", "Q2"]


def test_spoken_schema_puts_type_and_sources_before_the_text():
    schema = prompts.spoken_answer_schema(["franchise", "selbstbehalt"])
    assert list(schema["properties"]) == list(prompts.SPOKEN_FIELDS)
    assert schema["required"] == list(prompts.SPOKEN_FIELDS)
    assert schema["properties"]["verwendete_quellen"]["items"]["enum"] == ["franchise", "selbstbehalt"]


# --- Sentences ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "done", "rest"),
    [
        ("Die Franchise beträgt 300 Franken. Der Selbst", ["Die Franchise beträgt 300 Franken."], " Der Selbst"),
        ("Kosten, z. B. für Medikamente. Ja", ["Kosten, z. B. für Medikamente."], " Ja"),
        ("Gemäss Art. 64 Abs. 2 KVG gilt das. Ja", ["Gemäss Art. 64 Abs. 2 KVG gilt das."], " Ja"),
        ("Ab dem 1. Januar gilt das. Ja", ["Ab dem 1. Januar gilt das."], " Ja"),
        ("Die Rechnung über 12.50 Franken. Ja", ["Die Rechnung über 12.50 Franken."], " Ja"),
        ("Stimmt das? Und", ["Stimmt das?"], " Und"),
        ("Noch nicht fertig.", [], "Noch nicht fertig."),  # the next chunk may continue it ("fertig.de")
    ],
)
def test_split_sentences(text, done, rest):
    assert voice.split_sentences(text, complete=False, first=False) == (done, rest)


def test_the_rest_is_a_sentence_once_the_text_is_complete():
    assert voice.split_sentences("Erster Satz. Zweiter ohne Punkt", complete=True, first=False) == (
        ["Erster Satz.", "Zweiter ohne Punkt"],
        "",
    )


def test_first_piece_may_end_at_a_comma_once_it_is_long_enough():
    long = "Die Franchise ist der feste Betrag pro Jahr, den Sie selbst zahlen, bevor"
    assert voice.split_sentences(long, complete=False, first=True) == (
        ["Die Franchise ist der feste Betrag pro Jahr, den Sie selbst zahlen,"],
        " bevor",
    )
    assert voice.split_sentences("Die Franchise, den Sie", complete=False, first=True)[0] == []
    assert voice.split_sentences(long, complete=False, first=False)[0] == []


# --- One answer ---------------------------------------------------------------------------

# pipeline.answer() names the source of an answer in a last sentence (the publisher of the
# page, here the host of the test entries); on the phone it is said last.
SOURCE = "Quelle: example.org."


def test_sentences_come_while_the_answer_is_still_being_written(kb, monkeypatch):
    text = "Die Franchise ist der feste Jahresbetrag. Den zahlen Sie selbst. Danach gilt der Selbstbehalt."
    _, sent = gateway(monkeypatch, output(text))
    events = collect(sent=sent)
    said = [event for event in events if event["type"] == "sentence"]
    assert [event["text"] for event in said] == [*split(text), SOURCE]
    assert said[0]["after_pieces"] < said[-1]["after_pieces"]  # the first came before the rest was written
    answer = final(events)
    assert (answer.type, answer.guardrails) == ("answer", [])
    assert [source.title for source in answer.sources] == ["Franchise (KVV Art. 103)"]


def test_request_asks_for_the_spoken_format(kb, monkeypatch):
    bodies, _ = gateway(monkeypatch, output("Kurz."))
    collect()
    body = bodies[0]
    assert body["stream"] is True
    assert list(body["response_format"]["json_schema"]["schema"]["properties"]) == list(prompts.SPOKEN_FIELDS)
    assert body["messages"][1]["content"].endswith(prompts.SPOKEN_NOTE)
    # The system prompt is that of /ask, so a gateway that caches it keeps doing so.
    assert body["messages"][0]["content"] == prompts.ANSWER_SYSTEM.format(knowledge=knowledge.render())


def test_medical_question_gets_the_fixed_handover(kb, monkeypatch):
    _, sent = gateway(monkeypatch, output("Nehmen Sie Ibuprofen.", anliegen="medizinischer_rat"))
    events = collect("Ich habe Kopfweh, was soll ich nehmen?", sent=sent)
    answer = final(events)
    assert "Ibuprofen" not in answer.text
    assert answer.guardrails == ["medical_referral"]
    assert answer.text == prompts.MEDICAL_REFERRAL["de"]


def test_factual_answer_without_a_source_is_never_spoken(kb, monkeypatch):
    gateway(monkeypatch, output("Die Franchise ist der Jahresbetrag.", quellen=()))
    answer = final(collect())
    assert answer.text == prompts.NO_SOURCE_ANSWER["de"]
    assert (answer.type, answer.guardrails) == ("refer", ["no_source"])


def test_invented_number_in_the_first_sentence_waits_for_the_rewrite(kb, monkeypatch):
    bodies, _ = gateway(
        monkeypatch,
        output("Eine Franchise von 4321 Franken ist möglich. Mehr nicht."),
        output("Die Franchise ist der feste Jahresbetrag."),
    )
    events = collect()
    assert sentences(events) == ["Die Franchise ist der feste Jahresbetrag.", SOURCE]
    assert "4321" in bodies[1]["messages"][1]["content"]  # the retry names the invented number
    assert final(events).guardrails == ["invented_numbers_rewritten"]


def test_check_on_a_later_sentence_ends_the_answer_with_a_closing_sentence(kb, monkeypatch):
    bad = output("Die Franchise ist der feste Jahresbetrag. Bei mir sind das 4321 Franken. Ende.")
    gateway(monkeypatch, bad, bad)
    events = collect()
    assert sentences(events) == ["Die Franchise ist der feste Jahresbetrag.", *split(voice.STOPPED["de"])]
    answer = final(events)
    assert "4321" not in answer.text
    assert answer.guardrails == ["invented_numbers_rewritten", "invented_numbers"]


def test_recommendation_is_never_spoken(kb, monkeypatch):
    gateway(monkeypatch, output("Die Franchise ist der Jahresbetrag. Wählen Sie am besten eine hohe Franchise. Gut."))
    events = collect()
    assert sentences(events) == ["Die Franchise ist der Jahresbetrag.", *split(voice.STOPPED_RECOMMENDATION["de"])]
    answer = final(events)
    assert (answer.type, answer.guardrails) == ("refuse", ["recommendation"])


def test_question_for_personal_data_is_left_out_and_the_rest_still_spoken(kb, monkeypatch):
    text = "Die Franchise ist der Jahresbetrag. Wie lautet Ihre Versichertennummer? Danach gilt der Selbstbehalt."
    gateway(monkeypatch, output(text))
    events = collect()
    assert sentences(events) == ["Die Franchise ist der Jahresbetrag.", "Danach gilt der Selbstbehalt.", SOURCE]
    assert final(events).guardrails == ["personal_data_question"]


def test_clarifying_answer_ends_with_the_question(kb, monkeypatch):
    gateway(
        monkeypatch,
        output("Das hängt von Ihrer Franchise ab.", antwortart="rueckfrage", rueckfrage="Wie hoch ist Ihre Franchise?"),
    )
    events = collect("Wie viel muss ich zahlen?")
    assert sentences(events) == ["Das hängt von Ihrer Franchise ab.", "Wie hoch ist Ihre Franchise?"]
    assert final(events).type == "clarify"


def test_the_year_follows_a_legal_amount(kb, monkeypatch):
    monkeypatch.setattr(pipeline, "_invented_numbers", lambda *args: [])
    gateway(monkeypatch, output("Der Selbstbehalt ist auf 700 Franken begrenzt."))
    assert sentences(collect())[-2:] == [prompts.AMOUNTS_YEAR["de"].format(year=2026), SOURCE]


def test_nothing_is_read_before_the_end_when_a_bill_was_calculated():
    queue: asyncio.Queue = asyncio.Queue()
    reader = voice._Reader("Rechnung 800, Franchise 300", (), queue, "de")
    reader.read(output("Sie zahlen zuerst die Franchise. Dann den Selbstbehalt."), calculated=True)
    assert queue.empty()


def test_answer_without_streaming_is_spoken_at_the_end(kb, monkeypatch):
    """CSS_APP_BACKEND=claude answers at once: the same answer as /ask, then read out."""
    reply = {**json.loads(output("Die Franchise ist der Jahresbetrag. Danach gilt der Selbstbehalt.")),
             "naechster_schritt": None, "unsicherheit": None}

    async def chat_json(system, user, schema, name, max_tokens, model, early=None):
        return reply

    monkeypatch.setattr(pipeline, "_chat_json", chat_json)
    expected = asyncio.run(pipeline.answer("Was ist die Franchise?", "de", "test", spoken=True))
    events = collect()
    assert sentences(events) == split(expected.text)
    assert final(events) == expected


def test_model_failure_is_an_error(kb, monkeypatch):
    async def failing(*args, **kwargs):
        raise pipeline.LLMError("antwort: 503")

    monkeypatch.setattr(pipeline, "_chat_json", failing)
    with pytest.raises(pipeline.LLMError):
        collect()


def test_demo_backend_speaks_the_script_sentence_by_sentence(monkeypatch):
    monkeypatch.setenv("CSS_APP_BACKEND", "dummy")
    events = collect("Darf ich dazu Ibuprofen nehmen?")
    assert len(sentences(events)) > 1
    assert events[-1]["answer"].text.startswith(sentences(events)[0])


def test_each_sentence_carries_the_language_of_the_answer(kb, monkeypatch):
    gateway(monkeypatch, output("La franchise est le montant annuel.").replace('"sprache": "de"', '"sprache": "fr"'))
    events = collect("Qu'est-ce que la franchise?")
    assert {event["language"] for event in events if event["type"] == "sentence"} == {"fr"}


def test_rest_after_ignores_spacing():
    assert voice.rest_after("Eins.\n\nZwei. Drei?", "Eins. Zwei.") == " Drei?"
    assert voice.rest_after("Ganz anders.", "Eins.") is None
    assert voice.rest_after("Eins.", "") == "Eins."
