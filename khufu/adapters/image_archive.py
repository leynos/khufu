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
from khufu.domain import jobs
from khufu.domain.image_export import Export, ImageMismatchError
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


@dc.dataclass(frozen=True, slots=True)
class Ownership:
    """Pin one path to the recorded build, its job, and an open inode."""

    job: Digest
    attempt: Digest
    identity: str
    path: str
    device: int
    inode: int


@dc.dataclass(slots=True)
class Archive:
    """Single-use private archive for a completed frozen build."""

    job: Digest
    frozen: Frozen
    build: ImageReceipt
    cleanup: Cleanup = dc.field(init=False, default=Cleanup.PENDING)
    owner: Ownership | None = dc.field(init=False, default=None)
    _export: Export | None = dc.field(init=False, default=None, repr=False)
    _pending: tuple[Journal, jobs.Intent] | None = dc.field(
        init=False, default=None, repr=False
    )
    _stream: io.BufferedReader | None = dc.field(init=False, default=None, repr=False)

    @contextlib.contextmanager
    def publish(self, journal: Journal, invocation: str) -> cabc.Generator[None]:
        """Publish after durable reservation, for example before export.

        Yields
        ------
        None
            One transfer window with committed cleanup intent.

        Raises (from _unused_path)
        --------------------------
        ImageMismatchError
            The archive was previously reserved.
        """
        path = self._unused_path()
        with archive_file.directory(path) as root, archive_file.unnamed(root) as fd:
            claim = archive_file.scope(
                root, path, invocation, self.build.identity or ""
            )
            intent = journal.reserve(claim, archive_file.marker(fd))
            self.owner = self._receipt(os.fstat(fd))
            try:
                os.link(f"/proc/self/fd/{fd}", path.name, dst_dir_fd=root)
                os.fsync(root)
                with os.fdopen(fd, "rb", closefd=False) as stream:
                    self._pending = journal, intent
                    self._stream = stream
                    yield
            finally:
                self._stream = None
                self._pending = None
                self.resolve(journal, invocation, intent)

    def resolve(self, journal: Journal, invocation: str, intent: jobs.Intent) -> bool:
        """Attempt one removal without replacing a primary failure.

        Returns
        -------
        bool
            False for example on a replaced archive.
        """
        self.cleanup = Cleanup.RETAINED
        try:
            self._remove(invocation, intent)
            journal.complete(intent)
            self.cleanup = Cleanup.ABSENT
        except OSError, ImageMismatchError:
            with contextlib.suppress(LedgerError, jobs.TransitionError):
                journal.evidence(intent, Digest.of(b"archive-conflict"))
        except LedgerError, jobs.TransitionError:
            return False
        return self.cleanup is Cleanup.ABSENT

    def _remove(self, invocation: str, intent: jobs.Intent) -> None:
        """Remove only from the private directory opened for this claim.

        Raises
        ------
        ImageMismatchError
            For example, the parent directory has been replaced.
        """
        path = self._validated_path()
        with archive_file.directory(path) as root:
            scope = archive_file.scope(
                root, path, invocation, self.build.identity or ""
            )
            if scope != intent.inputs:
                msg = "Archive scope changed"
                raise ImageMismatchError(msg)
            archive_file.remove(root, path.name, intent.observer)

    def _unused_path(self) -> Path:
        """Reject a second transfer on a consumed reservation.

        Returns
        -------
        Path
            For example, the authorized attempt's private archive name.

        Raises
        ------
        ImageMismatchError
            The archive has already been used.
        """
        if self.owner is not None:
            msg = "Spent image reservation"
            raise ImageMismatchError(msg)
        return self._validated_path()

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

        Raises (from _unused_path)
        --------------------------
        ImageMismatchError
            The receipt is already consumed.
        """
        path = self._unused_path()
        with contextlib.ExitStack() as stack:
            fd = os.open(
                path, os.O_CREAT | os.O_EXCL | os.O_RDONLY | os.O_NOFOLLOW, 0o600
            )
            stack.callback(os.close, fd)
            self.cleanup = Cleanup.RETAINED
            self.owner = self._receipt(os.fstat(fd))
            stack.callback(self._cleanup)
            self._stream = stack.enter_context(os.fdopen(fd, "rb", closefd=False))
            self.cleanup = Cleanup.PENDING
            try:
                yield
            finally:
                self._stream = None

    def _receipt(self, info: os.stat_result) -> Ownership:
        """Bind the physical file to this job and build attempt.

        Returns
        -------
        Ownership
            Comparable evidence for the pinned descriptor or named entry.
        """
        return Ownership(
            self.job,
            self.build.attempt,
            self.build.identity or "",
            str(self.frozen.archive),
            info.st_dev,
            info.st_ino,
        )

    def _owned(self) -> io.BufferedReader:
        """Require the original live file independent of the content digest.

        Returns
        -------
        io.BufferedReader
            A descriptor pinned until cleanup.

        Raises
        ------
        ImageMismatchError
            Ownership or the type of the file changed.
        """
        if self._stream is None:
            msg = "Inactive archive reservation"
            raise ImageMismatchError(msg)
        self._check_owner()
        return self._stream

    def _check_owner(self) -> None:
        """Check the pinned file even during a failed stream handoff.

        Raises
        ------
        ImageMismatchError
            The directory entry no longer represents this reservation.
        """
        info = self._validated_path().lstat()
        current = self._receipt(info)
        if not all((
            current == self.owner,
            stat.S_ISREG(info.st_mode),
            info.st_nlink == 1,
            info.st_mode & 0o077 == 0,
        )):
            msg = "Archive ownership changed"
            raise ImageMismatchError(msg)

    def _cleanup(self) -> None:
        """Make one local removal attempt without masking the primary failure."""
        try:
            self._check_owner()
            self.frozen.archive.unlink()
            self.frozen.archive.lstat()
            self.cleanup = Cleanup.RETAINED
        except FileNotFoundError:
            self.cleanup = Cleanup.ABSENT
        except OSError, ImageMismatchError:
            self.cleanup = Cleanup.RETAINED

    async def export(self) -> Export:
        """Save, hash and verify the tag and platform before any load.

        Returns
        -------
        Export
            A measured export suitable for subsequent inventory checks.
        """
        self._owned()
        plan = self.frozen.plan
        identity = self.build.identity or ""
        await image_transfer.inspect(plan, identity)
        self._owned()
        await image_transfer.save(plan, self.frozen.archive)
        stream = self._owned()
        digest = oci_archive.measure(stream)
        manifest = oci_archive.decode(stream, plan.name)
        self._export = Export(self.build, plan.name, identity, digest, (manifest,))
        if self._pending:
            journal, intent = self._pending
            journal.evidence(intent, digest)
        return self._export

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
        """
        if export != self._export or node.platform != self.build.platform:
            msg = "Mismatched import"
            raise ImageMismatchError(msg)
        export.check_archive(oci_archive.measure(self._owned()))
        return await image_transfer.load(
            self.frozen.plan, self.frozen.archive, cluster, node
        )
