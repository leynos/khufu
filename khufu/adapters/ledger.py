"""Coordinate SQLite access to the private ledger.

Use ledger_location to verify storage and ledger_schema for the exact table
contract. Writers initialize or migrate the database. Independent observers
verify a read-only connection and never enter a write transaction.
"""

import contextlib
import sqlite3
import typing as typ

from khufu.adapters import job_history
from khufu.adapters.ledger_location import prepare
from khufu.adapters.ledger_reader import SQLiteReader
from khufu.adapters.ledger_schema import (
    ARTEFACT_INDEX,
    CURRENT_VERSION,
    TABLES,
    bind_digest,
    verify,
)
from khufu.domain import ledger as model
from khufu.ports.ledger import Ledger

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from khufu.domain.jobs import Change
    from khufu.domain.ledger import Digest


def _busy(error: Exception) -> bool:
    """Recognize contention, including SQLite extended error codes.

    Returns
    -------
    bool
        Whether the primary code indicates a busy or locked resource.
    """
    code = getattr(error, "sqlite_errorcode", 0)
    return code & 0xFF in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}


@contextlib.contextmanager
def _writing(*, migration: bool = False) -> cabc.Generator[None]:
    """Translate only operations owned by this adapter.

    Yields
    ------
    None
        A write operation, excluding caller code.

    Raises
    ------
    LedgerError
        For contention, integrity violations or other write failures.
    """
    try:
        yield
    except sqlite3.Error as error:
        operation = f"ledger migration v{CURRENT_VERSION}" if migration else "ledger"
        reason = "busy" if _busy(error) else "transaction failed"
        message = f"{operation} {reason}"
        raise model.LedgerError(message) from None


class _Store(SQLiteReader, Ledger):
    """Provide write capability only on a writer connection."""

    @_writing()
    def record(self, job: Digest, change: Change, event: Digest | None) -> None:
        """Append a change that the stored job history permits."""
        job_history.record(self._db, job, change, event)

    @contextlib.contextmanager
    def transaction(self, *, migration: bool = False) -> cabc.Generator[None]:
        """Reserve the writer before reading, for example with store.transaction().

        Yields
        ------
        None
            An atomic write scope.

        Contention and integrity failures propagate LedgerError.
        """
        with _writing(migration=migration):
            self._db.execute("BEGIN IMMEDIATE")
        try:
            yield
            with _writing(migration=migration):
                self._db.commit()
        finally:
            if self._db.in_transaction:
                with _writing(migration=migration):
                    self._db.rollback()

    @_writing()
    def insert(self, record: model.Record) -> None:
        """Insert a typed record, for example store.insert(environment).

        Raises
        ------
        LedgerError
            If the caller omitted a transaction.
        """
        if not self._db.in_transaction:
            message = "ledger transaction required"
            raise model.LedgerError(message)
        table = TABLES[type(record)]
        values = tuple(
            bind_digest(getattr(record, col)) for col in table.columns.split(",")
        )
        if isinstance(record, model.Event):
            self._db.execute(
                "INSERT INTO events(event,step,kind) VALUES (?,?,?)",
                (*values, record.kind.value),
            )
            return
        placeholders = ",".join("?" for _ in values)
        self._db.execute(
            " ".join(("INSERT INTO", table.name, f"VALUES ({placeholders})")), values
        )


def _configure(db: sqlite3.Connection, store: _Store) -> None:
    """Verify policy and migrate supported ledgers atomically.

    Raises
    ------
    LedgerError
        When a required SQLite guarantee is unavailable.
    """
    extension = (job_history.HISTORY, job_history.INDEX)
    version = verify(db, extension)
    if db.execute("PRAGMA journal_mode=WAL").fetchone() != ("wal",):
        message = "unsupported ledger settings"
        raise model.LedgerError(message)
    db.execute("PRAGMA synchronous=FULL")
    if version == CURRENT_VERSION:
        return
    with store.transaction(migration=True), _writing(migration=True):
        _migrate(db, extension)


def _migrate(db: sqlite3.Connection, extension: tuple[str, ...]) -> None:
    """Recheck version under the writer lock before additive migration."""
    current = verify(db, extension)
    if current == CURRENT_VERSION:
        return
    if not current:
        for table in TABLES.values():
            db.execute(table.ddl())
        db.execute(ARTEFACT_INDEX)
    for statement in extension:
        db.execute(statement)
    db.execute("PRAGMA user_version=2")


@contextlib.contextmanager
def _opening() -> cabc.Generator[None]:
    """Translate only setup failures before control passes to the caller.

    Yields
    ------
    None
        A bounded adapter-owned operation.

    Raises
    ------
    LedgerError
        On storage or SQLite failure.
    """
    try:
        yield
    except (OSError, sqlite3.Error) as error:
        message = "ledger busy" if _busy(error) else "ledger unavailable"
        raise model.LedgerError(message) from None


@contextlib.contextmanager
def _connection(directory: Path, *, create: bool) -> cabc.Generator[sqlite3.Connection]:
    """Open only a verified local database and bound setup failures.

    Yields
    ------
    sqlite3.Connection
        SQLite connection with the requested access.

    Raises
    ------
    LedgerError
        When opening fails or foreign keys cannot be enabled.
    """
    with _opening():
        path = prepare(directory, create=create)
        uri = path.as_uri() + ("?mode=rw" if create else "?mode=ro")
        db = sqlite3.connect(uri, uri=True, timeout=0.5, isolation_level=None)
    with contextlib.closing(db):
        with _opening():
            db.execute("PRAGMA foreign_keys=ON")
            if db.execute("PRAGMA foreign_keys").fetchone() != (1,):
                message = "unsupported ledger settings"
                raise model.LedgerError(message)
        yield db


@contextlib.contextmanager
def ledger(directory: Path) -> cabc.Generator[_Store]:
    """Open a transactional writer, for example with ledger(state) as store.

    Yields
    ------
    _Store
        An initialized ledger connection.

    Unsafe storage and database failures propagate LedgerError.
    """
    with _connection(directory, create=True) as db:
        store = _Store(db)
        with _opening():
            _configure(db, store)
        yield store


@contextlib.contextmanager
def read_ledger(directory: Path) -> cabc.Generator[SQLiteReader]:
    """Read committed state, for example with read_ledger(state) as reader.

    Yields
    ------
    SQLiteReader
        Queries on a read-only connection with no migration capability.

    Raises
    ------
    LedgerError
        On missing, unsupported or unavailable storage.
    """
    with _connection(directory, create=False) as db:
        with _opening():
            version = verify(db, (job_history.HISTORY, job_history.INDEX))
            mode = db.execute("PRAGMA journal_mode").fetchone()
        if version != CURRENT_VERSION or mode != ("wal",):
            message = "unsupported ledger settings"
            raise model.LedgerError(message)
        yield SQLiteReader(db)
