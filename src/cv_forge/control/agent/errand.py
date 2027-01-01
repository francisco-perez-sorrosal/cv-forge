"""One thing for the agent to do, in one go and without a conversation."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from pydantic import BaseModel

from cv_forge.control.agent.port import Agent, Order, Reply, Tool
from cv_forge.control.conversation import Halt, Halted


async def do_errand(
    agent: Agent, instructions: str, message: str, tool: Tool[Any], *, undone: str
) -> Halted | None:
    """None once *tool* took what it was given. *undone* says that it never was."""
    is_done = False

    async def run(arguments: BaseModel) -> Reply:
        nonlocal is_done
        reply = await tool.run(arguments)
        is_done = is_done or not reply.is_refusal
        return reply

    order = Order(instructions, message, (replace(tool, run=run),), session=None)
    ending = await agent.turn(order, lambda _: None)
    if is_done:
        return None
    if ending.halt:
        return Halted(why=ending.halt, detail=ending.detail)
    return Halted(why=Halt.FAILED, detail=undone)
