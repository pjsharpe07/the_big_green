"""The language models a user can pick from.

Every provider has the same small interface: say whether it is ready, list its
models, and answer a conversation using the toolbox. Conversations are plain
text turns, so the user can switch model halfway through a chat.

To add another service with an OpenAI-compatible API, add one OpenAICompatible
entry to PROVIDERS.
"""

import asyncio
import json
import os
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import ollama
import openai
from claude_agent_sdk import (
    ClaudeAgentOptions,
    ClaudeSDKError,
    ResultMessage,
    create_sdk_mcp_server,
    query,
    tool,
)

from chatbot.tools import TOOL_SPECS, Toolbox

MAX_STEPS = 15  # model calls per question, so a confused model can't loop forever


class ProviderError(Exception):
    """The model couldn't answer. The message is written for the user."""


class Provider(Protocol):
    label: str
    where: str  # tells the user where their questions go

    def problem(self) -> str | None:
        """What the user must do before this works, or None if it looks ready."""

    def models(self) -> list[str]: ...

    def answer(
        self, model: str, system: str, history: list[dict], toolbox: Toolbox
    ) -> str:
        """Answer the last turn. `history` is [{"role", "content"}, ...]."""


# --- Claude, through the Claude Agent SDK -----------------------------------


@dataclass
class Claude:
    """Uses this computer's Claude Code login, or ANTHROPIC_API_KEY if it's set.

    The login is for your own use of the app. Anthropic doesn't allow offering
    claude.ai logins in a product for other people; they need their own API key.
    """

    label: str = "Claude"
    where: str = "Questions and query results are sent to Anthropic."

    def problem(self) -> str | None:
        return None  # login problems only show up on the first question

    def models(self) -> list[str]:
        return ["claude-opus-5-6", "claude-sonnet-5-6", "claude-haiku-5-5"]

    def answer(
        self, model: str, system: str, history: list[dict], toolbox: Toolbox
    ) -> str:
        # Streamlit can leave Windows on an event loop that can't start programs.
        factory = asyncio.ProactorEventLoop if sys.platform == "win32" else None
        with asyncio.Runner(loop_factory=factory) as runner:
            return runner.run(self._answer(model, system, history, toolbox))

    async def _answer(
        self, model: str, system: str, history: list[dict], toolbox: Toolbox
    ) -> str:
        with tempfile.TemporaryDirectory() as folder:
            # A file, because Windows limits the length of a command line.
            prompt_file = Path(folder) / "system_prompt.txt"
            prompt_file.write_text(system, encoding="utf-8")
            options = ClaudeAgentOptions(
                model=model,
                system_prompt={"type": "file", "path": str(prompt_file)},
                max_turns=MAX_STEPS,
                # Only our tools: no shell, files or web, and no personal settings.
                tools=[],
                mcp_servers={"nwsl": _claude_tools(toolbox)},
                allowed_tools=[f"mcp__nwsl__{spec.name}" for spec in TOOL_SPECS],
                permission_mode="dontAsk",
                setting_sources=[],
                env={
                    "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1",
                    "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
                    "CLAUDE_CODE_SKIP_PROMPT_HISTORY": "1",
                    "ENABLE_CLAUDEAI_MCP_SERVERS": "false",
                },
            )
            result = None
            try:
                async for message in query(
                    prompt=_as_single_prompt(history), options=options
                ):
                    if isinstance(message, ResultMessage):
                        result = message
            except Exception as e:
                # The SDK also raises after a failed result, which says more.
                if result is None:
                    if isinstance(e, ClaudeSDKError):
                        raise ProviderError(f"Claude couldn't start: {e}") from e
                    raise
        if result is None:
            raise ProviderError("Claude stopped without answering.")
        if result.subtype == "error_max_turns":
            raise ProviderError(_too_many_steps())
        if result.is_error or not result.result:
            detail = result.result or result.subtype
            raise ProviderError(
                f"Claude returned an error: {detail}\n\nIf this is about signing in, "
                "log in with Claude Code or set ANTHROPIC_API_KEY."
            )
        return result.result


def _claude_tools(toolbox: Toolbox):
    def make(spec):
        @tool(spec.name, spec.description, spec.schema)
        async def handler(args: dict) -> dict:
            call = toolbox.run(spec.name, args)
            return {
                "content": [{"type": "text", "text": call.text}],
                "is_error": call.is_error,
            }

        return handler

    return create_sdk_mcp_server("nwsl", tools=[make(spec) for spec in TOOL_SPECS])


