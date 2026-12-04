"""Harness tests: the agent loop and its protections, with a fake model."""
import json

from agent import FAKE_RESULT_ANSWER, Agent, describe_tools
from backends import BadToolCall
from fakes import FakeBackend, answer, call

PROMPT = "You are a test assistant."


def add(a: int, b: int) -> int:
    """Add two numbers.

    Args:
        a: The first number
        b: The second number
    """
    return a + b


def broken() -> str:
    """A tool that always fails."""
    raise RuntimeError("disk on fire")


def make_agent(backend: FakeBackend, max_steps: int = 8) -> Agent:
    return Agent(backend, tools=[add, broken], system_prompt=PROMPT,
                 max_steps=max_steps, verbose=False)


def test_answer_without_tools():
    agent = make_agent(FakeBackend(answer("Hello!")))
    assert agent.ask("Hi") == "Hello!"
    assert [m["role"] for m in agent.messages] == ["system", "user", "assistant"]
    assert agent.messages[0]["content"] == PROMPT


def test_tool_call_is_run_and_its_result_added():
    backend = FakeBackend(call("add", a=2, b=3), answer("It is 5."))
    agent = make_agent(backend)
    assert agent.ask("2+3?") == "It is 5."
    roles = [m["role"] for m in agent.messages]
    assert roles == ["system", "user", "assistant", "tool", "assistant"]
    tool_msg = agent.messages[3]
    assert tool_msg["tool_call_id"] == "call_1"
    assert json.loads(tool_msg["content"]) == 5
    # The recorded call: name and arguments as JSON text (OpenAI format).
    recorded = agent.messages[2]["tool_calls"][0]
    assert recorded["function"]["name"] == "add"
    assert json.loads(recorded["function"]["arguments"]) == {"a": 2, "b": 3}
    # The second time, the model saw the tool result.
    assert backend.seen[1][-1]["role"] == "tool"


def test_repeated_identical_call_is_not_run_again():
    runs = []

    def count() -> int:
        """Count the calls."""
        runs.append(1)
        return len(runs)

    backend = FakeBackend(call("count", "call_1"), call("count", "call_2"), answer("Done."))
    agent = Agent(backend, tools=[count], system_prompt=PROMPT, verbose=False)
    assert agent.ask("Count") == "Done."
    assert len(runs) == 1
    assert "already called this tool" in agent.messages[-2]["content"]


def test_bad_tool_call_gets_a_correction_and_a_retry():
    backend = FakeBackend(BadToolCall("Let me add.", '[{"add": {"a": 2,}}]'),
                          call("add", a=2, b=2), answer("4"))
    agent = make_agent(backend)
    assert agent.ask("2+2?") == "4"
    # The broken attempt and the correction are in the conversation, in this order.
    assert agent.messages[2] == {"role": "assistant", "content": "Let me add."}
    assert agent.messages[3]["role"] == "user"
    assert "not valid JSON" in agent.messages[3]["content"]


FAKE = '<result>\n{"files": ["travel_plans.txt", "budget.xlsx"]}\n</result>'  # 70B, 9 Nov


def test_invented_tool_result_is_not_the_answer_and_the_model_is_corrected():
    backend = FakeBackend(answer(FAKE), call("add", a=2, b=2), answer("4"))
    agent = make_agent(backend)
    assert agent.ask("2+2?") == "4"
    # The model saw its invented result followed by the correction, then called the tool.
    assert agent.messages[2] == {"role": "assistant", "content": FAKE}
    assert agent.messages[3]["role"] == "user"
    assert "invented" in agent.messages[3]["content"]


def test_invented_tool_result_twice_is_never_shown():
    backend = FakeBackend(answer(FAKE), answer(FAKE))
    agent = make_agent(backend)
    answer_text = agent.ask("Show me my files")
    assert answer_text == FAKE_RESULT_ANSWER
    assert "travel_plans" not in answer_text
    assert agent.messages[-1] == {"role": "assistant", "content": FAKE_RESULT_ANSWER}


def test_normal_answer_with_the_word_result_is_kept():
    backend = FakeBackend(answer("The result is 4."))
    assert make_agent(backend).ask("2+2?") == "The result is 4."


def test_stops_after_max_steps():
    backend = FakeBackend(*[call("add", f"call_{i}", a=i, b=0) for i in range(3)])
    agent = make_agent(backend, max_steps=3)
    assert "Stopped after 3 steps" in agent.ask("Loop forever")
    assert agent.messages[-1]["role"] == "assistant"


def test_unknown_tool_becomes_an_error_for_the_model():
    agent = make_agent(FakeBackend(call("fly", height=10), answer("I can't fly.")))
    agent.ask("Fly")
    result = json.loads(agent.messages[3]["content"])
    assert "unknown tool 'fly'" in result
    assert "add" in result and "broken" in result  # it lists the available tools


def test_crashing_tool_becomes_an_error_for_the_model():
    agent = make_agent(FakeBackend(call("broken"), answer("Sorry.")))
    assert agent.ask("Break it") == "Sorry."
    assert "Error running broken: disk on fire" in json.loads(agent.messages[3]["content"])


def test_wrong_arguments_become_an_error_for_the_model():
    agent = make_agent(FakeBackend(call("add", a=1), answer("Oops.")))
    agent.ask("Add one number")
    assert "Error running add" in json.loads(agent.messages[3]["content"])


def test_conversation_is_kept_between_questions_and_reset_forgets_it():
    agent = make_agent(FakeBackend(answer("Hi Alba."), answer("Alba.")))
    agent.ask("I'm Alba.")
    agent.ask("What's my name?")
    assert [m["role"] for m in agent.messages] == ["system", "user", "assistant", "user", "assistant"]
    agent.reset()
    assert agent.messages == [{"role": "system", "content": PROMPT}]


def test_describe_tools_uses_type_hints_and_docstrings():
    (desc,) = describe_tools([add])
    assert desc["name"] == "add"
    assert desc["description"] == "Add two numbers."
    assert desc["parameters"]["properties"]["a"] == {"type": "integer", "description": "The first number"}
    assert desc["parameters"]["required"] == ["a", "b"]
