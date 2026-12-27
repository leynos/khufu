"""Private SQLite ledger with a closed vocabulary of fixed-width references."""

import contextlib
import itertools
import secrets
import sqlite3
import typing as typ

from khufu.adapters import job_history
from khufu.adapters.control_records import ControlRecords
from khufu.adapters.image_records import ImageRecords
from khufu.adapters.ledger_location import prepare
from khufu.adapters.ledger_schema import (
    CONTROL_VERSION,
    CONTROLS,
    CURRENT_VERSION,
    HISTORY_VERSION,
    IMAGES,
    SERVICE_VERSION,
    TABLES,
    WORKERS,
    bind_digest,
    decode_event,
    verify,
)
from khufu.domain import ledger as model
from khufu.domain.ledger import Digest
from khufu.domain.supervision import Attempt, Stop, Worker

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from khufu.domain.jobs import Change
    from khufu.domain.submission import Request


class _Store(ControlRecords, ImageRecords):
    """One bounded local connection."""

    def __init__(self, db: sqlite3.Connection) -> None:
        """Retain the connection for this context only."""
        self._db = db

    @contextlib.contextmanager
    def transaction(self, *, migration: bool = False) -> cabc.Generator[None]:
        """Reserve the writer before reading, for example with store.transaction().

        Yields
        ------
        None
            An atomic write scope.

        Raises
        ------
        LedgerError
            On general transaction failure.
        LedgerBusyError
            When another writer holds the reservation.
        LedgerUniqueError
            When a unique key already exists.
        """
        try:
            with self._db:
                self._db.execute("BEGIN IMMEDIATE")
                yield
        except sqlite3.Error as error:
            code = getattr(error, "sqlite_errorcode", None)
            if code in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}:
                message = "ledger busy"
                raise model.LedgerBusyError(message) from None
            message = (
                f"ledger migration v{CURRENT_VERSION} transaction failed"
                if migration
                else "ledger transaction failed"
            )
            if code in {
                sqlite3.SQLITE_CONSTRAINT_PRIMARYKEY,
                sqlite3.SQLITE_CONSTRAINT_UNIQUE,
            }:
                raise model.LedgerUniqueError(message) from None
            raise model.LedgerError(message) from None

    def find_submission(self, request: Request) -> tuple[model.Job, model.Plan] | None:
        """Resolve the scoped mapping through its own job and frozen plan.

        Returns
        -------
        tuple[model.Job,model.Plan] | None
            The referenced records or no mapping.

        Raises
        ------
        LedgerError
            If storage cannot substantiate the mapping.
        """
        env = request.plan.environment
        key = self.lookup(model.Idempotency, env, request.scope, request.key)
        if key is None:
            return None
        job = self.lookup(model.Job, key.job)
        message = "broken submission reference"
        if job is None or job.environment != env:
            raise model.LedgerError(message)
        plan = self.lookup(model.Plan, job.plan, env)
        if plan is None:
            raise model.LedgerError(message)
        return job, plan

    @staticmethod
    def new_job_id() -> Digest:
        """Allocate a fresh identity, for example store.new_job_id().

        Returns
        -------
        Digest
            Independent job identity without caller-controlled components.
        """
        return Digest.of(secrets.token_bytes(32))

    def reserve_submission(
        self, request: Request, identity: Digest
    ) -> model.Job | None:
        """Store both halves of a reservation under the caller's writer lock.

        Returns
        -------
        Job | None
            Registered job, or None when the frozen plan is missing.
        """
        env = request.plan.environment
        if self.lookup(model.Plan, request.plan.plan, env) != request.plan:
            return None
        job = model.Job(identity, request.plan.plan, env)
        self.insert(job)
        self.insert(model.Idempotency(env, request.scope, request.key, identity))
        return job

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
        rows = self._db.execute(sql, (bind_digest(parent),))
        return tuple(kind(Digest._restore(row[0]), parent) for row in rows)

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
            When a caller supplies a relation from another scope.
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
        """
        return self._references(model.Step, job)

    def artefacts(self, event: Digest) -> tuple[model.Artefact, ...]:
        """Enumerate artefacts, for example store.artefacts(event_id).

        Returns
        -------
        tuple[model.Artefact, ...]
            All artefacts for this event in digest order.
        """
        return self._references(model.Artefact, event)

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

    def worker(self, job: Digest) -> Worker | None:
        """Read the newest attempt, for example store.worker(job).

        Returns
        -------
        Worker | None
            Typed status or no committed dispatch.
        """
        row = self._db.execute(
            "SELECT attempt,invocation,denied,finalized,result,status FROM workers "
            "WHERE job=? ORDER BY attempt DESC LIMIT 1",
            (bind_digest(job),),
        ).fetchone()
        if row is None:
            return None
        number, identity, denied, finalized, result, status = row
        stop = Stop(result, status) if finalized else None
        return Worker(Attempt(job, number), identity, stop, denied=bool(denied))

    def save_worker(self, worker: Worker) -> None:
        """Store only monotonic changes, for example store.save_worker(intent).

        Raises
        ------
        LedgerError
            For an absent writer lock or a conflicting update.
        """
        if not self._db.in_transaction:
            message = "worker transaction required"
            raise model.LedgerError(message)
        stop = worker.stop
        cursor = self._db.execute(
            "INSERT INTO workers VALUES (?,?,?,?,?,?,?) "
            "ON CONFLICT(job,attempt) DO UPDATE SET invocation=excluded.invocation,"
            " denied=excluded.denied,finalized=excluded.finalized,"
            " result=excluded.result,status=excluded.status "
            "WHERE NOT denied AND NOT finalized AND "
            "(invocation IS NULL OR invocation=excluded.invocation)",
            (
                bind_digest(worker.attempt.job),
                worker.attempt.number,
                worker.invocation,
                worker.denied,
                stop is not None,
                stop.result if stop else None,
                stop.status if stop else None,
            ),
        )
        if cursor.rowcount != 1:
            message = "conflicting worker record"
            raise model.LedgerError(message)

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
    with store.transaction(migration=True):
        _migrate(db, extension)


def _migrate(db: sqlite3.Connection, extension: tuple[str, ...]) -> None:
    """Recheck version under the writer lock before additive migration."""
    current = verify(db, extension)
    if current == CURRENT_VERSION:
        return
    initial = () if current else (table.ddl() for table in TABLES.values())
    for statement in itertools.chain(
        initial,
        extension if current < HISTORY_VERSION else (),
        (WORKERS,) if current < SERVICE_VERSION else (),
        (CONTROLS,) if current < CONTROL_VERSION else (),
        (IMAGES,),
    ):
        db.execute(statement)
    db.execute("PRAGMA user_version=5")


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
