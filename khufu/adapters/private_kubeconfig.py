"""Publish and select an environment-owned kubeconfig under the worker lock.

The caller supplies the recorded absolute target and an already authenticated
configuration. File privacy and selector checks never establish ownership of a
cluster. The caller must still authenticate the target before each effect.
"""

import contextlib
import dataclasses
import errno
import os
import secrets
import stat
import typing as typ
from pathlib import Path

from khufu.adapters import client_document
from khufu.schemas.envelope import Exit, Failure

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.adapters.commands import ClusterTarget

_NAME = "kubeconfig"
_DIRECTORY = os.O_DIRECTORY | os.O_NOFOLLOW
_STAGE = os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_WRONLY
_OWNER_DIR = 0o700
_OWNER_FILE = 0o600
_REFUSED = Failure(Exit.POLICY_REFUSAL, "UNSAFE_TARGET", "Private target refused.")


def _ancestor(directory: int) -> None:
    """Require trusted ownership and protection against another user's rename.

    For example, root-owned sticky /tmp protects a user-owned child.

    Raises
    ------
    ValueError
        If another user can replace a child directory.
    """
    info = os.fstat(directory)
    shared = info.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
    replaceable = shared and not info.st_mode & stat.S_ISVTX
    if info.st_uid not in {0, os.geteuid()} or replaceable:
        msg = "Unsafe kubeconfig ancestor"
        raise ValueError(msg)


def _permissions(info: os.stat_result, mode: int) -> bool:
    """Check the opened object rather than trusting its pathname.

    Returns
    -------
    bool
        Whether the current effective user owns the specified mode.
    """
    return (info.st_uid, stat.S_IMODE(info.st_mode)) == (os.geteuid(), mode)


@contextlib.contextmanager
def _parent(target: ClusterTarget, *, create: bool) -> cabc.Generator[int]:
    """Traverse without following links and pin the private directory.

    Yields
    ------
    int
        A directory descriptor valid only inside the context.

    Raises
    ------
    ValueError
        For an unexpected destination or unsafe parent.
    """
    path = Path(target.kubeconfig)
    if path.name != _NAME or path.parent == Path("/"):
        msg = "Expected an environment kubeconfig"
        raise ValueError(msg)
    with contextlib.ExitStack() as stack:
        directory = os.open("/", _DIRECTORY)
        stack.callback(os.close, directory)
        _ancestor(directory)
        for part in path.parts[1:-2]:
            directory = os.open(part, _DIRECTORY, dir_fd=directory)
            stack.callback(os.close, directory)
            _ancestor(directory)
        if create:
            with contextlib.suppress(FileExistsError):
                os.mkdir(path.parent.name, _OWNER_DIR, dir_fd=directory)
        private = os.open(path.parent.name, _DIRECTORY, dir_fd=directory)
        stack.callback(os.close, private)
        if not _permissions(os.fstat(private), _OWNER_DIR):
            msg = "Unsafe environment directory"
            raise ValueError(msg)
        yield private


def _check(info: os.stat_result) -> None:
    """Reject shared, empty or non-regular objects.

    Raises
    ------
    ValueError
        For any invalid file property.
    """
    safe = (
        stat.S_ISREG(info.st_mode),
        _permissions(info, _OWNER_FILE),
        info.st_nlink == 1,
        info.st_size > 0,
    )
    if not all(safe):
        msg = "Unsafe private file"
        raise ValueError(msg)


def _verify[T](
    directory: int, decode: cabc.Callable[[bytes, os.stat_result], T] | None = None
) -> T | None:
    """Pin the regular file before reading any client input.

    Returns
    -------
    T | None
        The selected projection, or None for a publication permission check.
    """
    fd = os.open(_NAME, os.O_PATH | os.O_NOFOLLOW, dir_fd=directory)
    try:
        info = os.fstat(fd)
        _check(info)
        if decode is not None:
            with Path(f"/proc/self/fd/{fd}").open("rb") as stream:
                return decode(stream.read(client_document.MAX_BYTES + 1), info)
        return None
    finally:
        os.close(fd)


@dataclasses.dataclass(slots=True)
class _Publication:
    """Track visibility through cleanup, final verification and descriptor close."""

    linked: bool = False

    def failure(self, error: OSError | ValueError) -> Failure:
        """Classify failure by the last completed publication step.

        For example, a failed directory sync requires reconciliation.

        Returns
        -------
        Failure
            A bounded outcome without path or exception details.
        """
        if self.linked:
            return Failure(
                Exit.INDETERMINATE,
                "PUBLICATION_UNCERTAIN",
                "Reconcile private configuration before retry.",
            )
        if (
            isinstance(error, ValueError | FileExistsError | NotADirectoryError)
            or error.errno == errno.ELOOP
        ):
            return _REFUSED
        return Failure(
            Exit.EXECUTION_FAILURE,
            "PUBLICATION_FAILED",
            "Private configuration could not be installed.",
        )


