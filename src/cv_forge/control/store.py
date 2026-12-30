"""Offers, drafts, conversations and finds on disk, in one SQLite file.

The only module that speaks SQL. Versions of a CV and messages are only ever
added: undoing moves a pointer, so nothing a person wrote is lost.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel

from cv_forge.control.conversation import MESSAGE, Author, Message
from cv_forge.control.finder.find import Find
from cv_forge.control.links import Link
from cv_forge.control.offer import Frozen, Offer, Requirement
from cv_forge.control.tailored import TailoredCv

# What each version of the file adds to the one before.
_STEPS = (
    """
    CREATE TABLE desks (id TEXT PRIMARY KEY, desk TEXT NOT NULL);
    CREATE TABLE revisions (
        desk TEXT NOT NULL REFERENCES desks (id) ON DELETE CASCADE,
        number INTEGER NOT NULL,
        revision TEXT NOT NULL,
        PRIMARY KEY (desk, number)
    );
    CREATE TABLE messages (
        desk TEXT NOT NULL REFERENCES desks (id) ON DELETE CASCADE,
        number INTEGER NOT NULL,
        message TEXT NOT NULL,
        PRIMARY KEY (desk, number)
    );
    """,
    """
    CREATE TABLE finds (id TEXT PRIMARY KEY, find TEXT NOT NULL);
    CREATE TABLE notes (name TEXT PRIMARY KEY, note TEXT NOT NULL);
    """,
    """
    UPDATE finds SET find = json_set(find, '$.standing', 'kept')
    WHERE find ->> '$.standing' = 'later'
    OR find ->> '$.standing' = 'open' AND json_array_length(find, '$.requirements');
    """,
)
SCHEMA_VERSION = len(_STEPS)


class Revision(Frozen):
    """One version of the CV. The first has no parent."""

    number: int
    parent: int | None
    by: Author
    at: datetime
    cv: TailoredCv


class Approval(Frozen):
    revision: int
    at: datetime
    # Where the files of that day are, under this offer.
    folder: str


class Desk(Frozen):
    """An offer being worked on: everything about it that is not a list."""

    offer: Offer
    requirements: tuple[Requirement, ...] = ()
    # Quotes of the requirements that decide the job, in the person's judgment.
    decisive: tuple[str, ...] = ()
    # Quotes of the requirements the person looked at and settled.
    settled: tuple[str, ...] = ()
    # Sentences of a summary the person vouched for, word for word.
    vouched: frozenset[str] = frozenset()
    current: int = 1
    # The version `redo` goes to, while nothing new has been written.
    undone: tuple[int, ...] = ()
    approval: Approval | None = None
    links: tuple[Link, ...] = ()
    applied_at: datetime | None = None
    # The approval that stood when the person applied: what the company got.
    sent: Approval | None = None
    archived_at: datetime | None = None
    # The agent's own name for this conversation, to take it up again.
    session: str | None = None

    def link(self, app: str) -> Link | None:
        return next((link for link in self.links if link.app == app), None)

    def with_link(self, link: Link) -> Desk:
        """This desk with *link* in the place of the one with its name."""
        others = tuple(other for other in self.links if other.app != link.app)
        return self.model_copy(update={"links": (*others, link)})


class Store:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        # Created here, so that nobody else can read it at any moment.
        path.touch(mode=0o600, exist_ok=True)
        self._db = sqlite3.connect(path, autocommit=True)
        self._db.execute("PRAGMA journal_mode = WAL")
        self._db.execute("PRAGMA foreign_keys = ON")
        self._prepare()

    def close(self) -> None:
        self._db.close()

    @contextmanager
    def together(self) -> Iterator[None]:
        """What is written inside is written whole or not at all."""
        self._db.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self._db.execute("ROLLBACK")
            raise
        self._db.execute("COMMIT")

    # --- Desks ---

    def desks(self) -> list[Desk]:
        rows = self._db.execute("SELECT desk FROM desks ORDER BY rowid DESC")
        return [Desk.model_validate_json(desk) for (desk,) in rows]

    def desk(self, desk_id: str) -> Desk | None:
        query = "SELECT desk FROM desks WHERE id = ?"
        row = self._db.execute(query, (desk_id,)).fetchone()
        return Desk.model_validate_json(row[0]) if row else None

    def save_desk(self, desk: Desk) -> None:
        self._db.execute(
            "INSERT INTO desks (id, desk) VALUES (?, ?) "
            "ON CONFLICT (id) DO UPDATE SET desk = excluded.desk",
            (desk.offer.id, desk.model_dump_json()),
        )

    # --- Versions of the CV ---

    def revision(self, desk_id: str, number: int) -> Revision:
        query = "SELECT revision FROM revisions WHERE desk = ? AND number = ?"
        row = self._db.execute(query, (desk_id, number)).fetchone()
        if row is None:
            raise KeyError(f"{desk_id} has no version {number}")
        return Revision.model_validate_json(row[0])

    def add_revision(
        self, desk_id: str, cv: TailoredCv, by: Author, at: datetime, parent: int | None
    ) -> Revision:
        number = self._next("revisions", desk_id)
        revision = Revision(number=number, parent=parent, by=by, at=at, cv=cv)
        self._db.execute(
            "INSERT INTO revisions (desk, number, revision) VALUES (?, ?, ?)",
            (desk_id, number, revision.model_dump_json()),
        )
        return revision

    # --- Messages ---

    def messages(self, desk_id: str) -> list[Message]:
        query = "SELECT message FROM messages WHERE desk = ? ORDER BY number"
        rows = self._db.execute(query, (desk_id,))
        return [MESSAGE.validate_json(message) for (message,) in rows]

    def add_message(self, desk_id: str, message: Message) -> None:
        number = self._next("messages", desk_id)
        self._db.execute(
            "INSERT INTO messages (desk, number, message) VALUES (?, ?, ?)",
            (desk_id, number, MESSAGE.dump_json(message).decode()),
        )

    # --- What the finder brought ---

    def finds(self) -> list[Find]:
        rows = self._db.execute("SELECT find FROM finds")
        return [Find.model_validate_json(find) for (find,) in rows]

    def save_find(self, find: Find) -> None:
        self._db.execute(
            "INSERT INTO finds (id, find) VALUES (?, ?) "
            "ON CONFLICT (id) DO UPDATE SET find = excluded.find",
            (find.posting.id, find.model_dump_json()),
        )

    def drop_find(self, find_id: str) -> None:
        self._db.execute("DELETE FROM finds WHERE id = ?", (find_id,))

    def note[Note: BaseModel](self, kind: type[Note]) -> Note | None:
        """The one value of *kind* there is, such as what to look for."""
        query = "SELECT note FROM notes WHERE name = ?"
        row = self._db.execute(query, (kind.__name__,)).fetchone()
        return kind.model_validate_json(row[0]) if row else None

    def save_note(self, note: BaseModel) -> None:
        self._db.execute(
            "INSERT INTO notes (name, note) VALUES (?, ?) "
            "ON CONFLICT (name) DO UPDATE SET note = excluded.note",
            (type(note).__name__, note.model_dump_json()),
        )

    def _next(self, table: str, desk_id: str) -> int:
        query = f"SELECT coalesce(max(number), 0) + 1 FROM {table} WHERE desk = ?"
        return self._db.execute(query, (desk_id,)).fetchone()[0]

    def _prepare(self) -> None:
        """Make the file, or bring an older one up to date and lose nothing."""
        (found,) = self._db.execute("PRAGMA user_version").fetchone()
        if found > SCHEMA_VERSION:
            raise RuntimeError(
                f"the control center's data is version {found}; this program "
                f"reads version {SCHEMA_VERSION}"
            )
        if found == SCHEMA_VERSION:
            return
        with self.together():
            for step in _STEPS[found:]:
                for statement in filter(str.strip, step.split(";")):
                    self._db.execute(statement)
            self._db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
