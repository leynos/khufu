"""Coordinate private SQLite ledger access and writer-only migrations."""

import contextlib
import secrets
import sqlite3
import typing as typ

from khufu.adapters import control_records, job_history, plan_records, target_records
from khufu.adapters import ledger_schema as schema
from khufu.adapters.creation_records import CreationRecords
from khufu.adapters.image_records import ImageRecords
from khufu.adapters.ledger_location import prepare
from khufu.adapters.ledger_reader import SQLiteReader
from khufu.adapters.ledger_schema import CURRENT_VERSION, bind_digest, migrate, verify
from khufu.adapters.local_starts import require_replaceable, reserve
from khufu.domain import ledger as model
from khufu.domain.plans import FrozenPlan
from khufu.domain.supervision import Attempt, Worker
from khufu.ports.ledger import Ledger

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from khufu.domain import submission
    from khufu.domain.jobs import Change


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
        For other write failures.
    LedgerBusyError
        When another writer holds the reservation.
    LedgerUniqueError
        When a primary key or unique constraint conflicts.
    """
    try:
        yield
    except sqlite3.Error as error:
        operation = f"ledger migration v{CURRENT_VERSION}" if migration else "ledger"
        if _busy(error):
            message = f"{operation} busy"
            raise model.LedgerBusyError(message) from None
        message = f"{operation} transaction failed"
        if getattr(error, "sqlite_errorcode", None) in {
            sqlite3.SQLITE_CONSTRAINT_PRIMARYKEY,
            sqlite3.SQLITE_CONSTRAINT_UNIQUE,
        }:
            raise model.LedgerUniqueError(message) from None
        raise model.LedgerError(message) from None


class _Store(SQLiteReader, ImageRecords, CreationRecords, Ledger):
    """Provide write capability only on a writer connection."""

    @_writing()
    def save_plan(self, identity: model.Plan, body: FrozenPlan) -> None:
        """Bind a verified projection inside the caller's writer transaction.

        Raises
        ------
        LedgerError
            For malformed plans or conflicts.
        """
        if type(body) is not FrozenPlan or not body.matches(identity.plan):
            message = "invalid plan body"
            raise model.LedgerError(message)
        plan_records.insert_plan(self._db, identity, body.encoding)
        if self.plan_body(identity) != body.encoding:
            message = "conflicting plan body"
            raise model.LedgerError(message)

    @_writing()
    def record(
        self, job: model.Digest, change: Change, event: model.Digest | None
    ) -> None:
        """Append a typed change to an open writer transaction."""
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

    def find_submission(
        self, request: submission.Request
    ) -> tuple[model.Job, model.Plan] | None:
        """Resolve the scoped mapping through its own job and frozen plan.

        Returns
        -------
        tuple[model.Job,model.Plan] | None
            The referenced records or no mapping.

        Raises
        ------
        LedgerReferenceError
            If storage cannot substantiate the mapping.
        """
        env = request.plan.environment
        key = self.lookup(model.Idempotency, env, request.scope, request.key)
        if key is None:
            return None
        job = self.lookup(model.Job, key.job)
        message = "broken submission reference"
        if job is None or job.environment != env:
            raise model.LedgerReferenceError(message)
        plan = self.lookup(model.Plan, job.plan, env)
        if plan is None:
            raise model.LedgerReferenceError(message)
        return job, plan

    @staticmethod
    def new_job_id() -> model.Digest:
        """Allocate a fresh identity, for example store.new_job_id().

        Returns
        -------
        model.Digest
            Independent job identity without caller-controlled components.
        """
        return model.Digest.of(secrets.token_bytes(32))

    @_writing()
    def reserve_submission(
        self, request: submission.Request, identity: model.Digest, mode: submission.Mode
    ) -> model.Job | None:
        """Store job, key and execution mode under the caller's writer lock.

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
        self._db.execute(
            "INSERT INTO execution_modes VALUES (?,?)", (bind_digest(identity), mode)
        )
        return job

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
        table = schema.TABLES[type(record)]
        columns = table.columns.split(",")
        values = tuple(bind_digest(getattr(record, col)) for col in columns)
        if isinstance(record, model.Event):
            self._db.execute(
                "INSERT INTO events(event,step,kind) VALUES (?,?,?)",
                (*values, record.kind.value),
            )
            return
        placeholders = ",".join("?" for _ in values)
        parts = ("INSERT INTO", table.name, f"VALUES ({placeholders})")
        self._db.execute(" ".join(parts), values)

        if isinstance(record, model.Job):
            control_records.register(self._db, record)

    def reserve_local_refusal(self, attempt: Attempt) -> bool:
        """Bind local evidence to the exact queued reservation.

        Returns
        -------
        bool
            Whether the attempt was eligible.
        """
        return reserve(self._db, attempt)

    @_writing()
    def save_target_refusal(self, owner: Worker) -> None:
        """Bind the refusal to a live owner, for example store.save_target_refusal(w).

        Raises
        ------
        LedgerReferenceError
            For a denied or stopped owner.
        """
        match owner:
            case Worker(denied=False, stop=None):
                target_records.save(self._db, owner)
            case _:
                message = "invalid refusal owner"
                raise model.LedgerReferenceError(message)

    def request_cancel(self, job: model.Digest) -> None:
        """Record cancellation, for example store.request_cancel(job)."""
        control_records.request_cancel(self._db, job)

    def clear_cancel(self, job: model.Digest) -> None:
        """Clear a pending request, for example store.clear_cancel(job)."""
        control_records.clear_cancel(self._db, job)

    def discard(self, job: model.Digest) -> None:
        """Prune selected job detail, for example store.discard(done)."""
        require_replaceable(self._db, job)
        control_records.discard(self._db, job)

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
        require_replaceable(self._db, worker.attempt.job)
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
        if stop and stop.event:
            self._db.execute(
                "INSERT INTO worker_events VALUES (?,?,?)",
                (bind_digest(worker.attempt.job), worker.attempt.number, stop.event),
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
        migrate(db, extension)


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
