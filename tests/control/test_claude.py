"""Reading what the Claude Agent SDK reports. No test here starts Claude."""

from __future__ import annotations

from pathlib import Path

import pytest
from claude_agent_sdk import (
    AssistantMessage,
    RateLimitEvent,
    RateLimitInfo,
    ResultMessage,
    StreamEvent,
    TextBlock,
    ToolUseBlock,
)
from pydantic import BaseModel

from cv_forge.control.agent.claude import ClaudeAgent, _Reader, _sdk_tool
from cv_forge.control.agent.port import (
    Ending,
    Order,
    Reply,
    Tool,
    Using,
    Writing,
    Wrote,
)
from cv_forge.control.conversation import Halt


def streamed(**event) -> StreamEvent:
    return StreamEvent(uuid="u", session_id="s", event=event)


def said(*blocks, error=None) -> AssistantMessage:
    return AssistantMessage(content=list(blocks), model="m", error=error)


def result(**changes) -> ResultMessage:
    base = {
        "subtype": "success",
        "duration_ms": 1,
        "duration_api_ms": 1,
        "is_error": False,
        "num_turns": 1,
        "session_id": "s",
    }
    return ResultMessage(**{**base, **changes})


def read(*messages) -> tuple[list, Ending | None]:
    reader = _Reader()
    events = [event for message in messages for event in reader.events(message)]
    return events, reader.ending


class TestReading:
    def test_text_comes_in_letters_and_then_whole(self):
        delta = {"type": "text_delta", "text": "Hel"}
        events, _ = read(
            streamed(type="content_block_delta", delta=delta),
            said(TextBlock("Hello. ")),
        )
        assert events == [Writing("Hel"), Wrote("Hello.")]

    def test_a_tool_is_named_as_the_control_center_names_it(self):
        block = {"type": "tool_use", "name": "mcp__cv__write_cv"}
        events, _ = read(
            streamed(type="content_block_start", content_block=block),
            said(ToolUseBlock(id="t", name="mcp__cv__write_cv", input={})),
        )
        assert events == [Using("write_cv")]

    @pytest.mark.parametrize(
        ("messages", "ending"),
        [
            pytest.param([result()], Ending("s"), id="done"),
            pytest.param(
                [result(is_error=True, terminal_reason="aborted_streaming")],
                Ending("s", Halt.STOPPED),
                id="stopped by the person",
            ),
            pytest.param(
                [
                    said(TextBlock("Please log in"), error="authentication_failed"),
                    result(is_error=True),
                ],
                Ending("s", Halt.SIGNED_OUT, "Please log in"),
                id="signed out",
            ),
            pytest.param(
                [
                    RateLimitEvent(
                        RateLimitInfo(status="rejected", resets_at=0), "u", "s"
                    ),
                    result(is_error=True),
                ],
                Ending("s", Halt.LIMIT, "1970-01-01T00:00:00+00:00"),
                id="limit reached",
            ),
            pytest.param(
                [
                    RateLimitEvent(RateLimitInfo(status="allowed_warning"), "u", "s"),
                    result(),
                ],
                Ending("s"),
                id="only close to the limit",
            ),
            pytest.param(
                [result(subtype="error_max_turns", is_error=True)],
                Ending("s", Halt.TOO_LONG),
                id="too many steps",
            ),
            pytest.param(
                [result(is_error=True, errors=["broken"])],
                Ending("s", Halt.FAILED, "broken"),
                id="failed",
            ),
        ],
    )
    def test_how_a_turn_ended(self, messages, ending):
        assert read(*messages)[1] == ending

    def test_a_notice_of_the_program_is_not_an_answer(self):
        events, _ = read(said(TextBlock("API Error"), error="server_error"))
        assert events == []


class Shout(BaseModel):
    word: str


async def shout(asked: Shout) -> Reply:
    return Reply(asked.word.upper(), is_refusal=asked.word == "no")


SHOUT = Tool("shout", "Say it louder.", Shout, shout, doing="Shouting")


class TestTools:
    @pytest.mark.anyio
    @pytest.mark.parametrize(
        ("arguments", "text", "is_error"),
        [({"word": "yes"}, "YES", False), ({"word": "no"}, "NO", True)],
    )
    async def test_a_refusal_is_an_error_to_the_agent(self, arguments, text, is_error):
        answer = await _sdk_tool(SHOUT).handler(arguments)
        assert answer == {
            "content": [{"type": "text", "text": text}],
            "is_error": is_error,
        }

    @pytest.mark.anyio
    async def test_arguments_that_do_not_fit_are_explained(self):
        answer = await _sdk_tool(SHOUT).handler({"words": 3})
        assert answer["is_error"] and "word" in answer["content"][0]["text"]


def test_claude_gets_the_tools_of_the_control_center_and_nothing_else(tmp_path):
    order = Order("Be brief.", "Hello", (SHOUT,), session="s")
    options = ClaudeAgent(tmp_path / "work", "some-model")._options(order)
    assert (options.tools, options.setting_sources, options.skills) == ([], [], [])
    assert options.allowed_tools == ["mcp__cv__shout"]
    assert list(options.mcp_servers) == ["cv"] and options.strict_mcp_config
    assert (options.resume, options.model) == ("s", "some-model")
    assert Path(options.system_prompt["path"]).read_text() == "Be brief."
