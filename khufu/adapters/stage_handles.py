"""Pin the private staging lineage before publication or partial discard.

Hold directory descriptors across the child handshake. Discard requires a
fresh identity check so a replacement at the same path survives.
"""

import dataclasses as dc
import os
import shutil
import stat
import typing as typ

if typ.TYPE_CHECKING:
    import contextlib
    from pathlib import Path

_DIRECTORY = os.O_DIRECTORY | os.O_NOFOLLOW
_PRIVATE = 0o700


def check(*, valid: bool, reason: str = "Unsafe partial reservation") -> None:
    """Refuse uncertainty before any deletion.

    Raises
    ------
    ValueError
        For example, a pinned directory no longer matches its entry.
    """
    if not valid:
        raise ValueError(reason)


def _identity(fd: int, entry: os.stat_result) -> None:
    """Verify a pinned handle against its current directory entry."""
    info = os.fstat(fd)
    check(valid=os.path.samestat(info, entry))
    check(valid=info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == _PRIVATE)


def only(fd: int) -> str:
    """Read at most two names without trusting a replaced path.

    Returns
    -------
    str
        The only child of the pinned parent.
    """
    with os.scandir(fd) as entries:
        item = next(entries, None)
        check(valid=item is not None and next(entries, None) is None)
        return item.name if item else ""


@dc.dataclass(frozen=True, slots=True)
class Pins:
    """Retain the workspace and both descendants through the decision."""

    path: Path
    root: int
    owner: int
    partial: int

    def verify_lineage(self, name: str = "pending") -> None:
        """Check the complete lineage, for example after child death."""
        nonce = self.path.parent.name
        _identity(self.root, self.path.parents[1].lstat())
        check(valid=only(self.root) == nonce and only(self.owner) == name)
        _identity(self.owner, os.stat(nonce, dir_fd=self.root, follow_symlinks=False))
        _identity(self.partial, os.stat(name, dir_fd=self.owner, follow_symlinks=False))


def discard_pinned_tree(pins: Pins) -> None:
    """Remove only this still-private partial subtree."""
    pins.verify_lineage()
    check(valid=shutil.rmtree.avoids_symlink_attacks)
    shutil.rmtree("pending", dir_fd=pins.owner)
    with os.scandir(pins.owner) as entries:
        check(valid=next(entries, None) is None)


def pin(
    stack: contextlib.ExitStack, path: Path | str, parent: int | None = None
) -> int:
    """Open one directory for the lifetime of the guard.

    Returns
    -------
    int
        A descriptor that cannot follow a substituted link.
    """
    fd = os.open(path, _DIRECTORY, dir_fd=parent)
    stack.callback(os.close, fd)
    return fd


def pin_pending(
    stack: contextlib.ExitStack, root: Path, nonce: str, directory: int
) -> Pins:
    """Bind the acknowledged reservation to the original workspace.

    Returns
    -------
    Pins
        A verified lineage held until the supervisor releases its handles.
    """
    owner = pin(stack, nonce, directory)
    partial = pin(stack, "pending", owner)
    pins = Pins(root / nonce / "pending", directory, owner, partial)
    pins.verify_lineage()
    return pins
