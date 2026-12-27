"""Coordinate SQLite access to the private ledger.

Use ledger_location to verify storage and ledger_schema for the exact table
contract. Writers initialize or migrate the database. Independent observers
verify a read-only connection and never enter a write transaction.
"""

import contextlib
import sqlite3
import typing as typ

from khufu.adapters.ledger_location import prepare
from khufu.adapters.ledger_schema import (
    ARTEFACT_INDEX,
    TABLES,
    bind_digest,
    decode_event,
    restore_digest,
    verify,
)
from khufu.domain import ledger as model
from khufu.ports.ledger import LedgerWriter

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from khufu.domain.ledger import Digest


class _Reader:
    """Typed queries shared by observers and transactional writers."""

    def __init__(self, db: sqlite3.Connection) -> None:
        """Retain the connection for this context only."""
        self._db = db

    def _query(self, sql: str, values: tuple[bytes, ...]) -> list[tuple]:
        """Translate failures while SQLite is reading the result.

        Returns
        -------
        list[tuple]
            Rows materialized before leaving the storage boundary.

        Raises
        ------
        LedgerError
            If the query or row retrieval fails.
        """
        try:
            return self._db.execute(sql, values).fetchall()
        except sqlite3.Error:
            message = "ledger query failed"
            raise model.LedgerError(message) from None

    def lookup[T: model.Record](self, kind: type[T], *identity: Digest) -> T | None:
        """Find a row, for example store.lookup(Environment, digest).

        Returns
        -------
        T | None
            A typed record if present.

        Invalid references or unavailable storage propagate LedgerError.
        """
        table = TABLES[kind]
        clause = " AND ".join(f"{col}=?" for col in table.key.split(","))
        rows = self._query(
            " ".join(("SELECT * FROM", table.name, "WHERE", clause)),
            tuple(map(bind_digest, identity)),
        )
        if not rows:
            return None
        (row,) = rows
        if kind is model.Event:
            return typ.cast("T", decode_event(row[1:]))
        return kind(*(restore_digest(part) for part in row))

    def _references[T: (model.Plan, model.Inventory, model.Step, model.Artefact)](
        self, kind: type[T], parent: Digest
    ) -> tuple[T, ...]:
        """Read a two-digest relation using its closed table declaration.

        Returns
        -------
        tuple[T, ...]
            Records matching the parent in stable child order.
        """
        table = TABLES[kind]
        child, owner = table.columns.split(",")
        sql = " ".join((
            "SELECT",
            child,
            "FROM",
            table.name,
            "WHERE",
            owner,
            "=? ORDER BY 1",
        ))
        rows = self._query(sql, (bind_digest(parent),))
        return tuple(kind(restore_digest(row[0]), parent) for row in rows)

    def owned[T: (model.Plan, model.Inventory)](
        self, kind: type[T], environment: Digest
    ) -> tuple[T, ...]:
        """Enumerate scoped references, for example store.owned(Plan, owner).

        Returns
        -------
        tuple[T, ...]
            Plans or resources in digest order.

        Raises
        ------
        LedgerError
            On invalid relations, malformed references or unavailable storage.
        """
        if kind not in {model.Plan, model.Inventory}:
            message = "invalid environment relation"
            raise model.LedgerError(message)
        return self._references(kind, environment)

    def steps(self, job: Digest) -> tuple[model.Step, ...]:
        """Enumerate steps, for example store.steps(job_id).

        Returns
        -------
        tuple[model.Step, ...]
            All steps for this job in digest order.

        Invalid references or unavailable storage propagate LedgerError.
        """
        return self._references(model.Step, job)

    def artefacts(self, event: Digest) -> tuple[model.Artefact, ...]:
        """Enumerate artefacts, for example store.artefacts(event_id).

        Returns
        -------
        tuple[model.Artefact, ...]
            All artefacts for this event in digest order.

        Invalid references or unavailable storage propagate LedgerError.
        """
        return self._references(model.Artefact, event)

    def events(self, job: Digest) -> tuple[model.Event, ...]:
        """Read a job history, for example store.events(job.job).

        Returns
        -------
        tuple[model.Event,...]
            Intent and outcome records in commit order.

        Invalid references or unavailable storage propagate LedgerError.
        """
        rows = self._query(
            "SELECT event,events.step,kind FROM events "
            "JOIN steps USING(step) WHERE job=? ORDER BY sequence",
            (bind_digest(job),),
        )
        return tuple(decode_event(row) for row in rows)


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
        operation = "ledger migration v1" if migration else "ledger"
        reason = "busy" if _busy(error) else "transaction failed"
        message = f"{operation} {reason}"
        raise model.LedgerError(message) from None


class _Store(_Reader, LedgerWriter):
    """Provide write capability only on a writer connection."""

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
    """Verify policy and migrate only an empty ledger.

    Raises
    ------
    LedgerError
        When a required SQLite guarantee is unavailable.
    """
    version = verify(db)
    if db.execute("PRAGMA journal_mode=WAL").fetchone() != ("wal",):
        message = "unsupported ledger settings"
        raise model.LedgerError(message)
    db.execute("PRAGMA synchronous=FULL")
    if version:
        return
    with store.transaction(migration=True), _writing(migration=True):
        if not verify(db):
            for table in TABLES.values():
                db.execute(table.ddl())
            db.execute(ARTEFACT_INDEX)
            db.execute("PRAGMA user_version=1")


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
def read_ledger(directory: Path) -> cabc.Generator[_Reader]:
    """Read committed state, for example with read_ledger(state) as reader.

    Yields
    ------
    _Reader
        Queries on a read-only connection with no migration capability.

    Raises
    ------
    LedgerError
        On missing, unsupported or unavailable storage.
    """
    with _connection(directory, create=False) as db:
        with _opening():
            version = verify(db)
            mode = db.execute("PRAGMA journal_mode").fetchone()
        if not version or mode != ("wal",):
            message = "unsupported ledger settings"
            raise model.LedgerError(message)
        yield _Reader(db)
