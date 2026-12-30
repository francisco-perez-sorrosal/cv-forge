"""What a conversation about an offer is made of, in the order it happened."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field, TypeAdapter

from cv_forge.control.offer import Frozen


class Author(StrEnum):
    YOU = "you"
    CLAUDE = "claude"


class Said(Frozen):
    kind: Literal["said"] = "said"
    by: Author
    text: str
    # The statement the person was pointing at.
    about: str | None = None


class ReadTheOffer(Frozen):
    """The agent listed what the offer asks for."""

    kind: Literal["read"] = "read"


class Changed(Frozen):
    """A new version of the CV; what changed is read from the versions."""

    kind: Literal["changed"] = "changed"
    by: Author
    revision: int
    because: str = ""


class HandOver(StrEnum):
    """The ways a finished CV leaves the control center."""

    FILES = "files"
    PRIVATE_LINK = "private_link"
    PUBLIC_LINK = "public_link"


class Offered(Frozen):
    """The agent put the last step in front of the person, who takes it."""

    kind: Literal["offered"] = "offered"
    way: HandOver


class Halt(StrEnum):
    STOPPED = "stopped"
    SIGNED_OUT = "signed_out"
    LIMIT = "limit"
    TOO_LONG = "too_long"
    FAILED = "failed"


class Halted(Frozen):
    """A turn that ended before its end."""

    kind: Literal["halted"] = "halted"
    why: Halt
    detail: str = ""


Message = Annotated[
    Said | ReadTheOffer | Changed | Offered | Halted, Field(discriminator="kind")
]
MESSAGE: TypeAdapter[Message] = TypeAdapter(Message)
