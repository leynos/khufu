"""Describe the ledger's closed SQLite schema.

The ledger adapter uses these declarations both to initialize storage and to
refuse schema drift on reopen. Value codecs preserve the domain vocabulary.
"""

import dataclasses as dc
import itertools
import typing as typ

from khufu.domain import ledger as model

if typ.TYPE_CHECKING:
    import sqlite3


@dc.dataclass(frozen=True, slots=True)
class _Table:
    """Static trusted SQL identifiers and relational invariants."""

    name: str
    columns: str
    key: str
    constraints: str = ""

    def ddl(self) -> str:
        """Generate the canonical migration statement.

        Returns
        -------
        str
            Exact statement stored by SQLite for schema verification.
        """
        if self.name == "events":
            return (
                "CREATE TABLE events (sequence INTEGER PRIMARY KEY, "
                "event BLOB NOT NULL UNIQUE CHECK(length(event)=32), "
                "step BLOB NOT NULL CHECK(length(step)=32) REFERENCES steps,"
                "kind INTEGER NOT NULL CHECK(kind IN (1,2))) STRICT"
            )
        fields = ", ".join(
            f"{col} BLOB NOT NULL CHECK(length({col})=32)"
            for col in self.columns.split(",")
        )
        return (
            f"CREATE TABLE {self.name} ({fields}, "
            f"PRIMARY KEY({self.key}){self.constraints}) STRICT"
        )


TABLES: dict[type[model.Record], _Table] = {
    model.Environment: _Table("environments", "environment", "environment"),
    model.Plan: _Table(
        "plans",
        "plan,environment",
        "plan,environment",
        ", FOREIGN KEY(environment) REFERENCES environments",
    ),
    model.Job: _Table(
        "jobs",
        "job,plan,environment",
        "job",
        ", UNIQUE(job,environment), FOREIGN KEY(plan,environment) REFERENCES plans",
    ),
    model.Step: _Table(
        "steps", "step,job", "step", ", FOREIGN KEY(job) REFERENCES jobs"
    ),
    model.Inventory: _Table(
        "inventories",
        "resource,environment",
        "resource,environment",
        ", FOREIGN KEY(environment) REFERENCES environments",
    ),
    model.Idempotency: _Table(
        "idempotency",
        "environment,scope,key,job",
        "environment,scope,key",
        ", FOREIGN KEY(job,environment) REFERENCES jobs(job,environment)",
    ),
    model.Event: _Table("events", "event,step", "event"),
    model.Artefact: _Table(
        "artefacts",
        "digest,event",
        "digest,event",
        ", FOREIGN KEY(event) REFERENCES events(event)",
    ),
}