def _install(directory: int, payload: bytes, publication: _Publication) -> None:
    """Link the complete file once and never replace an existing destination.

    Raises
    ------
    ValueError
        The staged inode changed before publication.
    """
    name = ".pending-" + secrets.token_hex(16)
    fd = os.open(name, _STAGE, _OWNER_FILE, dir_fd=directory)
    with os.fdopen(fd, "wb") as stream:
        original = os.fstat(fd)
        try:
            stream.write(payload)
            stream.flush()
            os.fsync(fd)
            _check(os.fstat(fd))
            staged = os.stat(name, dir_fd=directory, follow_symlinks=False)
            if not os.path.samestat(original, staged):
                msg = "Staged file changed"
                raise ValueError(msg)
            os.link(
                name,
                _NAME,
                src_dir_fd=directory,
                dst_dir_fd=directory,
                follow_symlinks=False,
            )
            publication.linked = True
        finally:
            with contextlib.suppress(FileNotFoundError):
                current = os.stat(name, dir_fd=directory, follow_symlinks=False)
                if os.path.samestat(original, current):
                    os.unlink(name, dir_fd=directory)
    os.fsync(directory)
    _verify(directory)


def publish(target: ClusterTarget, payload: bytes) -> Failure | None:
    """Install an authenticated private file while holding the environment lock.

    For example, publish(target, config) refuses an existing destination,
    including an existing private file. Never retry by replacing a file.

    Returns
    -------
    Failure | None
        A classified failure or None after complete publication.
    """
    publication = _Publication()
    try:
        with _parent(target, create=True) as directory:
            _install(directory, payload, publication)
    except (OSError, ValueError) as error:
        return publication.failure(error)
    return None


def select(
    target: ClusterTarget,
    inherited: cabc.Mapping[str, str],
    *,
    context: str | None = None,
) -> ClusterTarget | Failure:
    """Reject conflicting selectors before inspecting the recorded private file.

    For example, select(target, {}) returns the recorded target only if its
    file is private. Never pass the submitted environment to child commands.

    Returns
    -------
    ClusterTarget | Failure
        The explicit client target or a refusal without foreign selector text.
    """
    endpoint = select_endpoint(target, inherited, context=context)
    return endpoint if isinstance(endpoint, Failure) else target


def select_endpoint(
    target: ClusterTarget,
    inherited: cabc.Mapping[str, str],
    *,
    context: str | None = None,
) -> str | Failure:
    """Apply selector policy and read the private file once.

    Returns
    -------
    str | Failure
        For example, a conflicting context returns UNSAFE_TARGET.
    """
    return _select(
        target,
        inherited,
        context,
        lambda payload, name, _: client_document.validate(payload, name),
    )


def select_anchor(
    target: ClusterTarget,
    inherited: cabc.Mapping[str, str],
    *,
    context: str,
) -> client_document.Selection | Failure:
    """Select both public fields using the same pinned file.

    Returns
    -------
    client_document.Selection | Failure
        For example, a leaf certificate causes a policy refusal.
    """
    stamp = select_stamp(target, inherited, context=context)
    return stamp if isinstance(stamp, Failure) else stamp.anchor


def _select[T](
    target: ClusterTarget,
    inherited: cabc.Mapping[str, str],
    context: str | None,
    decode: cabc.Callable[[bytes, str, os.stat_result], T],
) -> T | Failure:
    """Apply the shared selector policy to one internal decoder.

    Returns
    -------
    T | Failure
        The projection or a bounded selector diagnostic.
    """
    checks = (
        context is None or context == target.context,
        inherited.get("KUBECONFIG", "") in {"", target.kubeconfig},
        inherited.get("HELM_KUBECONTEXT", "") in {"", target.context},
    )
    if not all(checks):
        return _REFUSED
    try:
        with _parent(target, create=False) as directory:
            selected = _verify(
                directory, lambda payload, info: decode(payload, target.context, info)
            )
    except ValueError, FileNotFoundError, NotADirectoryError, PermissionError:
        return _REFUSED
    except OSError as error:
        if error.errno in {errno.ELOOP, errno.ENAMETOOLONG}:
            return _REFUSED
        return Failure(
            Exit.EXECUTION_FAILURE,
            "SELECTION_FAILED",
            "Private configuration could not be inspected.",
        )
    return _REFUSED if selected is None else selected


def selectors(target: ClusterTarget) -> dict[str, str]:
    """Project only pinned selectors into an otherwise sanitized environment.

    Returns
    -------
    dict[str, str]
        For example, selectors(target)["KUBECONFIG"] is the recorded path.
    """
    return {"KUBECONFIG": target.kubeconfig, "HELM_KUBECONTEXT": target.context}


@dataclasses.dataclass(frozen=True, slots=True)
class _Stamp:
    """Compare only public fields and file identity across command boundaries."""

    anchor: client_document.Selection
    context: str
    device: int
    inode: int
    size: int
    modified: int
    changed: int


def select_stamp(
    target: ClusterTarget,
    inherited: cabc.Mapping[str, str],
    *,
    context: str,
) -> _Stamp | Failure:
    """Stamp the same descriptor used for private selection.

    Returns
    -------
    _Stamp | Failure
        For example, an identical replacement has a different inode.
    """

    def decode(payload: bytes, name: str, info: os.stat_result) -> _Stamp:
        """Discard the bytes once public fields are known.

        Returns
        -------
        _Stamp
            Metadata captured before reading.
        """
        anchor = client_document.select_anchor(payload, name)
        return _Stamp(
            anchor,
            name,
            info.st_dev,
            info.st_ino,
            info.st_size,
            info.st_mtime_ns,
            info.st_ctime_ns,
        )

    return _select(target, inherited, context, decode)
