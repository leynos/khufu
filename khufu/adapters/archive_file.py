"""Bind a private Linux archive to its directory and unpublished file identity.

Only the supervised archive adapter uses these identities. The content digest
may change during export and cannot authorize deletion.
"""

import contextlib
import dataclasses as dc
import os
import secrets
import stat
import typing as typ
from pathlib import Path

from khufu.domain.image_export import ImageMismatchError
from khufu.domain.ledger import Digest

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import io

    from khufu.domain.image_receipts import ImageReceipt


_ATTRIBUTE = "user.khufu.archive"


@contextlib.contextmanager
def directory(path: Path, handle: Handle | None = None) -> cabc.Generator[int]:
    """Pin the validated private parent, for example a nonce directory.

    Yields
    ------
    int
        Open directory descriptor for relative operations.

    Notes
    -----
    A privacy failure propagates from the descriptor check. If closing the
    parent fails, the publishing handle cannot confirm archive settlement.
    """
    fd = os.open(path.parent, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        _require_private(fd)
        yield fd
    except BaseException as primary:
        _close_directory(fd, handle, primary)
        raise
    _close_directory(fd, handle, None)


def _require_private(fd: int) -> None:
    """Check the pinned directory itself, even if its path has changed.

    Raises
    ------
    ImageMismatchError
        The opened parent is no longer private.
    """
    info = os.fstat(fd)
    if info.st_uid != os.geteuid() or info.st_mode & 0o077:
        msg = "Unsafe archive directory"
        raise ImageMismatchError(msg)


def _close_directory(
    fd: int, handle: Handle | None, primary: BaseException | None
) -> None:
    """Retain unresolved ownership without disclosing the path or OS message.

    Raises
    ------
    OSError
        Directory release failed without an earlier failure.
    """
    try:
        os.close(fd)
    except OSError:
        if handle is not None:
            handle.directory_failed = True
        if primary is None:
            raise
        primary.add_note("Archive directory close failed")


def scope(root: int, path: Path, invocation: str, identity: str) -> Digest:
    """Bind the private directory to the exact build and claimant.

    Returns
    -------
    Digest
        For example, a recreated directory changes this commitment.
    """
    info = os.fstat(root)
    prefix = f"anonymous-v2:{info.st_dev}:{info.st_ino}:{invocation}:{identity}:"
    return Digest.of(prefix.encode() + os.fsencode(path))


def marker(fd: int) -> Digest:
    """Measure creation identity independently from partial content.

    Returns
    -------
    Digest
        A fresh file with a reused inode lacks the original marker.
    """
    info = os.fstat(fd)
    key = f"{info.st_dev}:{info.st_ino}:".encode()
    return Digest.of(key + os.getxattr(fd, _ATTRIBUTE))


def require_empty(root: int, name: str) -> None:
    """Refuse an occupied slot without modifying the entry.

    Raises
    ------
    ImageMismatchError
        For example, an old named archive remains after interruption.
    """
    try:
        os.stat(name, dir_fd=root, follow_symlinks=False)
    except FileNotFoundError:
        return
    msg = "Archive path occupied"
    raise ImageMismatchError(msg)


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
class Handle:
    """Track the anonymous file and its independent directory close obligations."""

    owner: Ownership | None = None
    closed: bool = False
    directory_failed: bool = False
    _stream: io.BufferedReader | None = None

    @contextlib.contextmanager
    def hold_archive(
        self, job: Digest, build: ImageReceipt, path: Path
    ) -> cabc.Generator[None]:
        """Reserve an anonymous file without publishing a directory entry.

        Yields
        ------
        None
            One transfer window for this job and build.

        Raises
        ------
        FileExistsError
            The archive slot already contains a named file.
        ImageMismatchError
            This handle was previously reserved.
        """
        if self.owner is not None:
            msg = "Spent image reservation"
            raise ImageMismatchError(msg)
        with directory(path, self) as root:
            if os.path.lexists(path):
                raise FileExistsError(path)
            flags = os.O_TMPFILE | os.O_EXCL | os.O_RDWR
            fd = os.open(".", flags, 0o600, dir_fd=root)
            try:
                self.owner = _receipt(job, build, path, os.fstat(fd))
                os.setxattr(fd, _ATTRIBUTE, secrets.token_bytes(32), os.XATTR_CREATE)
                os.fsync(fd)
                with os.fdopen(fd, "rb", closefd=False) as stream:
                    self._stream = stream
                    self.owned_stream(job, build, path)
                    yield
            except BaseException:
                # A failed close leaves no proof, but cancellation takes priority.
                with contextlib.suppress(OSError):
                    self._release(fd)
                raise
            self._release(fd)

    def _release(self, fd: int) -> None:
        """Invalidate access before close and never retry a reused number."""
        self._stream = None
        os.close(fd)
        self.closed = True

    def owned_stream(
        self, job: Digest, build: ImageReceipt, path: Path
    ) -> io.BufferedReader:
        """Recheck the handle against the calling transfer before each access.

        Returns
        -------
        io.BufferedReader
            A private descriptor for the original build.

        Raises
        ------
        ImageMismatchError
            The archive is inactive, occupied or no longer privately held.
        """
        if self._stream is None:
            msg = "Inactive archive reservation"
            raise ImageMismatchError(msg)
        if os.path.lexists(path):
            msg = "Archive slot unavailable"
            raise ImageMismatchError(msg)
        info = os.fstat(self._stream.fileno())
        if not all((
            _receipt(job, build, path, info) == self.owner,
            stat.S_ISREG(info.st_mode),
            info.st_nlink == 0,
            info.st_mode & 0o077 == 0,
        )):
            msg = "Archive ownership changed"
            raise ImageMismatchError(msg)
        return self._stream


def _receipt(
    job: Digest, build: ImageReceipt, path: Path, info: os.stat_result
) -> Ownership:
    """Bind the physical file to this job and build attempt.

    Returns
    -------
    Ownership
        Comparable evidence for the pinned descriptor.
    """
    return Ownership(
        job, build.attempt, build.identity or "", str(path), info.st_dev, info.st_ino
    )


def descriptor_path(stream: io.BufferedReader) -> Path:
    """Check the worker's descriptor before and after the child runs.

    Returns
    -------
    Path
        For example, a procfs entry for this process and open archive.

    Raises
    ------
    ImageMismatchError
        The entry no longer identifies the held descriptor.
    """
    fd = stream.fileno()
    path = Path(f"/proc/{os.getpid()}/fd/{fd}")
    if not os.path.samestat(path.stat(), os.fstat(fd)):
        msg = "Unverified descriptor path"
        raise ImageMismatchError(msg)
    return path
