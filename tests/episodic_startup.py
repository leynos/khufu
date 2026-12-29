"""Test-only durable receipts for the three Episodic bootstrap objects.

The driver owns a private test directory and serializes access under its
environment lock. Never store manifest bytes, client configuration or output.
Each creation has a committed intent and a separate UID acknowledgement.
"""

import contextlib
import dataclasses as dc
import sqlite3
import typing as typ

from tests.episodic_postgres import Ownership

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

_ORDER = ("Secret", "Service", "StatefulSet")


@dc.dataclass(frozen=True, slots=True)
class Scope:
    """Bind the extraction owner label to an authenticated namespace and cluster."""

    cluster: str
    namespace_uid: str
    owner: str


@dc.dataclass(frozen=True, slots=True)
class Claim:
    """Identify an object by kind and UID within the verified scope."""

    scope: Scope
    kind: str
    uid: str


@dc.dataclass(frozen=True, slots=True)
class ConfirmedAbsent:
    """A fresh authenticated lookup found no object at this exact fixture key."""

    scope: Scope
    kind: str


def _record_intent(db: sqlite3.Connection, kind: str) -> None:
    """Reserve the next kind before dispatch, for example Service after Secret.

    Raises
    ------
    ValueError
        If cleanup started, a UID is missing or the order is invalid.
    """
    confirmed = db.execute(
        "SELECT kind FROM resources WHERE uid IS NOT NULL ORDER BY rowid"
    ).fetchall()
    prior = tuple(row[0] for row in confirmed)
    uncertain = db.execute("SELECT 1 FROM resources WHERE uid IS NULL").fetchone()
    closing = db.execute("SELECT closing FROM run").fetchone()[0]
    blocked = bool(closing or uncertain)
    if blocked or (*prior, kind) != _ORDER[: len(prior) + 1]:
        msg = "Unexpected bootstrap order"
        raise ValueError(msg)
    db.execute("INSERT INTO resources (kind) VALUES (?)", (kind,))


class Startup:
    """Record each private bootstrap effect before attempting the next one."""

    def __init__(self, path: Path, scope: Scope) -> None:
        """Open one receipt file per extraction in a test-owned directory.

        Raises
        ------
        ValueError
            For example, on reuse by another namespace or cluster.
        """
        self.path = path
        self.scope = scope
        identity = dc.astuple(scope)
        with self._open() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS run (id INTEGER PRIMARY KEY, "
                "cluster TEXT, namespace TEXT, owner TEXT, closing INTEGER)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS resources (kind TEXT PRIMARY KEY, "
                "uid TEXT UNIQUE, removed INTEGER DEFAULT 0)"
            )
            db.execute("INSERT OR IGNORE INTO run VALUES (1, ?, ?, ?, 0)", identity)
            saved = db.execute("SELECT cluster, namespace, owner FROM run").fetchone()
            if not all(identity) or saved != identity:
                msg = "Wrong extraction identity"
                raise ValueError(msg)

    @contextlib.contextmanager
    def _open(self) -> cabc.Generator[sqlite3.Connection]:
        """Close the connection even if the driver is interrupted.

        Yields
        ------
        sqlite3.Connection
            Each statement commits independently with full synchronization.
        """
        with contextlib.closing(sqlite3.connect(self.path, autocommit=True)) as db:
            db.execute("PRAGMA synchronous=FULL")
            yield db

    def create(self, kind: str, send: cabc.Callable[[], Claim]) -> None:
        """Persist intent, then accept only the creation response as ownership.

        Raises
        ------
        ValueError
            On uncertain prior creation, repeated effect or invalid response.
        """
        with self._open() as db:
            _record_intent(db, kind)
            receipt = send()
            if (receipt.scope, receipt.kind) != (self.scope, kind) or not receipt.uid:
                msg = "Invalid creation receipt"
                raise ValueError(msg)
            if receipt.uid == self.scope.namespace_uid:
                msg = "Reused namespace identity"
                raise ValueError(msg)
            db.execute("UPDATE resources SET uid=? WHERE kind=?", (receipt.uid, kind))

    def ownership(self) -> Ownership:
        """Supply the readiness gate only after every UID is durable.

        Returns
        -------
        Ownership
            The complete ownership receipt for Extraction.start.

        Raises
        ------
        ValueError
            On incomplete bootstrap or after teardown starts.
        """
        with self._open() as db:
            rows = dict(
                db.execute("SELECT kind, uid FROM resources WHERE uid IS NOT NULL")
            )
            closing = db.execute("SELECT closing FROM run").fetchone()[0]
        if closing or rows.keys() != set(_ORDER):
            msg = "Incomplete bootstrap"
            raise ValueError(msg)
        return Ownership(
            self.scope.cluster,
            self.scope.namespace_uid,
            self.scope.owner,
            rows["Service"],
            rows["StatefulSet"],
            rows["Secret"],
        )

    def recover(
        self,
        observe: cabc.Callable[[str], Claim | ConfirmedAbsent | None],
        remove: cabc.Callable[[Claim], bool],
    ) -> bool:
        """Recheck each object immediately before UID-preconditioned removal.

        Return ConfirmedAbsent only after an authenticated lookup for the
        exact fixture name in this scope. Return None for unavailable evidence.

        Returns
        -------
        bool
            True only after every known intent has confirmed removal. An
            interrupted creation without a UID requires separate investigation.
        """
        with self._open() as db:
            db.execute("UPDATE run SET closing=1")
            rows = db.execute(
                "SELECT kind, uid FROM resources WHERE removed=0 ORDER BY rowid DESC"
            ).fetchall()
            for kind, uid in rows:
                if not uid or kind not in _ORDER:
                    continue
                claim = Claim(self.scope, kind, uid)
                observed = observe(kind)
                absent = observed == ConfirmedAbsent(self.scope, kind)
                if observed == claim:
                    absent = remove(claim) is True
                if absent:
                    db.execute("UPDATE resources SET removed=1 WHERE uid=?", (uid,))
            return (
                db.execute("SELECT 1 FROM resources WHERE removed=0").fetchone() is None
            )