CURRENT_VERSION = 11
TARGET_VERSION = 10
LOCAL_REFUSALS = (
    "CREATE TABLE local_refusals (job BLOB NOT NULL PRIMARY KEY,"
    " attempt INTEGER NOT NULL, reason TEXT NOT NULL CHECK(reason='LOCAL_ARGUMENT'),"
    " FOREIGN KEY(job,attempt) REFERENCES workers(job,attempt)) STRICT"
)
TARGET_REFUSALS = (
    "CREATE TABLE target_refusals (job BLOB NOT NULL PRIMARY KEY,"
    " attempt INTEGER NOT NULL, invocation TEXT NOT NULL CHECK(length(invocation)=32),"
    " FOREIGN KEY(job,attempt) REFERENCES workers(job,attempt)) STRICT"
)
CREATION_VERSION = 9
PLAN_VERSION = 8
CREATION_REQUESTS = (
    "CREATE TABLE creation_requests ("
    "job BLOB NOT NULL PRIMARY KEY CHECK(length(job)=32), "
    "environment BLOB NOT NULL CHECK(length(environment)=32), "
    "plan BLOB NOT NULL CHECK(length(plan)=32), "
    "key BLOB NOT NULL CHECK(length(key)=32), "
    "name BLOB NOT NULL CHECK(length(name) BETWEEN 1 AND 49), "
    "body BLOB NOT NULL CHECK(length(body) BETWEEN 1 AND 16384), "
    "UNIQUE(job,environment), "
    "FOREIGN KEY(job,environment) REFERENCES jobs(job,environment), "
    "FOREIGN KEY(plan,environment) REFERENCES plans(plan,environment)) STRICT"
)
READINESS = (
    "CREATE TABLE readiness ("
    "environment BLOB NOT NULL PRIMARY KEY CHECK(length(environment)=32), "
    "job BLOB NOT NULL UNIQUE CHECK(length(job)=32), "
    "resource BLOB NOT NULL CHECK(length(resource)=32), "
    "identity BLOB NOT NULL CHECK(length(identity) BETWEEN 1 AND 16384), "
    "FOREIGN KEY(job,environment) REFERENCES creation_requests(job,environment), "
    "FOREIGN KEY(resource,environment) REFERENCES inventories"
    "(resource,environment)) STRICT"
)
MODE_VERSION = 7
PLAN_BODIES = (
    "CREATE TABLE plan_bodies (plan BLOB NOT NULL, environment BLOB NOT NULL,"
    " body BLOB NOT NULL CHECK(length(body) BETWEEN 1 AND 1048576),"
    " PRIMARY KEY(plan,environment),"
    " FOREIGN KEY(plan,environment) REFERENCES plans) STRICT"
)
IMAGE_VERSION = 6
MODES = (
    "CREATE TABLE execution_modes (job BLOB NOT NULL PRIMARY KEY REFERENCES jobs,"
    " mode INTEGER NOT NULL CHECK(mode IN (1,2))) STRICT"
)
CONTROL_VERSION = 5
IMAGES = (
    "CREATE TABLE image_receipts (job BLOB NOT NULL REFERENCES jobs,"
    " step BLOB NOT NULL REFERENCES steps ON DELETE CASCADE,"
    " attempt BLOB PRIMARY KEY CHECK(length(attempt)=32),"
    " fingerprint TEXT NOT NULL CHECK(length(fingerprint)=64),"
    " nonce TEXT NOT NULL UNIQUE CHECK(length(nonce)=32),"
    " name TEXT NOT NULL UNIQUE CHECK(name='localhost/khufu/build:'||nonce),"
    " platform TEXT NOT NULL CHECK(length(platform) BETWEEN 1 AND 128),"
    " recipe TEXT NOT NULL CHECK(length(recipe) BETWEEN 1 AND 4096),"
    " arguments BLOB NOT NULL CHECK(length(arguments)=32),"
    " phase TEXT NOT NULL CHECK(phase IN "
    "('reserved','dispatching','failed','succeeded')),"
    " identity TEXT CHECK(length(identity)=71),"
    " exit_code INTEGER CHECK(exit_code BETWEEN 1 AND 255),"
    " CHECK(phase='failed' OR exit_code IS NULL),"
    " CHECK((phase='succeeded')=(identity IS NOT NULL))) STRICT"
)
ARTEFACT_INDEX = "CREATE INDEX artefacts_by_event ON artefacts(event,digest)"
HISTORY_VERSION = 2
WORKERS = (
    "CREATE TABLE workers (job BLOB NOT NULL REFERENCES jobs,"
    " attempt INTEGER NOT NULL CHECK(attempt BETWEEN 1 AND 9999),"
    " invocation TEXT UNIQUE CHECK(length(invocation)=32),"
    " denied INTEGER NOT NULL CHECK(denied IN (0,1)),"
    " finalized INTEGER NOT NULL CHECK(finalized IN (0,1)),"
    " result TEXT CHECK(length(result)<=16), status TEXT CHECK(length(status)<=8),"
    " CHECK(NOT denied OR invocation IS NULL),"
    " CHECK(NOT finalized OR invocation IS NOT NULL),"
    " PRIMARY KEY(job,attempt)) STRICT"
)


def _expected_schema(version: int, extension: tuple[str, ...]) -> set[str]:
    """Collect declarations for one recorded version, including its indexes.

    Returns
    -------
    set[str]
        Exact schema statements, for example an empty set for version zero.
    """
    expected = set(map(_Table.ddl, TABLES.values())) if version else set()
    if version:
        expected.add(ARTEFACT_INDEX)
    if version >= HISTORY_VERSION:
        expected.update(extension)
    additions = {
        WORKER_VERSION: (WORKERS,),
        EVENT_VERSION: (WORKER_EVENTS,),
        CONTROL_VERSION: CONTROLS,
        IMAGE_VERSION: (IMAGES,),
        MODE_VERSION: (MODES,),
        PLAN_VERSION: (PLAN_BODIES,),
        CREATION_VERSION: (CREATION_REQUESTS, READINESS),
        TARGET_VERSION: (TARGET_REFUSALS,),
        CURRENT_VERSION: (LOCAL_REFUSALS,),
    }
    for since, declarations in additions.items():
        if version >= since:
            expected.update(declarations)
    return expected


def verify(db: sqlite3.Connection, extension: tuple[str, ...]) -> int:
    """Reject alien schema objects, including triggers, before enabling WAL.

    Returns
    -------
    int
        Supported schema version.

    For example, migration retains its immediate writer reservation.
    """
    if db.in_transaction:
        return _verify_snapshot(db, extension)
    db.execute("BEGIN")
    try:
        return _verify_snapshot(db, extension)
    finally:
        db.rollback()


