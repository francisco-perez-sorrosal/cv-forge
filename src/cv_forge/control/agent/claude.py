"""Run a turn with Claude, through the Claude Agent SDK.

It uses whatever login the `claude` program has on this machine. The session is
closed off: no built-in tool, no setting, skill, memory or MCP server of the
machine reaches it, only the tools of the control center.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    ClaudeSDKError,
    CLINotFoundError,
    RateLimitEvent,
    ResultMessage,
    SdkMcpTool,
    StreamEvent,
    TextBlock,
    create_sdk_mcp_server,
)
from pydantic import ValidationError

from cv_forge.control.agent.port import (
    Ending,
    Event,
    Order,
    SessionLostError,
    Tool,
    Using,
    Writing,
    Wrote,
)
from cv_forge.control.conversation import Halt

SERVER = "cv"
_TOOL_PREFIX = f"mcp__{SERVER}__"
MOST_STEPS = 16
_LOST_SESSION = "No conversation found"
_log = logging.getLogger(__name__)
_HALTS = {
    "authentication_failed": Halt.SIGNED_OUT,
    "billing_error": Halt.LIMIT,
    "rate_limit": Halt.LIMIT,
}


class ClaudeAgent:
    def __init__(self, workplace: Path, model: str | None = None) -> None:
        """*workplace* is an empty folder of its own: Claude is started there."""
        workplace.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._workplace = workplace
        self._model = model

    async def turn(self, order: Order, hear: Callable[[Event], None]) -> Ending:
        reader = _Reader()
        try:
            async with ClaudeSDKClient(options=self._options(order)) as client:
                await client.query(order.message)
                stopping = asyncio.create_task(_interrupt_on(order.stop, client))
                try:
                    async for message in client.receive_response():
                        for event in reader.events(message):
                            hear(event)
                finally:
                    stopping.cancel()
        except CLINotFoundError:
            return Ending(order.session, Halt.FAILED, "Claude Code is not installed.")
        except ClaudeSDKError as error:
            if reader.ending is None:
                if order.session and _LOST_SESSION in str(error):
                    raise SessionLostError from error
                return Ending(order.session, Halt.FAILED, str(error))
        if reader.ending is None:
            return Ending(order.session, Halt.FAILED, "Claude stopped without a word.")
        if order.session and _LOST_SESSION in reader.ending.detail:
            raise SessionLostError
        return reader.ending

    def _options(self, order: Order) -> ClaudeAgentOptions:
        tools = [_sdk_tool(tool) for tool in order.tools]
        return ClaudeAgentOptions(
            tools=[],
            allowed_tools=[_TOOL_PREFIX + tool.name for tool in order.tools],
            mcp_servers={SERVER: create_sdk_mcp_server(SERVER, tools=tools)},
            strict_mcp_config=True,
            setting_sources=[],
            skills=[],
            # A file, because a command line has no room for the whole CV data.
            system_prompt={"type": "file", "path": str(self._written(order))},
            model=self._model,
            resume=order.session,
            cwd=self._workplace,
            max_turns=MOST_STEPS,
            stderr=_log.debug,
            include_partial_messages=True,
            env={
                "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
                "ENABLE_CLAUDEAI_MCP_SERVERS": "false",
            },
        )

    def _written(self, order: Order) -> Path:
        digest = hashlib.sha256(order.instructions.encode()).hexdigest()[:12]
        path = self._workplace / f"instructions-{digest}.md"
        if not path.exists():
            path.write_text(order.instructions, encoding="utf-8")
        return path


async def _interrupt_on(stop: asyncio.Event, client: ClaudeSDKClient) -> None:
    await stop.wait()
    await client.interrupt()


def _sdk_tool(tool: Tool[Any]) -> SdkMcpTool[Any]:
    async def run(arguments: dict[str, Any]) -> dict[str, Any]:
        try:
            parsed = tool.arguments.model_validate(arguments)
        except ValidationError as error:
            return _answer(f"Not understood: {error}", is_error=True)
        reply = await tool.run(parsed)
        return _answer(reply.text, is_error=reply.is_refusal)

    return SdkMcpTool(
        name=tool.name,
        description=tool.description,
        input_schema=tool.arguments.model_json_schema(),
        handler=run,
    )


def _answer(text: str, *, is_error: bool) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "is_error": is_error}


class _Reader:
    """Turns the SDK's messages into events, and the last into an ending."""

    def __init__(self) -> None:
        self.ending: Ending | None = None
        self._halt: Halt | None = None
        self._detail = ""

    def events(self, message: object) -> Iterator[Event]:
        match message:
            case StreamEvent(event=event):
                yield from _streamed(event)
            case AssistantMessage(error=None, content=blocks):
                for block in blocks:
                    if isinstance(block, TextBlock) and block.text.strip():
                        yield Wrote(block.text.strip())
            case AssistantMessage(error=error, content=blocks):
                # Its text is the program's own notice, not an answer.
                self._halt = _HALTS.get(str(error), Halt.FAILED)
                self._detail = self._detail or " ".join(
                    b.text for b in blocks if isinstance(b, TextBlock)
                )
            case RateLimitEvent(rate_limit_info=limit) if limit.status == "rejected":
                self._halt = Halt.LIMIT
                if limit.resets_at is not None:
                    opens = datetime.fromtimestamp(limit.resets_at, UTC)
                    self._detail = opens.isoformat()
            case ResultMessage():
                self.ending = self._end(message)

    def _end(self, result: ResultMessage) -> Ending:
        session = result.session_id
        if (result.terminal_reason or "").startswith("aborted"):
            return Ending(session, Halt.STOPPED)
        if self._halt:
            return Ending(session, self._halt, self._detail)
        if result.subtype == "error_max_turns":
            return Ending(session, Halt.TOO_LONG)
        if result.is_error:
            said = "; ".join(result.errors or []) or result.result or result.subtype
            return Ending(session, Halt.FAILED, said)
        return Ending(session)


def _streamed(event: dict[str, Any]) -> Iterator[Event]:
    match event:
        case {
            "type": "content_block_delta",
            "delta": {"type": "text_delta", "text": text},
        }:
            yield Writing(text)
        case {
            "type": "content_block_start",
            "content_block": {"type": "tool_use", "name": name},
        }:
            yield Using(str(name).removeprefix(_TOOL_PREFIX))
