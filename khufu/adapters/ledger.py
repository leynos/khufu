"""Private SQLite ledger with a closed vocabulary of fixed-width references."""

import contextlib
import itertools
import sqlite3
import typing as typ

from khufu.adapters import job_history
from khufu.adapters.ledger_location import prepare
from khufu.adapters.ledger_schema import (
    CURRENT_VERSION,
    TABLES,
    bind_digest,
    decode_event,
    verify,
)
from khufu.domain import ledger as model
from khufu.domain.ledger import Digest

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from khufu.domain.jobs import Change


class _Store:
    """One bounded local connection."""

    def __init__(self, db: sqlite3.Connection) -> None:
        """Retain the connection for this context only."""
        self._db = db

    @contextlib.contextmanager
    def transaction(self) -> cabc.Generator[None]:
        """Reserve the writer before reading, for example with store.transaction().

        Yields
        ------
        None
            An atomic write scope.

        Raises
        ------
        LedgerError
            On contention or integrity failure.
        """
        try:
            with self._db:
                self._db.execute("BEGIN IMMEDIATE")
                yield
        except sqlite3.Error as error:
            if error.sqlite_errorcode in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}:
                message = "ledger busy"
                raise model.LedgerError(message) from None
            message = "ledger transaction failed"
            raise model.LedgerError(message) from None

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

    def lookup[T: model.Record](self, kind: type[T], *identity: Digest) -> T | None:
        """Find a row, for example store.lookup(Environment, digest).

        Returns
        -------
        T | None
            A typed record if present.
        """
        table = TABLES[kind]
        clause = " AND ".join(f"{col}=?" for col in table.key.split(","))
        row = self._db.execute(
            " ".join(("SELECT * FROM", table.name, "WHERE", clause)),
            tuple(map(bind_digest, identity)),
        ).fetchone()
        if row is None:
            return None
        if kind is model.Event:
            return typ.cast("T", decode_event(row[1:]))
        return kind(*(Digest._restore(part) for part in row))

    def owned[T: (model.Plan, model.Inventory)](
        self, kind: type[T], environment: Digest
    ) -> tuple[T, ...]:
        """Enumerate scoped references, for example store.owned(Plan, owner).

        Returns
        -------
        tuple[T, ...]
            Plans or resources in digest order.
        """
        sql = (
            "SELECT plan FROM plans WHERE environment=? ORDER BY 1"
            if kind is model.Plan
            else "SELECT resource FROM inventories WHERE environment=? ORDER BY 1"
        )
        rows = self._db.execute(sql, (bind_digest(environment),))
        return tuple(kind(Digest._restore(row[0]), environment) for row in rows)

    def events(self, job: Digest) -> tuple[model.Event, ...]:
        """Read a job history, for example store.events(job.job).

        Returns
        -------
        tuple[model.Event,...]
            Intent and outcome records in commit order.
        """
        rows = self._db.execute(
            "SELECT event,events.step,kind FROM events "
            "JOIN steps USING(step) WHERE job=? ORDER BY sequence",
            (bind_digest(job),),
        )
        return tuple(decode_event(row) for row in rows)

    def record(self, job: Digest, change: Change, event: Digest | None) -> None:
        """Append a typed change to an open writer transaction."""
        job_history.record(self._db, job, change, event)

    def history(self, job: Digest) -> tuple[Change, ...]:
        """Read typed changes in order.

        Returns
        -------
        tuple[Change,...]
            The immutable replay sequence.
        """
        return job_history.history(self._db, job)


def _configure(db: sqlite3.Connection, store: _Store) -> None:
    """Verify policy and migrate supported ledgers atomically.

    Raises
    ------
    LedgerError
        When a required SQLite guarantee is unavailable.
    """
    extension = (job_history.HISTORY, job_history.INDEX)
    version = verify(db, extension)
    db.execute("PRAGMA foreign_keys=ON")
    if db.execute("PRAGMA foreign_keys").fetchone() != (1,) or db.execute(
        "PRAGMA journal_mode=WAL"
    ).fetchone() != ("wal",):
        message = "unsupported ledger settings"
        raise model.LedgerError(message)
    db.execute("PRAGMA synchronous=FULL")
    if version == CURRENT_VERSION:
        return
    with store.transaction():
        _migrate(db, extension)


def _migrate(db: sqlite3.Connection, extension: tuple[str, ...]) -> None:
    """Recheck version under the writer lock before additive migration."""
    current = verify(db, extension)
    if current == CURRENT_VERSION:
        return
    initial = () if current else (table.ddl() for table in TABLES.values())
    for statement in itertools.chain(initial, extension):
        db.execute(statement)
    db.execute("PRAGMA user_version=2")


@contextlib.contextmanager
def ledger(directory: Path) -> cabc.Generator[_Store]:
    """Open private storage, for example with ledger(ledger_directory()) as store.

    Yields
    ------
    _Store
        An initialized ledger connection.

    Raises
    ------
    LedgerError
        On unsafe storage or database failure.
    """
    try:
        path = prepare(directory)
        with contextlib.closing(
            sqlite3.connect(path, timeout=0.5, isolation_level=None)
        ) as db:
            store = _Store(db)
            _configure(db, store)
            yield store
    except OSError, sqlite3.Error:
        message = "ledger unavailable"
        raise model.LedgerError(message) from None
