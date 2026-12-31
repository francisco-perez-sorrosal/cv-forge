"""How a command joins `cv-forge`, and how it stops."""

from __future__ import annotations

import argparse

# What a command's `add_to` adds itself to.
type Commands = argparse._SubParsersAction[argparse.ArgumentParser]


class CommandError(Exception):
    """Stops a command: what to tell the person, and the exit code."""

    def __init__(self, message: str, *, exit_code: int = 2) -> None:
        super().__init__(message)
        self.exit_code = exit_code
