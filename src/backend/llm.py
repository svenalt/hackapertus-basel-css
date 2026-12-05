"""The language model behind the answers: which backend answers, and one JSON chat call.

CSS_APP_BACKEND picks the backend (backend()); chat_json() sends one system and
user prompt and returns the model's JSON answer, checked against a schema. With
apertus it goes to the OpenAI-compatible gateway (LLM_BASE_URL, LLM_API_KEY,
LLM_TIMEOUT_SECONDS); with claude to the Claude Agent SDK. What the prompts say
and what happens with the answer is in pipeline.py.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from collections.abc import Callable
from typing import Any

import httpx

log = logging.getLogger(__name__)
LLM_TIMEOUT_SECONDS = float(os.environ.get("LLM_TIMEOUT_SECONDS", "90"))


# CSS_APP_BACKEND picks what answers:
#   dummy    scripted demo answers (demo.py), no speech recognition, no model
#   apertus  Apertus through the OpenAI-compatible gateway (LLM_BASE_URL)
#   claude   Claude through the Claude Agent SDK, for development only
BACKENDS = ("dummy", "apertus", "claude")


_warned_claude_fallback = False


def backend() -> str:
    """The configured backend; dummy when CSS_APP_BACKEND is not set.

    In a container (CSS_APP_IN_CONTAINER, set by the Dockerfile) Claude needs
    ANTHROPIC_API_KEY, as a Claude Code login on the host does not reach it. Without
    the key, claude falls back to apertus when LLM_API_KEY is set, else to dummy.
    """
    global _warned_claude_fallback
    value = os.environ.get("CSS_APP_BACKEND", "dummy").strip().lower() or "dummy"
    if value not in BACKENDS:
        raise ValueError(f"CSS_APP_BACKEND must be one of {', '.join(BACKENDS)}, not {value!r}")
    if value == "claude" and os.environ.get("CSS_APP_IN_CONTAINER") and not os.environ.get("ANTHROPIC_API_KEY"):
        fallback = "apertus" if os.environ.get("LLM_API_KEY") else "dummy"
        if not _warned_claude_fallback:
            log.warning("CSS_APP_BACKEND=claude needs ANTHROPIC_API_KEY in a container; using %s", fallback)
            _warned_claude_fallback = True
        return fallback
    return value


class LLMError(Exception):
    """The language model could not be reached or returned output that does not fit the schema."""


# With the schema enforced by the gateway, Apertus sometimes writes "{" and then
# only blank lines until the token limit (70 seconds for nothing); for some
# prompts it does so every time, and the gateway has no setting to limit
# whitespace. These sequences end such an output after a few tokens. A single
# blank line is not enough: Apertus puts one between two fields of an answer
# that is fine (seen in most spoken answers), and stopping there cut the JSON,
# so every such answer was asked for a second time, 5 to 7 seconds later.
RUNAWAY_WHITESPACE = ["\n\n\n", "\n \n \n"]


def fields_as_text(schema: dict) -> str:
    """The schema as a plain list of fields. Given the JSON Schema itself, Apertus
    copied the schema's own structure and put its values inside "properties"."""
    fields = []
    for field, spec in schema["properties"].items():
        kinds = spec["type"] if isinstance(spec["type"], list) else [spec["type"]]
        if "enum" in spec:
            hint = "einer von: " + ", ".join(str(value) for value in spec["enum"])
        elif "array" in kinds:
            hint = "Liste aus: " + ", ".join(spec["items"]["enum"])
        else:
            words = {"string": "Text", "number": "Zahl", "boolean": "true oder false", "null": "null"}
            hint = " oder ".join(words[kind] for kind in kinds)
        fields.append(f'"{field}" ({hint})')
    return (
        "Antworte nur mit einem JSON-Objekt, ohne weiteren Text, mit genau diesen Feldern: "
        + "; ".join(fields)
        + "."
    )


def _check(result: object, schema: dict) -> dict:
    """Raises ValueError unless the result has the schema's fields with the right kind of value."""
    if not isinstance(result, dict):
        raise ValueError("not a JSON object")
    kinds = {"string": str, "array": list, "number": (int, float), "boolean": bool, "null": type(None)}
    for field, spec in schema["properties"].items():
        if field not in result:
            raise ValueError(f"field {field} is missing")
        allowed = spec["type"] if isinstance(spec["type"], list) else [spec["type"]]
        if not isinstance(result[field], tuple(kinds[kind] for kind in allowed)):
            raise ValueError(f"field {field} is not {' or '.join(allowed)}")
        if "enum" in spec and result[field] not in spec["enum"]:
            raise ValueError(f"field {field} has the unknown value {result[field]!r}")
    return result


def _parse_json(content: str, schema: dict, parse: Callable[[dict], Any] | None = None) -> Any:
    """The JSON object in the model's text, checked against the schema or by parse; raises ValueError."""
    try:
        found = json.loads(content[content.index("{") : content.rindex("}") + 1])
    except ValueError:
        found = _closed(content, schema)
    if parse is None:
        return _check(found, schema)
    if not isinstance(found, dict):
        raise ValueError("not a JSON object")
    return parse(found)


def _closed(content: str, schema: dict) -> Any:
    """An object cut off after a complete field, closed; raises ValueError if it is not one.

    Apertus sometimes writes only blank lines after the text of an answer, until
    RUNAWAY_WHITESPACE ends it: the object then lacks its closing brace and the
    fields after the text, in the spoken answer only "rueckfrage", which is
    mostly null. Fields that may be null and are missing are null; any other
    missing field still makes the output unusable.
    """
    start = content.find("{")
    if start < 0:
        raise ValueError("no JSON object in the output")
    found = json.loads(content[start:].rstrip().rstrip(",") + "}")
    if isinstance(found, dict):
        for field, spec in schema.get("properties", {}).items():
            if field not in found and "null" in (spec["type"] if isinstance(spec["type"], list) else [spec["type"]]):
                found[field] = None
    return found


