"""Prove that the image read-only witness detects real committed changes."""

import sqlite3
import typing as typ
from contextlib import closing

import pytest

from tests.image_fixture import observe_reopen

if typ.TYPE_CHECKING:
    from pathlib import Path


def _commit(writer: sqlite3.Connection) -> None:
    """Make the independent control visible to the observing connection."""
    inserted = writer.execute("INSERT INTO witness VALUES (?)", (2,))
    assert inserted.rowcount == 1, "The writer must insert one witness"
    writer.commit()


def test_observer_commit_boundary(tmp_path: Path) -> None:
    """A rolled-back write is invisible, but a committed write must trip the guard."""
    with closing(sqlite3.connect(tmp_path / "ledger.db")) as writer:
        writer.execute("CREATE TABLE witness (attempt INTEGER)")
        with observe_reopen(tmp_path):
            writer.execute("INSERT INTO witness VALUES (1)")
            writer.rollback()
        with (
            pytest.raises(AssertionError, match="Reopening changed the durable ledger"),
            observe_reopen(tmp_path),
        ):
            _commit(writer)
        rows = writer.execute("SELECT attempt FROM witness").fetchall()
        assert rows == [(2,)], "The independent writer did not commit the control"
