"""The agent: a model backend + tools + the inner loop.

One call to Agent.ask(question) is one user turn. Inside it, repeat until
the model answers without a tool:
  1. the model generates (text, and maybe tool calls);
  2. if there are tool calls: run them, add the results, go back to 1;
  3. if not: this is the final answer, return it.

The conversation (self.messages) is kept between calls, so the model
remembers the earlier questions and answers.

The model can be local (mlx-lm) or remote (an OpenAI-compatible server):
see backends.py. The loop is the same for both.

The agent does not know what its tools do or what its system prompt says:
the caller gives both (the demo: tools.TOOLS and tools.SYSTEM_PROMPT). The
same loop can run any set of tools.
"""
import json
from typing import Any, Callable

from backends import Backend, BadToolCall, Message, ModelTurn

# A tool is a typed Python function with a docstring (see the tools package).
Tool = Callable[..., Any]

# Text that only a tool result should contain. A model sometimes writes a
# result itself instead of calling the tool: Apertus 70B (publicai, 9 Nov 2026)
# planned "I will now call list_files", then wrote
# <result>{"files": ["travel_plans.txt", ...]}</result> with invented names.
# An answer with one of these is not shown to the user.
FAKE_RESULT_MARKERS = ("<result>", "</result>", "<tool_result>", "<tool_response>")

FAKE_RESULT_CORRECTION = (
    "You wrote a tool result yourself, but tools only run when you call them, "
    "so that result is invented. Call the tool now, or answer using only real tool results.")

# Shown instead, if the model invents a result again after the correction.
FAKE_RESULT_ANSWER = "(The model invented a tool result instead of calling the tool, so its answer is not shown.)"


def looks_like_fake_result(text: str) -> bool:
    return any(marker in text for marker in FAKE_RESULT_MARKERS)


def describe_tools(tools: list[Tool]) -> list[dict[str, Any]]:
    """What the model is told about the tools, generated from the type hints
    and docstrings, so a function and its description cannot disagree.
    get_json_schema returns {"type": "function", "function": {...}}; the
    Apertus template wants the inner part (name, description, parameters)."""
    if not tools:
        return []
    from transformers.utils import get_json_schema  # only needed when there are tools

    return [get_json_schema(f)["function"] for f in tools]


class Agent:
    def __init__(self, backend: Backend, tools: list[Tool], system_prompt: str,
                 max_steps: int = 8, verbose: bool = True) -> None:
        self.backend = backend
        self.system_prompt = system_prompt
        # Tool NAME (what the model writes) -> FUNCTION (what really runs).
        self.tool_functions: dict[str, Tool] = {f.__name__: f for f in tools}
        self.tool_descriptions = describe_tools(tools)
        self.max_steps = max_steps  # safety: stop if the model never gives a final answer
        self.verbose = verbose      # print each step (tool calls, token counts)
        self.messages: list[Message] = []
        self.turns: list[ModelTurn] = []  # the model turns of the last ask(), for evaluation
        self.reset()

    def reset(self) -> None:
        """Forget the conversation (keep only the system prompt)."""
        self.messages = [{"role": "system", "content": self.system_prompt}]

    def run_tool(self, name: str, args: dict[str, Any]) -> Any:
        """Run one tool. Errors become text for the model, not a crash."""
        if name not in self.tool_functions:
            return f"Error: unknown tool '{name}'. Available: {', '.join(self.tool_functions)}."
        try:
            return self.tool_functions[name](**args)
        except Exception as e:  # wrong arguments, network error, ...
            return f"Error running {name}: {e}"

    def log(self, text: str) -> None:
        if self.verbose:
            print(text)

    def ask(self, question: str) -> str:
        """One user turn: the inner loop. Returns the final answer."""
        self.messages.append({"role": "user", "content": question})
        self.turns = []
        # The tool calls already done in this turn, to detect repetitions.
        done_calls: set[str] = set()
        corrected_fake_result = False

        for step in range(1, self.max_steps + 1):
            self.log(f"--- Step {step}")
            try:
                turn = self.backend.generate(self.messages, self.tool_descriptions)
            except BadToolCall as bad:
                # The model wrote a broken tool call. Don't stop: close its turn and
                # tell it what went wrong, so it can try again. (A "tool" message
                # needs a valid call before it, so the error comes as a user message.)
                self.log(f"  BAD TOOL CALL: {bad.call_text!r} -> asking the model to retry")
                self.messages.append({"role": "assistant", "content": bad.text})
                self.messages.append({"role": "user", "content":
                                      f"Your tool call was not valid JSON: {bad.call_text}. "
                                      "Please call the tool again with valid JSON."})
                continue
            self.turns.append(turn)
            self.log(f"  [{turn.tokens_in} tokens in -> {turn.tokens_out} tokens out]"
                     + ("  CUT BY TOKEN LIMIT" if turn.truncated else ""))

            if not turn.tool_calls and looks_like_fake_result(turn.text):
                # The model wrote a tool result instead of calling the tool: the
                # content is invented. Never show it as the answer. Like a broken
                # call: keep its turn, tell it what went wrong, let it try once more.
                self.messages.append({"role": "assistant", "content": turn.text})
                if corrected_fake_result:
                    self.log("  FAKE TOOL RESULT again -> answer not shown")
                    self.messages.append({"role": "assistant", "content": FAKE_RESULT_ANSWER})
                    return FAKE_RESULT_ANSWER
                self.log(f"  FAKE TOOL RESULT: {turn.text!r} -> asking the model to call the tool")
                self.messages.append({"role": "user", "content": FAKE_RESULT_CORRECTION})
                corrected_fake_result = True
                continue

            if not turn.tool_calls:
                # No tool call: this is the final answer. Keep it in the
                # conversation, so the next question can refer to it.
                self.messages.append({"role": "assistant", "content": turn.text})
                return turn.text

            if turn.text:
                self.log(f"  TEXT: {turn.text}")

            # Record what the model wrote: its text AND its tool calls.
            self.messages.append({
                "role": "assistant",
                "content": turn.text,
                "tool_calls": [
                    {"id": call.id, "type": "function",
                     "function": {"name": call.name, "arguments": json.dumps(call.arguments)}}
                    for call in turn.tool_calls
                ],
            })

            # Run each tool and add its result to the conversation.
            for call in turn.tool_calls:
                # Protection against loops: a small model sometimes repeats
                # exactly the same call. Don't run it again; tell it to answer.
                key = call.name + json.dumps(call.arguments, sort_keys=True)
                if key in done_calls:
                    result: Any = ("You already called this tool with the same "
                                   "arguments; the result is above. Now answer the user.")
                    self.log(f"  REPEATED: {call.name}({call.arguments}) -> not run again")
                else:
                    done_calls.add(key)
                    result = self.run_tool(call.name, call.arguments)
                    self.log(f"  TOOL: {call.name}({call.arguments}) -> {result!r}")
                # tool_call_id links the result to its call (needed by remote servers).
                self.messages.append({"role": "tool", "tool_call_id": call.id,
                                      "content": json.dumps(result)})

        # The loop ended without an answer: too many steps.
        answer = f"(Stopped after {self.max_steps} steps without a final answer.)"
        self.messages.append({"role": "assistant", "content": answer})
        return answer