async def _claude_json(
    system: str, user: str, schema: dict, name: str, parse: Callable[[dict], Any] | None = None
) -> Any:
    """The same request answered by Claude through the Claude Agent SDK (CSS_APP_BACKEND=claude).

    For development and comparison only: the submission must answer with
    Apertus, and the question is sent to Anthropic. One turn, no tools, no
    Claude Code settings; the fields are listed in the prompt and checked here,
    as in the second Apertus attempt. CLAUDE_MODEL picks the model.
    """
    try:
        from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKError, ResultMessage, query
    except ImportError as error:
        raise LLMError("CSS_APP_BACKEND=claude needs the claude extra: uv run --extra claude ...") from error

    options = ClaudeAgentOptions(
        system_prompt=f"{system}\n\n{fields_as_text(schema)}",
        model=os.environ.get("CLAUDE_MODEL", "claude-opus-5-5"),
        tools=[],
        max_turns=1,
        setting_sources=[],
    )
    content = None
    try:
        async for message in query(prompt=user, options=options):
            if isinstance(message, ResultMessage):
                if message.is_error:
                    # The reason, such as "Not logged in", is in the result text, not in the subtype.
                    raise LLMError(f"{name}: Claude ended with {message.subtype}: {message.result or 'no reason given'}")
                content = message.result
    except ClaudeSDKError as error:
        raise LLMError(f"{name}: {error!r}") from error
    try:
        return _parse_json(content or "", schema, parse)
    except (TypeError, ValueError) as error:
        raise LLMError(f"{name}: unusable Claude output: {error!r}") from error


async def _stream(url: str, body: dict, headers: dict, early: Callable[[str], Any]) -> tuple[Any, dict]:
    """A streamed chat completion, read only until early() has what it needs.

    early() gets the text so far after every chunk. Once it returns a result,
    the connection is closed, which ends the generation on the server, and the
    result comes back first. Otherwise None comes back with the whole
    completion, in the shape of a response that was not streamed.
    """
    text, finish_reason = "", None
    async with asyncio.timeout(LLM_TIMEOUT_SECONDS):  # the client's timeout only limits the wait for the next chunk
        async with httpx.AsyncClient(timeout=LLM_TIMEOUT_SECONDS) as client:
            async with client.stream("POST", url, json={**body, "stream": True}, headers=headers) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    try:
                        choices = json.loads(line[5:]).get("choices") or []
                    except ValueError:  # "[DONE]", or a chunk that is not JSON
                        continue
                    for choice in choices:
                        text += (choice.get("delta") or {}).get("content") or ""
                        finish_reason = choice.get("finish_reason") or finish_reason
                    found = early(text)
                    if found is not None:
                        return found, {}
    return None, {"choices": [{"message": {"content": text}, "finish_reason": finish_reason}]}


async def chat_json(
    system: str,
    user: str,
    schema: dict,
    name: str,
    max_tokens: int,
    model: str,
    early: Callable[[str], Any] | None = None,
    parse: Callable[[dict], Any] | None = None,
) -> Any:
    """One chat completion whose answer is JSON that fits the schema.

    With parse, the JSON object goes to parse instead of the generic schema check,
    and what parse returns is the result: a ValueError from it (a pydantic
    ValidationError is one) makes the output unusable like a schema mismatch.

    The first attempt lets the gateway enforce the schema. If its output is
    unusable, the second attempt lists the fields in the prompt instead and
    checks the result here: a retry in the same mode failed the same way.

    With early, the completion is streamed, and what early() returns for the
    text so far is the result as soon as it is not None: the rest of the answer
    is not waited for, and the result is not checked against the schema.

    With CSS_APP_BACKEND=claude, Claude answers instead and model and early are ignored.
    """
    if backend() == "claude":
        return await _claude_json(system, user, schema, name, parse)
    base_url = os.environ["LLM_BASE_URL"].rstrip("/")
    headers = {"Authorization": f"Bearer {os.environ.get('LLM_API_KEY', '')}"}
    enforced = {"response_format": {"type": "json_schema", "json_schema": {"name": name, "strict": True, "schema": schema}}}
    attempts = [
        ("schema enforced by the gateway", system, enforced),
        ("fields listed in the prompt", f"{system}\n\n{fields_as_text(schema)}", {}),
    ]
    for mode, system_prompt, extra in attempts:
        body = {
            "model": model,
            "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": user}],
            "temperature": 0,
            "max_tokens": max_tokens,
            "stop": RUNAWAY_WHITESPACE,
            **extra,
        }
        try:
            if early:
                found, completion = await _stream(f"{base_url}/chat/completions", body, headers, early)
                if found is not None:
                    return found
            else:
                async with httpx.AsyncClient(timeout=LLM_TIMEOUT_SECONDS) as client:
                    response = await client.post(f"{base_url}/chat/completions", json=body, headers=headers)
                response.raise_for_status()
        except (httpx.HTTPError, TimeoutError) as error:
            raise LLMError(f"{name}: {error!r}") from error
        try:
            choice = (completion if early else response.json())["choices"][0]
            if choice.get("finish_reason") == "length":
                raise ValueError(f"output cut off at {max_tokens} tokens")
            return _parse_json(choice["message"]["content"] or "", schema, parse)
        except (KeyError, IndexError, TypeError, ValueError) as error:
            problem = error
            log.warning("%s: unusable model output with the %s: %r", name, mode, error)
    raise LLMError(f"{name}: {problem!r}") from problem