def _as_single_prompt(history: list[dict]) -> str:
    *earlier, last = history
    if not earlier:
        return last["content"]
    turns = "\n\n".join(f"[{turn['role']}]\n{turn['content']}" for turn in earlier)
    return (
        f"<conversation_so_far>\n{turns}\n</conversation_so_far>\n\n"
        f"Reply to the user's new message:\n{last['content']}"
    )


# --- OpenAI, xAI and anything else with the same API -------------------------


@dataclass
class OpenAICompatible:
    label: str
    where: str
    key_variable: str
    base_url: str | None = None

    def problem(self) -> str | None:
        if os.environ.get(self.key_variable):
            return None
        return (
            f"Set the {self.key_variable} environment variable and restart the app. "
            "This needs an API key; a chat subscription doesn't include one."
        )

    def _client(self) -> openai.OpenAI:
        return openai.OpenAI(
            api_key=os.environ[self.key_variable], base_url=self.base_url
        )

    def models(self) -> list[str]:
        try:
            return sorted(model.id for model in self._client().models.list())
        except openai.OpenAIError as e:
            raise ProviderError(f"{self.label} couldn't list its models: {e}") from e

    def answer(
        self, model: str, system: str, history: list[dict], toolbox: Toolbox
    ) -> str:
        client = self._client()
        messages: list = [{"role": "system", "content": system}, *history]
        for _ in range(MAX_STEPS):
            try:
                response = client.chat.completions.create(
                    model=model,
                    messages=messages,
                    tools=[spec.as_function() for spec in TOOL_SPECS],
                )
            except openai.OpenAIError as e:
                raise ProviderError(f"{self.label} returned an error: {e}") from e
            message = response.choices[0].message
            if not message.tool_calls:
                return _require_text(message.content)
            messages.append(message.model_dump(exclude_none=True))
            for call in message.tool_calls:
                try:
                    arguments = json.loads(call.function.arguments)
                except json.JSONDecodeError:
                    arguments = {}
                if not isinstance(arguments, dict):
                    arguments = {}
                result = toolbox.run(call.function.name, arguments)
                messages.append(
                    {"role": "tool", "tool_call_id": call.id, "content": result.text}
                )
        raise ProviderError(_too_many_steps())


# --- Ollama ------------------------------------------------------------------


@dataclass
class Ollama:
    """Uses Ollama's own API, because the OpenAI-style one can't set the context
    size. The default can be too small for our prompt, and Ollama then drops the
    start of it without an error.
    """

    label: str = "Ollama"
    where: str = "Runs on this computer with a downloaded model."
    context_tokens: int = 16_384

    def problem(self) -> str | None:
        try:
            if self.models():
                return None
        except ProviderError as e:
            return str(e)
        return "Ollama has no models yet. Download one with `ollama pull <model>`."

    def models(self) -> list[str]:
        try:
            return sorted(model.model for model in ollama.list().models)
        except (ConnectionError, ollama.ResponseError) as e:
            raise ProviderError("Ollama isn't running. Start it, then reload.") from e

    def answer(
        self, model: str, system: str, history: list[dict], toolbox: Toolbox
    ) -> str:
        messages: list = [{"role": "system", "content": system}, *history]
        for _ in range(MAX_STEPS):
            try:
                message = ollama.chat(
                    model=model,
                    messages=messages,
                    tools=[spec.as_function() for spec in TOOL_SPECS],
                    options={"num_ctx": self.context_tokens, "temperature": 0},
                ).message
            except (ConnectionError, ollama.ResponseError) as e:
                raise ProviderError(f"Ollama returned an error: {e}") from e
            if not message.tool_calls:
                return _require_text(message.content)
            messages.append(message)
            for call in message.tool_calls:
                result = toolbox.run(call.function.name, dict(call.function.arguments))
                messages.append(
                    {
                        "role": "tool",
                        "tool_name": call.function.name,
                        "content": result.text,
                    }
                )
        raise ProviderError(_too_many_steps())


def _require_text(text: str | None) -> str:
    if not text or not text.strip():
        raise ProviderError("The model sent back an empty answer. Try again.")
    return text


def _too_many_steps() -> str:
    return f"Gave up after {MAX_STEPS} steps. Try a narrower question."


PROVIDERS: list[Provider] = [
    Claude(),
    OpenAICompatible(
        label="OpenAI",
        where="Questions and query results are sent to OpenAI.",
        key_variable="OPENAI_API_KEY",
    ),
    OpenAICompatible(
        label="Grok (xAI)",
        where="Questions and query results are sent to xAI.",
        key_variable="XAI_API_KEY",
        base_url="https://api.x.ai/v1",
    ),
    Ollama(),
]
