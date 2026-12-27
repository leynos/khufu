"""Transactional cancellation markers and retention of idempotency identities.

The worker ledger supplies the SQLite connection. Deleting a completed job's
detail leaves its immutable identity and plan for safe replay. Shared content
and all infrastructure remain outside this adapter.
"""

import typing as typ

from khufu.adapters.ledger_schema import bind_digest
from khufu.domain.ledger import Digest, LedgerError

if typ.TYPE_CHECKING:
    import sqlite3

_PAGE = 100


class ControlRecords:
    """Extend one ledger connection with bounded job queries and controls."""

    _db: sqlite3.Connection

    def job_ids(
        self, *, after: Digest | None = None, environment: Digest | None = None
    ) -> tuple[Digest, ...]:
        """List up to 100 identities, for example store.job_ids(after=last).

        Returns
        -------
        tuple[Digest,...]
            Stable keyset page without tombstones.
        """
        owner = bind_digest(environment) if environment else None
        rows = self._db.execute(
            "SELECT j.job FROM jobs j LEFT JOIN controls c USING(job) "
            "WHERE j.job>? AND (? IS NULL OR j.environment=?) "
            "AND coalesce(c.pruned,0)=0 ORDER BY j.job LIMIT ?",
            (bind_digest(after) if after else b"", owner, owner, _PAGE),
        )
        return tuple(Digest._restore(row[0]) for row in rows)

    def control(self, job: Digest) -> str | None:
        """Read a durable request, for example store.control(job).

        Returns
        -------
        str | None
            Pending cancellation, a retention tombstone or no request.

        Raises
        ------
        LedgerError
            For an unknown marker in the ledger.
        """
        markers = {None: None, (0,): "cancelling", (1,): "pruned"}
        query = "SELECT pruned FROM controls WHERE job=?"
        row = self._db.execute(query, (bind_digest(job),)).fetchone()
        try:
            return markers[row]
        except KeyError:
            message = "invalid control marker"
            raise LedgerError(message) from None

    def cancelling(self, job: Digest) -> bool:
        """Check pending cancellation, for example store.cancelling(job).

        Returns
        -------
        bool
            Whether a cancellation request is recorded.
        """
        return self.control(job) == "cancelling"

    def request_cancel(self, job: Digest) -> None:
        """Record intent, for example store.request_cancel(job)."""
        args = self._control_args(job)
        self._db.execute(
            "INSERT INTO controls VALUES (?,0) ON CONFLICT(job) DO NOTHING",
            args,
        )

    def discard(self, job: Digest) -> None:
        """Remove only selected job details, for example store.discard(done)."""
        args = self._control_args(job)
        self._db.execute(
            "INSERT INTO controls VALUES (?,1) ON CONFLICT(job) DO UPDATE SET pruned=1",
            args,
        )
        self._db.execute("DELETE FROM workers WHERE job=?", args)
        self._db.execute("DELETE FROM job_history WHERE job=?", args)
        self._db.execute(
            "DELETE FROM artefacts WHERE event IN (SELECT event FROM events "
            "JOIN steps USING(step) WHERE job=?)",
            args,
        )
        self._db.execute(
            "DELETE FROM events WHERE step IN (SELECT step FROM steps WHERE job=?)",
            args,
        )
        self._db.execute("DELETE FROM steps WHERE job=?", args)

    def _control_args(self, job: Digest) -> tuple[bytes]:
        """Refuse partial retention changes outside an active writer.

        Returns
        -------
        tuple[bytes]
            Job key for each statement in the writer transaction.

        Raises
        ------
        LedgerError
            When there is no reservation.
        """
        if not self._db.in_transaction:
            message = "control transaction required"
            raise LedgerError(message)
        return (bind_digest(job),)
