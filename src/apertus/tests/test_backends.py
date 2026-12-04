"""Harness tests: the backends' pieces that need no model (parsing, repairs, workarounds)."""
import io
import json

import pytest

import backends
from backends import BadToolCall, RemoteBackend, parse_turn, repair_json, strip_thinking


# --- repair_json -------------------------------------------------------------

def test_repair_json_fixes_a_tool_call_without_arguments():
    assert json.loads(repair_json('[{"list_files": }]')) == [{"list_files": {}}]


def test_repair_json_leaves_valid_json_unchanged():
    text = '[{"get_weather": {"city": "Zurich"}}]'
    assert repair_json(text) == text


# --- parse_turn (local backend) ---------------------------------------------

def test_parse_plain_answer():
    turn = parse_turn("  It is sunny.<|assistant_end|>")
    assert turn.text == "It is sunny."
    assert turn.tool_calls == []


def test_parse_text_and_tool_call():
    turn = parse_turn('Let me check.<|tools_prefix|>[{"get_weather": {"city": "Thalwil"}}]<|tools_suffix|>')
    assert turn.text == "Let me check."
    (c,) = turn.tool_calls
    assert (c.id, c.name, c.arguments) == ("call_1", "get_weather", {"city": "Thalwil"})


def test_parse_several_calls_get_consecutive_ids():
    raw = '<|tools_prefix|>[{"list_files": {}}, {"read_file": {"path": "a.md"}}]<|tools_suffix|>'
    turn = parse_turn(raw, first_call_number=7)
    assert [(c.id, c.name) for c in turn.tool_calls] == [("call_7", "list_files"), ("call_8", "read_file")]


def test_parse_repairs_a_call_without_arguments():
    (c,) = parse_turn('<|tools_prefix|>[{"list_files": }]<|tools_suffix|>').tool_calls
    assert (c.name, c.arguments) == ("list_files", {})


def test_parse_broken_call_raises_bad_tool_call():
    with pytest.raises(BadToolCall) as err:
        parse_turn('Checking.<|tools_prefix|>[{"get_weather": {"city": }<|tools_suffix|>')
    assert err.value.text == "Checking."
    assert "get_weather" in err.value.call_text


# --- RemoteBackend -----------------------------------------------------------

def test_fix_empty_arguments_changes_only_the_copy():
    messages = [{"role": "assistant", "content": "", "tool_calls": [
        {"id": "a", "type": "function", "function": {"name": "list_files", "arguments": "{}"}},
        {"id": "b", "type": "function", "function": {"name": "read_file", "arguments": '{"path": "x"}'}},
    ]}]
    fixed = RemoteBackend.fix_empty_arguments(messages)
    assert fixed[0]["tool_calls"][0]["function"]["arguments"] == '{"_": null}'
    assert fixed[0]["tool_calls"][1]["function"]["arguments"] == '{"path": "x"}'
    assert messages[0]["tool_calls"][0]["function"]["arguments"] == "{}"  # original untouched


def test_remote_generate_reads_text_and_tool_calls(monkeypatch):
    reply = {
        "choices": [{"message": {"content": "Checking.", "tool_calls": [
            {"id": "srv_1", "function": {"name": "get_weather", "arguments": '{"city": "Lucerne"}'}}]}}],
        "usage": {"prompt_tokens": 120, "completion_tokens": 15},
    }
    # The server can leave the model's thinking in the content (seen with 70B, 9 Nov).
    reply["choices"][0]["message"]["content"] = "<|inner_prefix|>Let me think.<|inner_suffix|>Checking."
    sent = {}

    def fake_urlopen(request, timeout):
        sent["body"] = json.loads(request.data)
        sent["headers"] = dict(request.header_items())
        return io.BytesIO(json.dumps(reply).encode())

    monkeypatch.setattr(backends.urllib.request, "urlopen", fake_urlopen)
    backend = RemoteBackend("https://example.test/v1", "secret", "apertus")
    turn = backend.generate([{"role": "user", "content": "Weather?"}], [{"name": "get_weather"}])

    assert turn.text == "Checking."
    (c,) = turn.tool_calls
    assert (c.id, c.name, c.arguments) == ("srv_1", "get_weather", {"city": "Lucerne"})
    assert (turn.tokens_in, turn.tokens_out) == (120, 15)
    # What was sent: the tools in OpenAI format, and our own User-Agent.
    assert sent["body"]["tools"] == [{"type": "function", "function": {"name": "get_weather"}}]
    assert sent["headers"]["User-agent"] == "baudrier/0.1"
    assert sent["body"]["temperature"] == 0


def test_remote_generate_omits_empty_tools(monkeypatch):
    sent = {}

    def fake_urlopen(request, timeout):
        sent["body"] = json.loads(request.data)
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": "OK"}}]}).encode())

    monkeypatch.setattr(backends.urllib.request, "urlopen", fake_urlopen)
    RemoteBackend("https://example.test/v1", "secret", "apertus").generate([{"role": "user", "content": "x"}], [])
    assert "tools" not in sent["body"]


@pytest.mark.parametrize("raw, expected", [
    ("<|inner_prefix|>Okay, the user wants...<|inner_suffix|>The answer.", "The answer."),
    ("Before. <|inner_prefix|>thinking<|inner_suffix|>After.", "Before. After."),
    ("<|inner_prefix|>a<|inner_suffix|>X<|inner_prefix|>b<|inner_suffix|>Y", "XY"),
    ("Answer.<|inner_prefix|>cut by max_tokens", "Answer."),
    ("thinking without start<|inner_suffix|>The answer.", "The answer."),
    ("No thinking here.", "No thinking here."),
])
def test_strip_thinking(raw, expected):
    assert strip_thinking(raw) == expected


def test_parse_turn_ignores_thinking_before_a_tool_call():
    turn = parse_turn('<|inner_prefix|>I should check.<|inner_suffix|><|tools_prefix|>[{"list_files": {}}]<|tools_suffix|>')
    assert turn.text == ""
    assert [c.name for c in turn.tool_calls] == ["list_files"]
