"""Pin all outcome evidence for a single poll on the caller's connection."""

import contextlib
import sqlite3
import typing as typ

from khufu.domain.ledger import LedgerError

if typ.TYPE_CHECKING:
    import collections.abc as cabc


@contextlib.contextmanager
def observation(db: sqlite3.Connection) -> cabc.Generator[None]:
    """Pin one read snapshot, including inside a caller's transaction.

    Yields
    ------
    None
        A window for reading the history and its classification together.

    Raises
    ------
    LedgerError
        If SQLite cannot acquire or release the snapshot.
    """
    try:
        db.execute("SAVEPOINT job_observation")
        try:
            yield
        finally:
            db.execute("RELEASE job_observation")
    except sqlite3.Error:
        message = "job observation unavailable"
        raise LedgerError(message) from None