def _verify_snapshot(db: sqlite3.Connection, extension: tuple[str, ...]) -> int:
    """Compare the version and declarations in the same transaction.

    Returns
    -------
    int
        The schema version visible at the first read.

    Raises
    ------
    LedgerError
        If existing declarations do not match the recorded version.
    """
    version = db.execute("PRAGMA user_version").fetchone()[0]
    actual = {
        row[0]
        for row in db.execute("SELECT sql FROM sqlite_schema WHERE sql IS NOT NULL")
    }
    supported = {
        0,
        1,
        HISTORY_VERSION,
        WORKER_VERSION,
        EVENT_VERSION,
        CONTROL_VERSION,
        IMAGE_VERSION,
        MODE_VERSION,
        PLAN_VERSION,
        CREATION_VERSION,
        TARGET_VERSION,
        CURRENT_VERSION,
    }
    if version not in supported or actual != _expected_schema(version, extension):
        message = "unsupported ledger schema"
        raise model.LedgerError(message)
    return version


_WIDTH = 32


def restore_digest(stored: bytes) -> model.Digest:
    """Decode an opaque SQLite reference, for example restore_digest(row[0]).

    Returns
    -------
    model.Digest
        A previously hashed identity without a second round of hashing.

    Raises
    ------
    LedgerError
        If storage returned a malformed reference.
    """
    if type(stored) is not bytes or len(stored) != _WIDTH:
        message = "invalid ledger identity"
        raise model.LedgerError(message)
    digest = object.__new__(model.Digest)
    object.__setattr__(digest, "value", stored)
    return digest


def bind_digest(value: model.Digest) -> bytes:
    """Validate a reference before binding it.

    Returns
    -------
    bytes
        Fixed-width content identity.

    Raises
    ------
    LedgerError
        For untyped data or malformed identities.
    """
    valid = type(value) is model.Digest and type(value.value) is bytes
    if not valid or len(value.value) != _WIDTH:
        message = "invalid ledger identity"
        raise model.LedgerError(message)
    return value.value


def decode_event(row: tuple[bytes, bytes, int]) -> model.Event:
    """Decode a stored event row.

    Returns
    -------
    model.Event
        An event with immutable step identity and typed kind.
    """
    event, step, kind = row
    return model.Event(
        restore_digest(event), restore_digest(step), model.EventKind(kind)
    )


WORKER_VERSION = 3
WORKER_EVENTS = (
    "CREATE TABLE worker_events (job BLOB NOT NULL,attempt INTEGER NOT NULL,"
    "event TEXT NOT NULL CHECK(length(event)=32),PRIMARY KEY(job,attempt),"
    "FOREIGN KEY(job,attempt) REFERENCES workers(job,attempt) ON DELETE CASCADE) STRICT"
)

EVENT_VERSION = 4
CONTROLS = (
    (
        "CREATE TABLE controls (sequence INTEGER PRIMARY KEY,"
        " job BLOB NOT NULL UNIQUE,environment BLOB NOT NULL,"
        " revision BLOB NOT NULL DEFAULT(randomblob(32)) CHECK(length(revision)=32),"
        " pruned INTEGER CHECK(pruned IN (0,1)),"
        " FOREIGN KEY(job,environment) REFERENCES jobs(job,environment)) STRICT"
    ),
    "CREATE INDEX visible_jobs ON controls(job) WHERE pruned IS NOT 1",
    "CREATE INDEX environment_jobs ON controls(environment,job) WHERE pruned IS NOT 1",
)

INSTALL_CONTROLS = (
    *CONTROLS,
    "INSERT INTO controls(job,environment) SELECT job,environment FROM jobs",
)


def migrate(db: sqlite3.Connection, extension: tuple[str, ...]) -> None:
    """Recheck version under the writer lock before additive migration."""
    current = verify(db, extension)
    if current == CURRENT_VERSION:
        return
    initial = () if current else (table.ddl() for table in TABLES.values())
    for statement in itertools.chain(
        initial,
        () if current else (ARTEFACT_INDEX,),
        extension if current < HISTORY_VERSION else (),
        (WORKERS,) if current < WORKER_VERSION else (),
        (WORKER_EVENTS,) if current < EVENT_VERSION else (),
        INSTALL_CONTROLS if current < CONTROL_VERSION else (),
        (IMAGES,) if current < IMAGE_VERSION else (),
        (MODES,) if current < MODE_VERSION else (),
        (PLAN_BODIES,) if current < PLAN_VERSION else (),
        (CREATION_REQUESTS, READINESS) if current < CREATION_VERSION else (),
        (TARGET_REFUSALS,) if current < TARGET_VERSION else (),
        (LOCAL_REFUSALS,),
    ):
        db.execute(statement)
    db.execute(f"PRAGMA user_version={CURRENT_VERSION}")
