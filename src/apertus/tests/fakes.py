"""A fake model backend for testing the agent loop without a model.

FakeBackend returns prepared turns, one per generate() call, in order. A
prepared item can also be an exception (e.g. BadToolCall), which is raised
instead. It records the messages it received, so a test can check what
the model would have seen.
"""
import copy
from typing import Any

from backends import Message, ModelTurn, ToolCall


class FakeBackend:
    name = "fake"

    def __init__(self, *script: ModelTurn | Exception) -> None:
        self.script = list(script)
        self.seen: list[list[Message]] = []  # the messages at each generate() call

    def generate(self, messages: list[Message], tool_descriptions: list[dict[str, Any]]) -> ModelTurn:
        self.seen.append(copy.deepcopy(messages))
        if not self.script:
            raise AssertionError("the agent asked the model more often than the test expected")
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def answer(text: str) -> ModelTurn:
    """A final answer: text, no tool call."""
    return ModelTurn(text)


def call(name: str, call_id: str = "call_1", text: str = "", **args: Any) -> ModelTurn:
    """A turn that calls one tool."""
    return ModelTurn(text, [ToolCall(call_id, name, args)])
