"""One private job archive and an independent in-process cleanup receipt.

Keep the descriptor open throughout export and import. A partial write still
belongs to the attempt, but even an identical replacement inode does not.
"""

import contextlib
import dataclasses as dc
import enum
import os
import stat
import typing as typ

from khufu.adapters import archive_file, oci_archive
from khufu.adapters.commands import image_transfer
from khufu.domain import image_export, jobs
from khufu.domain.image_export import Export, ImageMismatchError, TransferStatus
from khufu.domain.image_receipts import ImageReceipt, Phase
from khufu.domain.ledger import Digest, LedgerError

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import io
    from pathlib import Path

    from khufu.adapters.frozen import Frozen
    from khufu.domain.image_nodes import Node
    from khufu.ports.archive import Journal


class Cleanup(enum.StrEnum):
    """Distinguish a retained or unverified file from confirmed absence."""

    PENDING = "pending"
    ABSENT = "absent"
    RETAINED = "retained"


@dc.dataclass(slots=True)
class Archive:
    """Single-use private archive for a completed frozen build."""

    job: Digest
    frozen: Frozen
    build: ImageReceipt
    cleanup: Cleanup = dc.field(init=False, default=Cleanup.PENDING)
    _file: archive_file.Handle = dc.field(
        init=False, default_factory=archive_file.Handle, repr=False
    )
    _status: TransferStatus = dc.field(
        init=False, default_factory=TransferStatus, repr=False
    )
    _writer: image_transfer.WriterLifetime = dc.field(
        init=False, default_factory=image_transfer.WriterLifetime, repr=False
    )
    _export_claimed: bool = dc.field(init=False, default=False, repr=False)
    _load_pending: bool = dc.field(init=False, default=False, repr=False)
    _export: Export | None = dc.field(init=False, default=None, repr=False)
    _pending: tuple[Journal, jobs.Intent] | None = dc.field(
        init=False, default=None, repr=False
    )

    @property
    def owner(self) -> archive_file.Ownership | None:
        """Expose the single-use reservation identity.

        Returns
        -------
        archive_file.Ownership | None
            The pinned inode identity, absent before reservation.
        """
        return self._file.owner

    @contextlib.contextmanager
    def publish(
        self, journal: Journal, invocation: str
    ) -> cabc.Generator[TransferStatus]:
        """Publish after durable reservation, for example before export.

        Yields
        ------
        TransferStatus
            The first failure in a window with committed cleanup intent.

        Raises (from reserve)
        ---------------------
        ImageMismatchError
            The archive was previously reserved.
        """
        intent = None
        try:
            with self.reserve():
                path = self._validated_path()
                with archive_file.directory(path, self._file) as root:
                    claim = archive_file.scope(
                        root, path, invocation, self.build.identity or ""
                    )
                    marker = archive_file.marker(self._owned().fileno())
                    intent = journal.reserve(claim, marker)
                    self._pending = journal, intent
                yield self._status
        finally:
            if intent is not None:
                try:
                    if not self.resolve(journal, invocation, intent):
                        self._record_transfer_failure(
                            image_export.TransferFailure.RELEASE
                        )
                finally:
                    self._pending = None

    def resolve(self, journal: Journal, invocation: str, intent: jobs.Intent) -> bool:
        """Confirm descriptor release without replacing a primary failure.

        Returns
        -------
        bool
            False for example on a replaced archive.
        """
        if self.owner is not None and not self._released():
            return False
        self.cleanup = Cleanup.RETAINED
        try:
            self._check_scope(invocation, intent)
            # Only the publishing frame observes the original descriptor close.
            # A matching directory after restart says nothing about readers.
            if self._pending is None:
                return False
            publisher, reservation = self._pending
            if publisher is not journal or reservation != intent:
                return False
            journal.complete(intent)
            self.cleanup = Cleanup.ABSENT
        except OSError, ImageMismatchError:
            with contextlib.suppress(LedgerError, jobs.TransitionError):
                journal.evidence(intent, Digest.of(b"archive-conflict"))
        except LedgerError, jobs.TransitionError:
            return False
        return self.cleanup is Cleanup.ABSENT

    def _check_scope(self, invocation: str, intent: jobs.Intent) -> None:
        """Check the reservation and detect conflicting entries without mutation.

        Raises
        ------
        ImageMismatchError
            For example, the parent directory has been replaced.
        """
        path = self._validated_path()
        with archive_file.directory(path, self._file) as root:
            scope = archive_file.scope(
                root, path, invocation, self.build.identity or ""
            )
            if scope != intent.inputs:
                msg = "Archive scope changed"
                raise ImageMismatchError(msg)
            archive_file.require_empty(root, path.name)

    def _validated_path(self) -> Path:
        """Reject foreign reservations and non-private staging directories.

        Returns
        -------
        Path
            Unique archive destination for this attempt.

        Raises
        ------
        ImageMismatchError
            The worker does not own this completed reservation.
        """
        plan = self.frozen.plan
        root = self.frozen.archive.parent
        metadata = root.lstat()
        expected = dc.replace(
            self.build, phase=Phase.RESERVED, identity=None, exit_code=None
        )
        if not all((
            self.build.phase is Phase.SUCCEEDED,
            ImageReceipt.reserve(plan) == expected,
            self.frozen.stage.name == plan.fingerprint,
            root.name == plan.nonce,
            root.resolve() == root,
            stat.S_ISDIR(metadata.st_mode),
            metadata.st_uid == os.geteuid(),
            metadata.st_mode & 0o077 == 0,
        )):
            msg = "Unowned image reservation"
            raise ImageMismatchError(msg)

        return self.frozen.archive

    @contextlib.contextmanager
    def reserve(self) -> cabc.Generator[None]:
        """Reserve once and clean up synchronously even on task cancellation.

        Yields
        ------
        None
            Use this instance only inside the reservation.

        """
        # Re-entry must not overwrite the original publisher's cleanup result.
        handle = self._file
        unused = handle.owner is None
        path = self._validated_path()
        try:
            with handle.hold_archive(self.job, self.build, path):
                yield
        finally:
            if unused and self.owner is not None:
                self._finish_reservation()

    def _owned(self) -> io.BufferedReader:
        """Recheck the build and handle before each transfer step.

        Returns
        -------
        io.BufferedReader
            The still-private, open archive stream.
        """
        handle = self._file
        return handle.owned_stream(self.job, self.build, self._validated_path())

    def _released(self) -> bool:
        """Check release while the original publisher still has authority.

        Returns
        -------
        bool
            True only after the writer, readers and all descriptors have settled.
        """
        return (
            self._file.closed
            and not self._file.directory_failed
            and not self._writer.active
            and self._writer.released
            and not self._load_pending
        )

    def _finish_reservation(self) -> None:
        """Confirm release only after close, even during cancellation."""
        self.cleanup = Cleanup.RETAINED
        if not self._released():
            return
        with contextlib.suppress(OSError, ImageMismatchError):
            path = self._validated_path()
            with archive_file.directory(path, self._file) as root:
                archive_file.require_empty(root, path.name)
            self.cleanup = Cleanup.ABSENT

    def _record_transfer_failure(self, failure: image_export.TransferFailure) -> None:
        """Keep the first supervised fault, for example a load before release."""
        if self._pending and self._status.first is None:
            self._status.first = failure

    @contextlib.contextmanager
    def _track(self, failure: image_export.TransferFailure) -> cabc.Generator[None]:
        """Retain the first failed operation without inspecting its exception.

        Yields
        ------
        None
            One transport call, for example a load interrupted by cancellation.
        """
        try:
            yield
        except BaseException:
            if self._pending:
                self._record_transfer_failure(failure)
            raise

    def _require_idle_reader(self) -> None:
        """Refuse reuse after handoff, even if the command has returned.

        Raises
        ------
        ImageMismatchError
            An external reader may still hold the archive.
        """
        if self._load_pending:
            msg = "Unresolved archive reader"
            raise ImageMismatchError(msg)

    async def export(self) -> Export:
        """Save, hash and verify the tag and platform before any load.

        Returns
        -------
        Export
            A measured export suitable for subsequent inventory checks.

        Raises
        ------
        ImageMismatchError
            This reservation has already attempted an export.
        """
        with self._track(image_export.TransferFailure.EXPORT):
            self._require_idle_reader()
            self._owned()
            if self._export_claimed:
                msg = "Archive export already attempted"
                raise ImageMismatchError(msg)
            # Claim before yielding. A failed writer may have left partial bytes.
            self._export_claimed = True
            plan = self.frozen.plan
            identity = self.build.identity or ""
            self._writer.active = True
            try:
                await image_transfer.inspect(plan, identity)
                self._require_idle_reader()
                await image_transfer.save(plan, self._owned(), self._writer)
            finally:
                self._writer.active = False
            stream = self._owned()
            digest = oci_archive.measure(stream)
            manifest = oci_archive.decode(stream, plan.name)
            result = Export(self.build, plan.name, identity, digest, (manifest,))
            if self._pending:
                journal, intent = self._pending
                journal.evidence(intent, digest)
            self._export = result
        return result

    def _reader_path(self, export: Export, node: Node) -> Path:
        """Bind the reader to a verified export before handoff.

        Returns
        -------
        Path
            For example, the open descriptor path for the requested node.

        Raises
        ------
        ImageMismatchError
            An unresolved reader, foreign export or changed bytes block use.
        """
        self._require_idle_reader()
        if export != self._export or node.platform != self.build.platform:
            msg = "Mismatched import"
            raise ImageMismatchError(msg)
        export.check_archive(oci_archive.measure(self._owned()))
        return self._descriptor_path()

    async def load(self, export: Export, cluster: str, node: Node) -> bool:
        """Check the exact bytes before each independently guarded import.

        Returns
        -------
        bool
            Whether kind completed, for example False on a partial failure.

        Raises
        ------
        ImageMismatchError
            The archive belongs to another attempt or platform.
        InvalidTargetError
            A selector was refused before handing off the archive.
        """
        with self._track(image_export.TransferFailure.LOAD):
            path = self._reader_path(export, node)
            # Even a successful command exit cannot prove all readers closed.
            self._load_pending = True
            try:
                loaded = await image_transfer.load(
                    self.frozen.plan, path, cluster, node
                )
            except image_transfer.InvalidTargetError:
                self._load_pending = False
                raise
            if self._descriptor_path() != path:
                msg = "Descriptor changed during load"
                raise ImageMismatchError(msg)
        if not loaded:
            self._record_transfer_failure(image_export.TransferFailure.LOAD)
        return loaded

    def _descriptor_path(self) -> Path:
        """Resolve the current reader path for this verified transfer.

        Returns
        -------
        Path
            The process-specific view of the archive descriptor.
        """
        return archive_file.descriptor_path(self._owned())
