"""Store image receipts on the same connection as their immutable job events.

Check the receipt against the recorded transition before handing it to a
reader. The enclosing ledger transaction owns commit and rollback.
"""

import sqlite3

from khufu.adapters import job_history
from khufu.adapters.image_declaration import local_tag
from khufu.adapters.ledger_schema import bind_digest, restore_digest
from khufu.domain import jobs
from khufu.domain.image_receipts import ImageReceipt, Phase
from khufu.domain.ledger import Digest, LedgerError


class ImageQueries:
    """Read and verify a single image attempt on either ledger connection."""

    _db: sqlite3.Connection

    def image_receipt(
        self, job: Digest, step: Digest, attempt: Digest
    ) -> ImageReceipt | None:
        """Recover one receipt, for example store.image_receipt(job,step,attempt).

        Returns
        -------
        ImageReceipt | None
            A verified declaration, or no receipt for the supplied identities.

        Raises
        ------
        LedgerError
            For unavailable storage, inconsistent declarations or missing events.
        """
        # A savepoint pins one WAL snapshot without ending a caller's transaction.
        try:
            self._db.execute("SAVEPOINT image_read")
            try:
                receipt = self._receipt(job, step, attempt)
                if receipt is not None:
                    self._verify(job, step, receipt)
                return receipt
            finally:
                self._db.execute("RELEASE image_read")
        except sqlite3.Error:
            message = "image receipt query failed"
            raise LedgerError(message) from None

    def _receipt(
        self, job: Digest, step: Digest, attempt: Digest
    ) -> ImageReceipt | None:
        """Read a scoped row before verifying its evidence.

        Returns
        -------
        ImageReceipt | None
            The current row or no reservation.

        Raises
        ------
        LedgerError
            For a malformed or mismatched reservation.
        """
        row = self._db.execute(
            "SELECT fingerprint,nonce,name,platform,recipe,arguments,"
            "phase,identity,exit_code "
            "FROM image_receipts WHERE job=? AND step=? AND attempt=?",
            tuple(map(bind_digest, (job, step, attempt))),
        ).fetchone()
        if row is None:
            return None
        message = "invalid stored image receipt"
        try:
            receipt = ImageReceipt(
                row[0],
                row[1],
                row[2],
                row[3],
                row[4],
                restore_digest(row[5]),
                Phase(row[6]),
                row[7],
                row[8],
            )
        except ValueError:
            raise LedgerError(message) from None
        if receipt.attempt != attempt or receipt.name != local_tag(receipt.nonce):
            raise LedgerError(message)
        return receipt

    def _verify(self, job: Digest, step: Digest, receipt: ImageReceipt) -> None:
        """Refuse orphaned details or an image ID inconsistent with the outcome.

        Raises
        ------
        LedgerError
            For missing or mismatched typed events.
        """
        history = job_history.history(self._db, job)
        relevant = tuple(
            change
            for change in history
            if isinstance(change, jobs.Intent | jobs.Observation)
            and change.attempt == receipt.attempt
        )
        expected = (receipt.intent(step), receipt.observation(step))
        if relevant != tuple(item for item in expected if item is not None):
            message = "image receipt lacks matching history"
            raise LedgerError(message)


class ImageRecords(ImageQueries):
    """Apply guarded changes only on the writer connection."""

    def save_image(self, job: Digest, step: Digest, receipt: ImageReceipt) -> None:
        """Apply one transition, for example store.save_image(job,step,receipt).

        Raises
        ------
        LedgerError
            If the writer, receipt or evidence does not match.
        """
        if not self._db.in_transaction:
            message = "image transaction required"
            raise LedgerError(message)
        self._verify(job, step, receipt)
        key = tuple(map(bind_digest, (job, step, receipt.attempt)))
        if receipt.phase is Phase.RESERVED:
            self._db.execute(
                "INSERT INTO image_receipts VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    *key,
                    receipt.fingerprint,
                    receipt.nonce,
                    receipt.name,
                    receipt.platform,
                    receipt.recipe,
                    bind_digest(receipt.arguments),
                    receipt.phase,
                    None,
                    None,
                ),
            )
            return
        if not receipt.follows(self._receipt(job, step, receipt.attempt)):
            message = "conflicting image receipt"
            raise LedgerError(message)
        self._db.execute(
            "UPDATE image_receipts SET phase=?,identity=?,exit_code=? "
            "WHERE job=? AND step=? AND attempt=?",
            (receipt.phase, receipt.identity, receipt.exit_code, *key),
        )
